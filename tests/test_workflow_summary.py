"""Testes dos resumos Markdown dos workflows e do resumo JSON do importador."""

from __future__ import annotations

import json

from scraper.enrichment import EnrichmentSummary, write_summary
from scraper.models import Job, SourceStats
from scraper.pipeline import PipelineResult
from scraper.config import Settings
from scraper.quality import build_metrics, write_metrics
from scripts import import_csv, workflow_summary
from storage.database import init_db
import main


def _sample_metrics() -> dict:
    jobs = [
        Job(source="gupy", external_id="1", title="Dev Python Jr"),
        Job(source="vagas", external_id="2", title="Analista de Dados Jr"),
    ]
    stats = [
        SourceStats("gupy", raw_jobs=120, requests_made=10),
        SourceStats("vagas", raw_jobs=80, requests_made=8),
        SourceStats(
            "linkedin",
            raw_jobs=0,
            requests_made=3,
            errors=["linkedin: coleta interrompida por bloqueio HTTP 429."],
            unfetched_terms=["python junior", "dados junior"],
        ),
    ]
    funnel = {
        "raw_jobs": 200,
        "dropped_intermediaries": 5,
        "after_intermediaries": 195,
        "dropped_seniority": 100,
        "after_seniority": 95,
        "duplicates": 20,
        "after_deduplication": 75,
        "dropped_non_tech": 73,
        "eligible_jobs": 2,
    }
    return build_metrics(jobs, stats, raw_jobs=200, requests=21, full_scope=True, funnel=funnel)


def test_resumo_coleta_exibe_funil_e_tabela_por_fonte():
    metrics = _sample_metrics()

    markdown = workflow_summary.render_collect_summary(metrics)

    assert "⚠️ Parcial (falha em: `linkedin`)" in markdown
    assert "| Coletadas nos portais (brutas) | 200 | — | 100,0% |" in markdown
    assert "| Após filtro de senioridade | 95 | -100 | 47,5% |" in markdown
    assert "| **Elegíveis (tech, júnior/estágio/trainee)** | **2** | **-73** | **1,0%** |" in markdown
    assert "| `gupy` | ✅ OK | 120 | 1 | 10 |" in markdown
    assert "| `linkedin` | ⚠️ Erro | 0 | 0 | 3 |" in markdown
    assert "2 termo(s) pendente(s)" in markdown


def test_resumo_consolidacao_exibe_fluxo_enriquecimento_e_entregas(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path)
    metrics_path = write_metrics(_sample_metrics(), tmp_path / "metrics.json")
    import_path = tmp_path / "import-summary.json"
    import_path.write_text(json.dumps({
        "schema_version": 1,
        "csvs": ["vagas.csv"],
        "criadas": 15,
        "atualizadas": 42,
        "sem_data": 1,
        "nao_tech": 0,
        "total": 13616,
    }), encoding="utf-8")
    enrich_path = tmp_path / "enrich-linkedin.json"
    summary = EnrichmentSummary(selected=8, attempted=7, enriched=5, closed=1)
    summary.leave_pending("http_429", failed=True)
    summary.leave_pending("lote_interrompido_apos_429", skipped=True)
    write_summary(enrich_path, {"linkedin": summary})
    freshness_path = tmp_path / "freshness.json"
    freshness_path.write_text(json.dumps({"state": "stale", "age_hours": 26.5}), encoding="utf-8")
    out_md = tmp_path / "summary.md"

    code = workflow_summary.main([
        "consolidation",
        "--metrics", str(metrics_path),
        "--import-summary", str(import_path),
        "--enrich-summary", str(enrich_path),
        "--db", str(db_path),
        "--freshness-json", str(freshness_path),
        "--dia", "2026-12-04",
        "--execucao", "cron",
        "--rodada", "1",
        "--snapshot-id", "abcdef1234567890",
        "--release-outcome", "success",
        "--parquet-outcome", "success",
        "--kaggle-outcome", "failure",
        "--pages-outcome", "success",
        "--output", str(out_md),
    ])
    content = out_md.read_text(encoding="utf-8")

    assert code == 0
    assert "`cron #1`" in content
    assert "| Coletadas nos portais (brutas) | 200 |" in content
    assert "| **Novas vagas inseridas no banco** | **15** |" in content
    assert "| Vagas já existentes atualizadas | 42 |" in content
    assert "⚠️ Atrasado (26,5h sem coleta completa)" in content
    assert "| `linkedin` | 8 | 7 | **5** | 1 | 0 | 2 |" in content
    assert "`http_429` (1)" in content
    assert "| Kaggle Dataset | ❌ Falhou |" in content
    assert "Publicar Snapshot no Kaggle e Hugging Face" in content


