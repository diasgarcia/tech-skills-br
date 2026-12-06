"""Planejamento incremental para reduzir chamadas redundantes no LinkedIn.

Le o banco SQLite existente em modo somente leitura para decidir:
- a janela temporal (`f_TPR`) com base na ultima coleta saudavel do LinkedIn
  (8h/12h/24h no ritmo normal, ampliando para 48h ou ate 72h se um ou mais dias
  ficarem sem coleta saudavel);
- o conjunto de `external_id` ja conhecidos (para parada antecipada na paginacao);
- a lista de termos nao concluidos na rodada anterior (para priorizar a retomada).

Se a rodada anterior do LinkedIn falhou, sofreu anomalia de volume ou ficou
incompleta, a janela volta para no minimo 24 horas (`r86400`) e amplia para
48h (`r172800`) ou 72h (`r259200`) conforme o tempo desde a ultima coleta
saudavel.
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, UTC
import json
import logging
from pathlib import Path

from storage.database import connect_sqlite

logger = logging.getLogger(__name__)

PROFILE_VERSION = "v5"
WINDOW_72H_SECONDS = 259200
WINDOW_48H_SECONDS = 172800
WINDOW_24H_SECONDS = 86400
WINDOW_12H_SECONDS = 43200
WINDOW_8H_SECONDS = 28800

# Limites de tempo decorrido desde a ultima rodada saudavel do LinkedIn.
# Rodadas automaticas ocorrem a cada ~5h (09:16, 14:16, 19:16 BRT):
# <= 6.5h usa 8h; <= 10.5h usa 12h; <= 22h (ex.: intervalo noturno de ~14h)
# usa 24h; <= 46h (ex.: 3 rodadas do dia falharam) usa 48h; acima disso usa
# teto seguro de 72h (protegido pelo early-stop de known_ids).
MAX_ELAPSED_FOR_8H = 6.5
MAX_ELAPSED_FOR_12H = 10.5
MAX_ELAPSED_FOR_24H = 22.0
MAX_ELAPSED_FOR_48H = 46.0

_LINKEDIN_ANOMALY_RULES = frozenset({"source_empty", "sharp_drop"})


def linkedin_collection_profile(window_seconds: int) -> str:
    """Nomeia o perfil de coleta do LinkedIn pela janela efetiva."""
    if window_seconds % 3600 == 0:
        return f"last-{window_seconds // 3600}h-{PROFILE_VERSION}"
    return f"last-{window_seconds}s-{PROFILE_VERSION}"


@dataclass(frozen=True)
class LinkedInPlan:
    window_seconds: int = WINDOW_24H_SECONDS
    collection_profile: str = linkedin_collection_profile(WINDOW_24H_SECONDS)
    known_ids: frozenset[str] = frozenset()
    priority_terms: tuple[str, ...] = ()
    reason: str = "padrao_24h"


def _parse_utc(timestamp: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _has_linkedin_anomaly(alertas_json: str | None) -> bool:
    if not alertas_json:
        return False
    try:
        alerts = json.loads(alertas_json)
    except (TypeError, ValueError):
        return False
    if not isinstance(alerts, list):
        return False
    return any(
        isinstance(alert, dict)
        and alert.get("source") == "linkedin"
        and alert.get("severity") == "high"
        and alert.get("rule") in _LINKEDIN_ANOMALY_RULES
        for alert in alerts
    )


def _entry_unfetched_terms(entry: dict) -> tuple[str, ...]:
    raw_unfetched = entry.get("unfetched_terms") or []
    return tuple(str(term).strip() for term in raw_unfetched if str(term).strip())


def _is_healthy_linkedin_entry(entry: dict, had_anomaly: bool) -> bool:
    return not (entry.get("errors") or had_anomaly)


def _recent_linkedin_runs(
    conn,
    *,
    limit: int = 40,
) -> tuple[tuple[datetime | None, dict, bool] | None, datetime | None]:
    has_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'coleta_execucoes'"
    ).fetchone()
    if not has_table:
        return None, None

    rows = conn.execute(
        "SELECT coletada_em, fontes_json, alertas_json FROM coleta_execucoes "
        "WHERE status IN ('ok', 'warning') "
        "ORDER BY coletada_em DESC LIMIT ?",
        (limit,),
    ).fetchall()
    latest: tuple[datetime | None, dict, bool] | None = None
    latest_healthy_at: datetime | None = None
    for coletada_em, fontes_json, alertas_json in rows:
        try:
            sources = json.loads(fontes_json)
        except (TypeError, ValueError):
            continue
        if not isinstance(sources, list):
            continue
        entry = next(
            (row for row in sources if isinstance(row, dict) and row.get("source") == "linkedin"),
            None,
        )
        if entry is None:
            continue
        collected_at = _parse_utc(coletada_em)
        had_anomaly = _has_linkedin_anomaly(alertas_json)
        if latest is None:
            latest = (collected_at, entry, had_anomaly)
        if latest_healthy_at is None and collected_at is not None and _is_healthy_linkedin_entry(entry, had_anomaly):
            latest_healthy_at = collected_at
            if latest is not None:
                break
    return latest, latest_healthy_at


def _window_for_elapsed(
    elapsed_hours: float | None,
    *,
    allow_short: bool,
) -> tuple[int, str]:
    if elapsed_hours is None or elapsed_hours < 0:
        return WINDOW_24H_SECONDS, "janela_24h" if allow_short else "recuperacao_pos_falha"
    if allow_short and elapsed_hours <= MAX_ELAPSED_FOR_8H:
        return WINDOW_8H_SECONDS, f"incremental_8h (ultima ha {elapsed_hours:.1f}h)"
    if allow_short and elapsed_hours <= MAX_ELAPSED_FOR_12H:
        return WINDOW_12H_SECONDS, f"incremental_12h (ultima ha {elapsed_hours:.1f}h)"
    if elapsed_hours <= MAX_ELAPSED_FOR_24H:
        if allow_short:
            return WINDOW_24H_SECONDS, f"janela_24h (ultima ha {elapsed_hours:.1f}h)"
        return WINDOW_24H_SECONDS, "recuperacao_pos_falha"
    if elapsed_hours <= MAX_ELAPSED_FOR_48H:
        return WINDOW_48H_SECONDS, f"recuperacao_48h (ultima saudavel ha {elapsed_hours:.1f}h)"
    return WINDOW_72H_SECONDS, f"recuperacao_72h (ultima saudavel ha {elapsed_hours:.1f}h)"


def plan_linkedin_collection(
    db_path: str | Path | None,
    *,
    now: datetime | None = None,
) -> LinkedInPlan:
    """Planeja janela, IDs conhecidos e termos prioritarios a partir do banco."""
    if db_path is None:
        return LinkedInPlan(reason="sem_banco")
    path = Path(db_path)
    if not path.is_file():
        return LinkedInPlan(reason="banco_inexistente")

    reference_now = (now or datetime.now(UTC)).astimezone(UTC)
    with closing(connect_sqlite(path, read_only=True)) as conn:
        has_vagas = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'vagas'"
        ).fetchone()
        known_ids = (
            frozenset(
                str(row[0])
                for row in conn.execute(
                    "SELECT external_id FROM vagas WHERE source = 'linkedin'"
                )
                if row[0]
            )
            if has_vagas
            else frozenset()
        )
        latest, latest_healthy_at = _recent_linkedin_runs(conn)

    if latest is None:
        return LinkedInPlan(
            window_seconds=WINDOW_24H_SECONDS,
            collection_profile=linkedin_collection_profile(WINDOW_24H_SECONDS),
            known_ids=known_ids,
            reason="sem_historico",
        )

    collected_at, entry, had_anomaly = latest
    unfetched_terms = _entry_unfetched_terms(entry)
    healthy_elapsed = (
        (reference_now - latest_healthy_at).total_seconds() / 3600
        if latest_healthy_at is not None
        else None
    )

    if not _is_healthy_linkedin_entry(entry, had_anomaly):
        window, reason = _window_for_elapsed(healthy_elapsed, allow_short=False)
        return LinkedInPlan(
            window_seconds=window,
            collection_profile=linkedin_collection_profile(window),
            known_ids=known_ids,
            priority_terms=unfetched_terms,
            reason=reason,
        )

    if collected_at is None:
        return LinkedInPlan(
            window_seconds=WINDOW_24H_SECONDS,
            collection_profile=linkedin_collection_profile(WINDOW_24H_SECONDS),
            known_ids=known_ids,
            reason="data_invalida",
        )

    elapsed_hours = (reference_now - collected_at).total_seconds() / 3600
    window, reason = _window_for_elapsed(elapsed_hours, allow_short=not unfetched_terms)
    return LinkedInPlan(
        window_seconds=window,
        collection_profile=linkedin_collection_profile(window),
        known_ids=known_ids,
        priority_terms=unfetched_terms,
        reason=reason,
    )
