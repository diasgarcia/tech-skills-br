"""Planejamento incremental para reduzir chamadas redundantes no LinkedIn.

Le o banco SQLite existente em modo somente leitura para decidir:
- a janela temporal (`f_TPR`) com base na ultima coleta valida do LinkedIn;
- o conjunto de `external_id` ja conhecidos (para parada antecipada na paginacao);
- a lista de termos nao concluidos na rodada anterior (para priorizar a retomada).

Se a rodada anterior do LinkedIn falhou, sofreu anomalia de volume ou ficou
incompleta, a janela volta automaticamente para 24 horas (`r86400`).
"""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path

from api.database import connect_sqlite

logger = logging.getLogger(__name__)

PROFILE_VERSION = "v5"
WINDOW_24H_SECONDS = 86400
WINDOW_12H_SECONDS = 43200
WINDOW_8H_SECONDS = 28800

# Limites de tempo decorrido desde a ultima rodada saudavel do LinkedIn.
# As rodadas automaticas ocorrem a cada ~5h (09:16, 14:16, 19:16 BRT):
# <= 6.5h usa janela de 8h (margem de 1.5h-3h); <= 10.5h usa 12h; acima
# disso (inclusive a rodada da manha apos ~14h) usa 24h completo.
MAX_ELAPSED_FOR_8H = 6.5
MAX_ELAPSED_FOR_12H = 10.5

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
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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


def _latest_linkedin_run(conn) -> tuple[datetime | None, dict, bool] | None:
    has_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'coleta_execucoes'"
    ).fetchone()
    if not has_table:
        return None

    rows = conn.execute(
        "SELECT coletada_em, fontes_json, alertas_json FROM coleta_execucoes "
        "WHERE status IN ('ok', 'warning') "
        "ORDER BY coletada_em DESC LIMIT 20"
    ).fetchall()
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
        if entry is not None:
            return _parse_utc(coletada_em), entry, _has_linkedin_anomaly(alertas_json)
    return None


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

    reference_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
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
        latest = _latest_linkedin_run(conn)

    if latest is None:
        return LinkedInPlan(
            window_seconds=WINDOW_24H_SECONDS,
            collection_profile=linkedin_collection_profile(WINDOW_24H_SECONDS),
            known_ids=known_ids,
            reason="sem_historico",
        )

    collected_at, entry, had_anomaly = latest
    errors = entry.get("errors") or []
    raw_unfetched = entry.get("unfetched_terms") or []
    unfetched_terms = tuple(
        str(term).strip() for term in raw_unfetched if str(term).strip()
    )

    if errors or had_anomaly or unfetched_terms:
        return LinkedInPlan(
            window_seconds=WINDOW_24H_SECONDS,
            collection_profile=linkedin_collection_profile(WINDOW_24H_SECONDS),
            known_ids=known_ids,
            priority_terms=unfetched_terms,
            reason="recuperacao_pos_falha",
        )

    if collected_at is None:
        return LinkedInPlan(
            window_seconds=WINDOW_24H_SECONDS,
            collection_profile=linkedin_collection_profile(WINDOW_24H_SECONDS),
            known_ids=known_ids,
            reason="data_invalida",
        )

    elapsed_hours = (reference_now - collected_at).total_seconds() / 3600
    if 0 <= elapsed_hours <= MAX_ELAPSED_FOR_8H:
        window = WINDOW_8H_SECONDS
        reason = f"incremental_8h (ultima ha {elapsed_hours:.1f}h)"
    elif MAX_ELAPSED_FOR_8H < elapsed_hours <= MAX_ELAPSED_FOR_12H:
        window = WINDOW_12H_SECONDS
        reason = f"incremental_12h (ultima ha {elapsed_hours:.1f}h)"
    else:
        window = WINDOW_24H_SECONDS
        reason = f"janela_24h (ultima ha {elapsed_hours:.1f}h)"

    return LinkedInPlan(
        window_seconds=window,
        collection_profile=linkedin_collection_profile(window),
        known_ids=known_ids,
        reason=reason,
    )