def test_resumo_coleta_nao_falha_quando_metrics_ausente(tmp_path, monkeypatch):
    summary_file = tmp_path / "step-summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary_file))

    code = workflow_summary.main(["collect", "--metrics", str(tmp_path / "nao-existe.json")])

    assert code == 0
    assert "não foi gerado" in summary_file.read_text(encoding="utf-8")


def test_resumo_enriquecimento_manual_e_source_errors(tmp_path):
    enrich_path = tmp_path / "enrich.json"
    write_summary(enrich_path, {"gupy": EnrichmentSummary(selected=3, attempted=3, enriched=3)})
    out_enrich = tmp_path / "enrich-summary.md"
    out_err = tmp_path / "errors-summary.md"

    assert workflow_summary.main([
        "enrichment",
        "--enrich-summary", str(enrich_path),
        "--db", str(tmp_path / "inexistente.db"),
        "--snapshot-id", "1234567890abcdef",
        "--release-outcome", "success",
        "--output", str(out_enrich),
    ]) == 0
    assert workflow_summary.main([
        "source-errors",
        "--failed-sources", '["linkedin"]',
        "--output", str(out_err),
    ]) == 0

    assert "**Enriquecidas:** **3**" in out_enrich.read_text(encoding="utf-8")
    assert "`linkedin`" in out_err.read_text(encoding="utf-8")


def test_import_csv_gera_summary_json_acumulado(tmp_path, csv_vagas_minimo):
    db_path = tmp_path / "vagas.db"
    summary_path = tmp_path / "import-summary.json"

    code = import_csv.main([
        "--csv", str(csv_vagas_minimo),
        "--csv", str(csv_vagas_minimo),
        "--db", str(db_path),
        "--summary-json", str(summary_path),
    ])
    payload = json.loads(summary_path.read_text(encoding="utf-8"))

    assert code == 0
    assert payload["schema_version"] == 1
    assert payload["criadas"] == 1
    assert payload["atualizadas"] == 1
    assert payload["total"] == 1
    assert len(payload["csvs"]) == 2


def test_cli_print_result_mostra_funil_e_resumo_por_fonte(capsys):
    metrics = _sample_metrics()
    result = PipelineResult(
        jobs=[
            Job(source="gupy", external_id="1", title="Dev Python Jr"),
            Job(source="vagas", external_id="2", title="Analista de Dados Jr"),
        ],
        ranking=[{"posicao": 1, "area": "Infraestrutura / Redes", "vagas": 2, "percentual": 100.0}],
        stats=[
            SourceStats("gupy", raw_jobs=120, requests_made=10),
            SourceStats("linkedin", raw_jobs=0, requests_made=3, errors=["HTTP 429"]),
        ],
        meta={"funnel": metrics["funnel"], "quality_alerts": []},
    )

    code = main._print_result(result, Settings())
    output = capsys.readouterr().out

    assert code == 0
    assert "FUNIL DA COLETA" in output
    assert "RESUMO POR FONTE" in output
    assert "Infraestrutura / Redes" in output
    assert "ERRO (1): HTTP 429" in output
