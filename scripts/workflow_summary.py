"""Gera resumos em Markdown (GitHub Step Summary) para os workflows do Actions.

Subcomandos:
    python scripts/workflow_summary.py collect --metrics output/collection_metrics.json
    python scripts/workflow_summary.py consolidation --metrics ... --import-summary ...
    python scripts/workflow_summary.py enrichment --enrich-summary ... --db data/vagas.db
    python scripts/workflow_summary.py source-errors --failed-sources '["linkedin"]'
"""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import date
import json
import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scraper.enrichment import read_summaries  # noqa: E402
from scraper.enrichment_queries import pending_queries  # noqa: E402
from storage.database import connect_sqlite  # noqa: E402

ORDEM_FONTES = (
    "linkedin", "solides", "gupy", "vagas", "geekhunter",
    "trampos", "infojobs", "abler", "recrutei", "jobbol",
)

OUTCOME_LABELS = {
    "success": "✅ Concluído",
    "failure": "❌ Falhou",
    "skipped": "⏭️ Pulado",
    "cancelled": "🚫 Cancelado",
    "": "—",
}


def _fmt_int(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{int(value):,}".replace(",", ".")


def _fmt_pct(part: int, total: int) -> str:
    if total <= 0:
        return "0,0%"
    return f"{100.0 * part / total:.1f}%".replace(".", ",")


def _md_cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _load_json_optional(path: Path | None) -> dict | None:
    if path is None or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _db_stats(db_path: Path | None, dia: date | None) -> dict | None:
    if db_path is None or not db_path.is_file():
        return None
    with closing(connect_sqlite(db_path, read_only=True)) as conn:
        total = conn.execute("SELECT COUNT(*) FROM vagas").fetchone()[0]
        por_fonte = dict(conn.execute("SELECT source, COUNT(*) FROM vagas GROUP BY source"))
        pendentes = {
            fonte: conn.execute(f"SELECT COUNT(*) FROM ({query})", params).fetchone()[0]
            for fonte, (query, params) in pending_queries().items()
        }
        novas_no_dia = None
        if dia is not None:
            novas_no_dia = conn.execute(
                "SELECT COUNT(*) FROM vagas WHERE date(created_at, '-3 hours') = ?",
                (dia.isoformat(),),
            ).fetchone()[0]
    return {
        "total": total,
        "por_fonte": por_fonte,
        "pendentes": pendentes,
        "novas_no_dia": novas_no_dia,
    }


def _render_funnel_table(metrics: dict) -> list[str]:
    raw = int(metrics.get("raw_jobs", 0))
    eligible = int(metrics.get("eligible_jobs", 0))
    funnel = metrics.get("funnel")
    lines = [
        "### Funil da coleta",
        "",
        "| Etapa | Vagas | Descartadas | Retenção |",
        "| --- | ---: | ---: | ---: |",
        f"| Coletadas nos portais (brutas) | {_fmt_int(raw)} | — | 100,0% |",
    ]
    if isinstance(funnel, dict):
        steps = [
            ("Após filtro de anunciantes", funnel.get("after_intermediaries"), funnel.get("dropped_intermediaries", 0)),
            ("Após filtro de senioridade", funnel.get("after_seniority"), funnel.get("dropped_seniority", 0)),
            ("Após deduplicação", funnel.get("after_deduplication"), funnel.get("duplicates", 0)),
        ]
        for label, kept, dropped in steps:
            if kept is not None:
                drop_txt = f"-{_fmt_int(dropped)}" if dropped else "0"
                lines.append(f"| {label} | {_fmt_int(kept)} | {drop_txt} | {_fmt_pct(kept, raw)} |")
        dropped_non_tech = funnel.get("dropped_non_tech", 0)
        drop_txt = f"-{_fmt_int(dropped_non_tech)}" if dropped_non_tech else "0"
        lines.append(
            f"| **Elegíveis (tech, júnior/estágio/trainee)** | **{_fmt_int(eligible)}** | "
            f"**{drop_txt}** | **{_fmt_pct(eligible, raw)}** |"
        )
    else:
        dropped_total = max(raw - eligible, 0)
        lines.append(
            f"| **Elegíveis após filtros** | **{_fmt_int(eligible)}** | "
            f"**-{_fmt_int(dropped_total)}** | **{_fmt_pct(eligible, raw)}** |"
        )
    return lines


def _format_source_notes(row: dict) -> str:
    notes: list[str] = []
    errors = row.get("errors") or []
    if errors:
        preview = "; ".join(_md_cell(err) for err in errors[:2])
        if len(errors) > 2:
            preview += f" (+{len(errors) - 2})"
        notes.append(preview)
    unfetched = row.get("unfetched_terms") or []
    if unfetched:
        notes.append(f"{len(unfetched)} termo(s) pendente(s)")
    profile = row.get("collection_profile")
    if profile and not errors:
        notes.append(f"perfil `{profile}`")
    return " · ".join(notes) if notes else "—"


def _render_sources_table(metrics: dict) -> list[str]:
    source_stats = metrics.get("source_stats") or []
    if not source_stats:
        return []
    failed = set(metrics.get("failed_sources") or [])
    alert_sources = {
        alert.get("source"): alert
        for alert in metrics.get("alerts") or []
        if alert.get("source") and alert.get("severity") == "high"
    }
    lines = [
        "### Resultado por fonte",
        "",
        "| Fonte | Status | Brutas | Elegíveis | Req. | Observações |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for row in source_stats:
        source = row["source"]
        has_err = bool(row.get("errors")) or source in failed
        if source in alert_sources:
            status = "🔴 Anomalia"
        elif has_err:
            status = "⚠️ Erro"
        else:
            status = "✅ OK"
        eligible_val = row.get("eligible_jobs")
        notes = _format_source_notes(row)
        if source in alert_sources and not row.get("errors"):
            notes = _md_cell(alert_sources[source].get("message", "Anomalia de volume"))
        lines.append(
            f"| `{source}` | {status} | {_fmt_int(row.get('raw_jobs', 0))} | "
            f"{_fmt_int(eligible_val)} | {_fmt_int(row.get('requests', 0))} | {notes} |"
        )
    return lines


def _render_alerts_section(alerts: list[dict]) -> list[str]:
    if not alerts:
        return []
    lines = ["### Alertas de qualidade", ""]
    for alert in alerts:
        icon = "🔴" if alert.get("severity") == "high" else "⚠️"
        rule = alert.get("rule", "alerta")
        msg = _md_cell(alert.get("message", ""))
        lines.append(f"- {icon} **`{rule}`**: {msg}")
    return lines


def _render_enrichment_table(
    summaries: dict[str, dict],
    pending_db: dict[str, int] | None = None,
) -> list[str]:
    if not summaries and not pending_db:
        return []
    lines = [
        "### Enriquecimento de descrições",
        "",
        "| Fonte | Selecionadas | Tentadas | Enriquecidas | Encerradas | Removidas | Pendentes (lote) | Motivos / Observações |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for source, counts in summaries.items():
        reasons = counts.get("reasons") or {}
        reason_txt = (
            ", ".join(f"`{k}` ({v})" for k, v in sorted(reasons.items()))
            if reasons else "—"
        )
        lines.append(
            f"| `{source}` | {_fmt_int(counts.get('selected', 0))} | "
            f"{_fmt_int(counts.get('attempted', 0))} | **{_fmt_int(counts.get('enriched', 0))}** | "
            f"{_fmt_int(counts.get('closed', 0))} | {_fmt_int(counts.get('removed', 0))} | "
            f"{_fmt_int(counts.get('pending', 0))} | {reason_txt} |"
        )
    if pending_db:
        fila = " · ".join(f"`{fonte}`: **{_fmt_int(qtd)}**" for fonte, qtd in pending_db.items())
        lines.extend(["", f"**Fila restante no banco:** {fila}"])
    return lines


def render_collect_summary(metrics: dict) -> str:
    failed = metrics.get("failed_sources") or []
    if failed:
        status = f"⚠️ Parcial (falha em: {', '.join(f'`{s}`' for s in failed)})"
    else:
        status = "✅ Completa"
    lines = [
        f"## Coleta de Vagas — {status}",
        "",
        f"- **Requisições totais:** {_fmt_int(metrics.get('requests', 0))}",
        "",
        *_render_funnel_table(metrics),
        "",
        *_render_sources_table(metrics),
    ]
    alerts_lines = _render_alerts_section(metrics.get("alerts") or [])
    if alerts_lines:
        lines.extend(["", *alerts_lines])
    return "\n".join(lines).strip() + "\n"


def _format_freshness(freshness_data: dict | None) -> str:
    if not freshness_data:
        return "—"
    state = freshness_data.get("state")
    age = freshness_data.get("age_hours")
    if state == "current":
        age_txt = f" ({age:.1f}h atrás)".replace(".", ",") if isinstance(age, (int, float)) else ""
        return f"✅ Atualizado{age_txt}"
    if state == "stale":
        age_txt = f" ({age:.1f}h sem coleta completa)".replace(".", ",") if isinstance(age, (int, float)) else ""
        return f"⚠️ Atrasado{age_txt}"
    return "ℹ️ Sem histórico completo"


def render_consolidation_summary(
    *,
    metrics: dict | None,
    import_summary: dict | None,
    enrich_summaries: dict[str, dict],
    db_info: dict | None,
    freshness_data: dict | None,
    execucao: str,
    rodada: str,
    dia: date | None,
    snapshot_id: str,
    deliveries: list[tuple[str, str, str]],
) -> str:
    failed_sources = (metrics or {}).get("failed_sources") or []
    any_delivery_failed = any(outcome == "failure" for _, outcome, _ in deliveries)

    if any_delivery_failed and failed_sources:
        header = f"⚠️ Consolidação concluída com alertas (fontes: {', '.join(failed_sources)} + falha em entrega)"
    elif failed_sources:
        header = f"⚠️ Consolidação concluída — coleta parcial (falha em: {', '.join(failed_sources)})"
    elif any_delivery_failed:
        header = "⚠️ Consolidação concluída — uma ou mais entregas falharam"
    else:
        header = "✅ Consolidação e publicação concluídas"

    rodada_label = f"cron #{rodada}" if execucao == "cron" else "manual"
    dia_label = f"{dia:%d/%m/%Y} (Brasília)" if dia else "—"
    snap_short = f"`{snapshot_id[:12]}`" if snapshot_id else "—"

    lines = [
        f"## {header}",
        "",
        f"**Execução:** `{rodada_label}` · **Dia:** {dia_label} · **Snapshot:** {snap_short}",
        "",
        "### Fluxo da rodada (da coleta até o banco)",
        "",
        "| Indicador | Quantidade |",
        "| --- | ---: |",
    ]
    if metrics:
        lines.append(f"| Coletadas nos portais (brutas) | {_fmt_int(metrics.get('raw_jobs'))} |")
        lines.append(f"| Elegíveis após filtros (tech, entrada) | {_fmt_int(metrics.get('eligible_jobs'))} |")
    if import_summary:
        lines.append(f"| **Novas vagas inseridas no banco** | **{_fmt_int(import_summary.get('criadas'))}** |")
        lines.append(f"| Vagas já existentes atualizadas | {_fmt_int(import_summary.get('atualizadas'))} |")
        if import_summary.get("nao_tech"):
            lines.append(f"| Rejeitadas no import (fora do escopo) | {_fmt_int(import_summary.get('nao_tech'))} |")
    if db_info:
        if db_info.get("novas_no_dia") is not None and dia is not None:
            lines.append(f"| Novas acumuladas no dia ({dia:%d/%m/%Y}) | **{_fmt_int(db_info['novas_no_dia'])}** |")
        lines.append(f"| **Total atual na base SQLite** | **{_fmt_int(db_info['total'])}** |")
    lines.append(f"| Frescor global | {_format_freshness(freshness_data)} |")

    if metrics:
        lines.extend(["", *_render_funnel_table(metrics)])
        sources_table = _render_sources_table(metrics)
        if sources_table:
            lines.extend(["", *sources_table])

    enrich_table = _render_enrichment_table(
        enrich_summaries,
        db_info["pendentes"] if db_info else None,
    )
    if enrich_table:
        lines.extend(["", *enrich_table])

    if deliveries:
        lines.extend([
            "",
            "### Entregas e publicações",
            "",
            "| Entrega | Status | Detalhes |",
            "| --- | --- | --- |",
        ])
        for name, outcome, detail in deliveries:
            label = OUTCOME_LABELS.get(outcome, outcome or "—")
            lines.append(f"| {name} | {label} | {_md_cell(detail) or '—'} |")

    alerts = list((metrics or {}).get("alerts") or [])
    if alerts or any_delivery_failed:
        lines.extend(["", "### Alertas e próximos passos", ""])
        for alert in alerts:
            icon = "🔴" if alert.get("severity") == "high" else "⚠️"
            lines.append(f"- {icon} **`{alert.get('rule', 'alerta')}`**: {_md_cell(alert.get('message', ''))}")
        if failed_sources:
            lines.append(
                "- ℹ️ As vagas anteriores das fontes com falha foram preservadas e o job final "
                "`report-source-errors` encerrará a run em vermelho apenas para visibilidade."
            )
        if any_delivery_failed:
            lines.append(
                "- 🔁 A release `latest` foi preservada. Para reenviar réplicas sem coletar de novo, "
                "execute o workflow **Publicar Snapshot no Kaggle e Hugging Face**."
            )

    return "\n".join(lines).strip() + "\n"


def render_enrichment_summary(
    *,
    enrich_summaries: dict[str, dict],
    db_info: dict | None,
    snapshot_id: str,
    deliveries: list[tuple[str, str, str]],
) -> str:
    snap_short = f"`{snapshot_id[:12]}`" if snapshot_id else "—"
    total_enriched = sum(int(item.get("enriched", 0)) for item in enrich_summaries.values())
    total_attempted = sum(int(item.get("attempted", 0)) for item in enrich_summaries.values())
    lines = [
        "## Enriquecimento Manual de Vagas",
        "",
        f"**Tentadas:** {_fmt_int(total_attempted)} · **Enriquecidas:** **{_fmt_int(total_enriched)}** · **Snapshot:** {snap_short}",
    ]
    if db_info:
        lines.append(f"**Total na base:** {_fmt_int(db_info['total'])} vagas")
    enrich_table = _render_enrichment_table(
        enrich_summaries,
        db_info["pendentes"] if db_info else None,
    )
    if enrich_table:
        lines.extend(["", *enrich_table])
    if deliveries:
        lines.extend([
            "",
            "### Entregas",
            "",
            "| Entrega | Status | Detalhes |",
            "| --- | --- | --- |",
        ])
        for name, outcome, detail in deliveries:
            lines.append(f"| {name} | {OUTCOME_LABELS.get(outcome, outcome or '—')} | {_md_cell(detail) or '—'} |")
    return "\n".join(lines).strip() + "\n"


def render_source_errors_summary(failed_sources: list[str]) -> str:
    sources_md = ", ".join(f"`{src}`" for src in failed_sources) if failed_sources else "não informadas"
    return (
        "## ⚠️ Rodada parcial sinalizada após as publicações\n\n"
        f"- **Fontes com falha ou anomalia:** {sources_md}\n"
        "- **Dados salvos:** todas as fontes saudáveis foram importadas, enriquecidas e publicadas normalmente.\n"
        "- **Preservação:** as vagas anteriores das fontes com falha continuam intactas na base.\n"
        "- **Recuperação:** na próxima rodada saudável, o LinkedIn volta automaticamente para a janela de 24h "
        "e prioriza os termos não consultados.\n"
    )


def _write_summary(markdown: str, output_path: Path | None) -> None:
    target = output_path
    if target is None:
        env_path = os.getenv("GITHUB_STEP_SUMMARY")
        if env_path:
            target = Path(env_path)
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write("\n" + markdown)
    else:
        print(markdown, end="")


def _load_enrich_summaries(paths: list[Path] | None) -> dict[str, dict]:
    existing = [path for path in (paths or []) if path.is_file()]
    return read_summaries(existing) if existing else {}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_collect = sub.add_parser("collect", help="Resumo do job de coleta.")
    p_collect.add_argument("--metrics", type=Path, default=Path("output/collection_metrics.json"))
    p_collect.add_argument("--output", type=Path, default=None)

    p_cons = sub.add_parser("consolidation", help="Resumo do job de consolidacao e publicacao.")
    p_cons.add_argument("--metrics", type=Path, default=Path("output/collection_metrics.json"))
    p_cons.add_argument("--import-summary", type=Path, default=None)
    p_cons.add_argument("--enrich-summary", type=Path, action="append", default=None)
    p_cons.add_argument("--db", type=Path, default=Path("data/vagas.db"))
    p_cons.add_argument("--freshness-json", type=Path, default=None)
    p_cons.add_argument("--dia", type=date.fromisoformat, default=None)
    p_cons.add_argument("--execucao", default="manual")
    p_cons.add_argument("--rodada", default="manual")
    p_cons.add_argument("--snapshot-id", default="")
    p_cons.add_argument("--release-outcome", default="")
    p_cons.add_argument("--parquet-outcome", default="")
    p_cons.add_argument("--hf-outcome", default="")
    p_cons.add_argument("--kaggle-outcome", default="")
    p_cons.add_argument("--notebook-outcome", default="")
    p_cons.add_argument("--commit-outcome", default="")
    p_cons.add_argument("--pages-outcome", default="")
    p_cons.add_argument("--output", type=Path, default=None)

    p_enrich = sub.add_parser("enrichment", help="Resumo do workflow de enriquecimento manual.")
    p_enrich.add_argument("--enrich-summary", type=Path, action="append", default=None)
    p_enrich.add_argument("--db", type=Path, default=Path("data/vagas.db"))
    p_enrich.add_argument("--snapshot-id", default="")
    p_enrich.add_argument("--release-outcome", default="")
    p_enrich.add_argument("--commit-outcome", default="")
    p_enrich.add_argument("--pages-outcome", default="")
    p_enrich.add_argument("--output", type=Path, default=None)

    p_err = sub.add_parser("source-errors", help="Resumo do job final de sinalizacao de falha.")
    p_err.add_argument("--failed-sources", default="[]")
    p_err.add_argument("--output", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "collect":
        metrics = _load_json_optional(args.metrics)
        if not metrics:
            _write_summary("## Coleta de Vagas\n\n⚠️ `collection_metrics.json` não foi gerado.\n", args.output)
            return 0
        _write_summary(render_collect_summary(metrics), args.output)
        return 0

    if args.command == "consolidation":
        metrics = _load_json_optional(args.metrics)
        import_summary = _load_json_optional(args.import_summary)
        freshness_data = _load_json_optional(args.freshness_json)
        enrich_summaries = _load_enrich_summaries(args.enrich_summary)
        db_info = _db_stats(args.db, args.dia)
        deliveries = [
            ("Release `latest` (`vagas.db` + `vagas.csv`)", args.release_outcome, args.snapshot_id[:12] if args.snapshot_id else ""),
            ("Parquet compartilhado", args.parquet_outcome, "vagas.parquet"),
            ("Hugging Face Dataset", args.hf_outcome, "dataset"),
            ("Kaggle Dataset", args.kaggle_outcome, "dataset"),
            ("Notebook Kaggle", args.notebook_outcome, "rodada 3 cron"),
            ("Commit do relatório (`docs/relatorios/`)", args.commit_outcome, "relatório Markdown"),
            ("Artefato GitHub Pages (`_site`)", args.pages_outcome, "aguardando job deploy-pages"),
        ]
        deliveries = [item for item in deliveries if item[1]]
        markdown = render_consolidation_summary(
            metrics=metrics,
            import_summary=import_summary,
            enrich_summaries=enrich_summaries,
            db_info=db_info,
            freshness_data=freshness_data,
            execucao=args.execucao,
            rodada=args.rodada,
            dia=args.dia,
            snapshot_id=args.snapshot_id,
            deliveries=deliveries,
        )
        _write_summary(markdown, args.output)
        return 0

    if args.command == "enrichment":
        enrich_summaries = _load_enrich_summaries(args.enrich_summary)
        db_info = _db_stats(args.db, None)
        deliveries = [
            ("Release `latest` (`vagas.db` + `vagas.csv`)", args.release_outcome, args.snapshot_id[:12] if args.snapshot_id else ""),
            ("Commit do relatório (`docs/relatorios/`)", args.commit_outcome, "relatório Markdown"),
            ("Artefato GitHub Pages (`_site`)", args.pages_outcome, "aguardando job deploy-pages"),
        ]
        deliveries = [item for item in deliveries if item[1]]
        markdown = render_enrichment_summary(
            enrich_summaries=enrich_summaries,
            db_info=db_info,
            snapshot_id=args.snapshot_id,
            deliveries=deliveries,
        )
        _write_summary(markdown, args.output)
        return 0

    try:
        parsed = json.loads(args.failed_sources)
        failed_list = [str(item) for item in parsed] if isinstance(parsed, list) else [str(parsed)]
    except json.JSONDecodeError:
        failed_list = [item.strip() for item in args.failed_sources.split(",") if item.strip()]
    _write_summary(render_source_errors_summary(failed_list), args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
