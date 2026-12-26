from pathlib import Path
import os
import shutil
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_DIR = ROOT / ".github" / "workflows"
ACTIONS_DIR = ROOT / ".github" / "actions"
PAGES_JOBS = [
    ("daily_scraper.yml", "scrape-and-update", "deploy-pages", "consolidation"),
    ("enrich_manual.yml", "enrich", "deploy-pages", "snapshot"),
    ("deploy_pages.yml", "build", "deploy", "snapshot"),
]


def test_workflows_sao_yaml_validos():
    for path in WORKFLOW_DIR.glob("*.yml"):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(payload, dict), path.name
        assert payload.get("jobs"), path.name
    for path in ACTIONS_DIR.glob("*/action.yml"):
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(payload, dict), path
        assert payload.get("runs", {}).get("using") == "composite", path


def test_workflows_usam_actions_compativeis_com_node_24():
    content = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (*WORKFLOW_DIR.glob("*.yml"), *ACTIONS_DIR.glob("*/action.yml"))
    )

    assert "actions/checkout@v4" not in content
    assert "actions/setup-python@v5" not in content
    assert "actions/setup-node@v4" not in content
    assert "actions/upload-artifact@v4" not in content
    assert "actions/download-artifact@v4" not in content
    assert "actions/upload-pages-artifact@v3" not in content
    assert "actions/deploy-pages@v4" not in content
    assert "actions/configure-pages@v5" not in content


def test_ci_mantem_apenas_python_312():
    content = (WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8")

    assert "python-version: \"3.12\"" in content
    assert "matrix.python-version" not in content


def test_pages_mantem_nome_e_ambiente_originais():
    payload = yaml.safe_load((WORKFLOW_DIR / "deploy_pages.yml").read_text(encoding="utf-8"))

    assert payload["name"] == "Deploy Cloudflare Pages"
    assert payload["jobs"]["deploy"]["environment"]["name"] == "cloudflare-pages"


def test_coleta_diaria_valida_qualidade_e_registra_frescor_antes_da_release():
    content = (WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8")

    assert "--quality-gate" in content
    assert "python scripts/collection_health.py check" in content
    assert "python scripts/collection_health.py record" in content
    assert content.index("collection_health.py check") < content.index("scripts/import_csv.py")
    assert content.index("collection_health.py record") < content.index("release_snapshot.py publish")


def test_coleta_diaria_preserva_metricas_e_nao_mascara_falhas_com_tee():
    content = (WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8")

    assert content.count("set -o pipefail") == 2
    assert "output/collection_metrics.json" in content
    assert "status --max-age-hours 24 --warn-only > data/freshness.json" in content


def test_falha_ou_anomalia_de_fonte_so_encerra_workflow_depois_do_pages():
    content = (WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8")
    jobs = yaml.safe_load(content)["jobs"]
    collection = jobs["scrape-and-update"]
    final = jobs["report-source-errors"]
    health = next(step for step in collection["steps"] if step.get("id") == "health")
    consolidation = next(step for step in collection["steps"] if step.get("id") == "consolidation")
    recovery = next(step for step in collection["steps"] if step.get("if", "").startswith("failure()"))

    assert jobs["deploy-pages"]["needs"] == "scrape-and-update"
    assert final["needs"] == ["scrape-and-update", "deploy-pages"]
    assert "!cancelled()" in final["if"]
    assert "needs.scrape-and-update.result == 'success'" in final["if"]
    assert "needs.scrape-and-update.outputs.has_source_errors == 'true'" in final["if"]
    assert collection["outputs"]["has_source_errors"] == "${{ steps.health.outputs.has_source_errors }}"
    assert "scripts/collection_health.py check" in health["run"]
    assert "scripts/release_snapshot.py publish" in consolidation["run"]
    exporter = next(step for step in collection["steps"] if step.get("id") == "export_parquet")
    kaggle = next(step for step in collection["steps"] if step.get("id") == "kaggle")
    hf = next(step for step in collection["steps"] if "scripts/publish_huggingface.py" in step.get("run", ""))
    assert collection["steps"].index(health) < collection["steps"].index(consolidation)
    assert collection["steps"].index(consolidation) < collection["steps"].index(exporter)
    assert "scripts/export_dataset.py" in exporter["run"]
    assert "scripts/export_kaggle.py --publish-only" in kaggle["run"]
    assert all(step["continue-on-error"] for step in (exporter, kaggle, hf))
    assert all("steps.export_parquet.outcome == 'success'" in step["if"] for step in (kaggle, hf))
    assert "has_source_errors == 'true'" in recovery["if"]
    assert "::error title=Coleta parcial::" in final["steps"][0]["run"]
    assert "Falha ou anomalia nas fontes" in final["steps"][0]["run"]
    assert final["steps"][0]["run"].rstrip().endswith("exit 1")
    assert "continue-on-error" not in final["steps"][0]


def test_commit_diario_recebe_o_mesmo_dia_de_brasilia_usado_no_titulo():
    content = (WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8")

    assert "TZ=America/Sao_Paulo date +'DATA_HOJE=%d/%m/%Y%nDIA_RESUMO=%Y-%m-%d'" in content
    assert '--dia "$DIA_RESUMO"' in content
    assert 'python scripts/report_db.py --dia "$DIA_RESUMO"' in content
    assert "dia: ${{ env.DIA_RESUMO }}" in content
    assert content.index("collection_health.py record") < content.index("scripts/resumo_commit.py")


@pytest.mark.parametrize("workflow,producer_id,deploy_id,step_id", PAGES_JOBS)
def test_pages_nao_mantem_o_banco_bloqueado(workflow, producer_id, deploy_id, step_id):
    payload = yaml.safe_load((WORKFLOW_DIR / workflow).read_text(encoding="utf-8"))
    producer = payload["jobs"][producer_id]
    deploy = payload["jobs"][deploy_id]

    assert "concurrency" not in payload
    assert producer["concurrency"] == {"group": "vagas-snapshot-latest", "cancel-in-progress": False}
    assert "environment" not in producer
    assert deploy["needs"] == producer_id
    assert deploy["concurrency"] == {"group": "vagas-pages-deploy", "cancel-in-progress": True}
    assert deploy["environment"]["name"] == "cloudflare-pages"
    assert producer["outputs"]["snapshot_id"] == f"${{{{ steps.{step_id}.outputs.snapshot_id }}}}"


@pytest.mark.parametrize("workflow,producer_id,deploy_id,step_id", PAGES_JOBS)
def test_pages_confere_snapshot_antes_de_publicar(workflow, producer_id, deploy_id, step_id):
    payload = yaml.safe_load((WORKFLOW_DIR / workflow).read_text(encoding="utf-8"))
    producer = payload["jobs"][producer_id]
    deploy = payload["jobs"][deploy_id]
    capture = next(step for step in producer["steps"] if step.get("id") == step_id)
    checkout = deploy["steps"][0]
    guard = next(step for step in deploy["steps"] if step.get("id") == "snapshot")
    publication = next(step for step in deploy["steps"] if step.get("id") == "deployment")
    action = yaml.safe_load((ACTIONS_DIR / "check-pages-snapshot" / "action.yml").read_text(encoding="utf-8"))
    action_step = action["runs"]["steps"][0]

    assert 'echo "snapshot_id=' in capture["run"]
    assert checkout["uses"] == "actions/checkout@v7"
    assert checkout["with"]["sparse-checkout"] == ".github/actions"
    assert guard["uses"] == "./.github/actions/check-pages-snapshot"
    assert guard["with"]["snapshot_esperado"] == f"${{{{ needs.{producer_id}.outputs.snapshot_id }}}}"
    assert guard["with"]["snapshot_repo"] == "${{ vars.SNAPSHOT_REPO }}"
    assert '--repo "$SNAPSHOT_REPO_TARGET" --pattern snapshot.json' in action_step["run"]
    assert "jq -er" in action_step["run"]
    assert "^[0-9a-f]{64}$" in action_step["run"]
    assert publication["if"] == "steps.snapshot.outputs.atual == 'true'"
    assert publication["uses"] == "./.github/actions/deploy-cloudflare-pages"
    assert "continue-on-error" not in guard
    assert "continue-on-error" not in publication
    assert deploy.get("permissions", payload.get("permissions"))["contents"] == "read"


def test_publicacao_datasets_continua_coordenada_com_o_banco():
    payload = yaml.safe_load((WORKFLOW_DIR / "publish_datasets.yml").read_text(encoding="utf-8"))

    assert payload["concurrency"]["group"] == (
        "${{ inputs.destino == 'hugging-face-v2026.10.27' && 'vagas-hf-v2026.10.27' || 'vagas-snapshot-latest' }}"
    )
    assert payload["concurrency"]["cancel-in-progress"] is False


@pytest.mark.parametrize(
    "expected,current,gh_status,jq_status,result,output",
    [
        ("a" * 64, "a" * 64, 0, 0, 0, "atual=true\n"),
        ("a" * 64, "b" * 64, 0, 0, 0, "atual=false\n"),
        ("", "a" * 64, 0, 0, 1, ""),
        ("a" * 64, "a" * 64, 1, 0, 1, ""),
        ("a" * 64, "", 0, 1, 1, ""),
    ],
)
def test_verificacao_pages_nao_mascara_falhas(tmp_path, expected, current, gh_status, jq_status, result, output):
    git_bash = Path("C:/Program Files/Git/bin/bash.exe")
    bash = str(git_bash) if os.name == "nt" and git_bash.exists() else shutil.which("bash")
    if bash is None:
        pytest.skip("Bash indisponivel para validar o passo do runner Linux.")
    action = yaml.safe_load((ACTIONS_DIR / "check-pages-snapshot" / "action.yml").read_text(encoding="utf-8"))
    guard = action["runs"]["steps"][0]
    output_path = tmp_path / "output"
    env = {
        **os.environ,
        "SNAPSHOT_ESPERADO": expected,
        "SNAPSHOT_TESTE": current,
        "GH_STATUS": str(gh_status),
        "JQ_STATUS": str(jq_status),
        "GITHUB_REPOSITORY": "teste/repo",
        "RUNNER_TEMP": tmp_path.as_posix(),
        "GITHUB_OUTPUT": output_path.as_posix(),
        "GITHUB_STEP_SUMMARY": (tmp_path / "summary").as_posix(),
    }
    mocks = 'gh() { return "$GH_STATUS"; }\njq() { echo "$SNAPSHOT_TESTE"; return "$JQ_STATUS"; }\n'

    completed = subprocess.run(
        [bash, "--noprofile", "--norc", "-e", "-o", "pipefail"],
        input=mocks + guard["run"], env=env, text=True, capture_output=True, timeout=10,
    )

    assert completed.returncode == result, completed.stderr
    assert (output_path.read_text(encoding="utf-8") if output_path.exists() else "") == output


def test_coleta_diaria_separa_coleta_e_enriquecimento_em_runners_distintos():
    payload = yaml.safe_load((WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8"))
    jobs = payload["jobs"]
    collect = jobs["collect"]
    consolidation_job = jobs["scrape-and-update"]

    assert consolidation_job["needs"] == "collect"
    assert collect["concurrency"] == {"group": "vagas-collect", "cancel-in-progress": False}
    assert collect["permissions"] == {"contents": "read"}

    collect_step = next(step for step in collect["steps"] if step.get("id") == "collect")
    assert "--state-db data/vagas.db" in collect_step["run"]
    assert "jq -er" in collect_step["run"]
    assert "output/collection_metrics.json" in collect_step["run"]
    assert any(step.get("uses") == "actions/upload-artifact@v7" for step in collect["steps"])
    assert any(step.get("uses") == "actions/download-artifact@v8" for step in consolidation_job["steps"])
    assert any(step.get("uses") == "./.github/actions/commit-data" for step in consolidation_job["steps"])

    enrich_step = next(
        step for step in consolidation_job["steps"] if step.get("id") == "enrich"
    )
    assert "scripts/enrich_descriptions.py --limit 40 --delay 2.0" in enrich_step["run"]
    assert any(
        "scripts/workflow_summary.py collect" in step.get("run", "")
        for step in collect["steps"]
    )
    assert any(
        "scripts/workflow_summary.py consolidation" in step.get("run", "")
        for step in consolidation_job["steps"]
    )


def test_build_pages_compila_site_angular_e_ci_valida_site():
    action = yaml.safe_load(
        (ACTIONS_DIR / "build-pages-site" / "action.yml").read_text(encoding="utf-8")
    )
    steps = action["runs"]["steps"]
    setup_node = next(step for step in steps if step.get("uses") == "actions/setup-node@v7")
    build_step = next(
        step for step in steps if "npm run build -- --base-href /" in step.get("run", "")
    )
    pages_step = next(
        step for step in steps if "python scripts/build_pages.py" in step.get("run", "")
    )

    assert setup_node["with"]["node-version-file"] == "site/.nvmrc"
    assert "npm ci" in build_step["run"]
    assert steps.index(build_step) < steps.index(pages_step)

    ci = yaml.safe_load((WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8"))
    site_job = ci["jobs"]["site"]
    site_runs = "\n".join(step.get("run", "") for step in site_job["steps"])
    assert site_job["defaults"]["run"]["working-directory"] == "site"
    assert any(step.get("uses") == "actions/setup-node@v7" for step in site_job["steps"])
    for command in ("npm ci", "npm run lint", "npm run format:check", "npm test", "npm run build"):
        assert command in site_runs


def test_enriquecimento_manual_expoe_limite_e_delay_opcionais():
    payload = yaml.safe_load((WORKFLOW_DIR / "enrich_manual.yml").read_text(encoding="utf-8"))
    triggers = payload.get("on") or payload.get(True)
    inputs = triggers["workflow_dispatch"]["inputs"]
    enrich_steps = payload["jobs"]["enrich"]["steps"]

    assert inputs["limite_linkedin"] is not None
    assert inputs["delay_linkedin"]["default"] == "2.0"
    assert any(step.get("uses") == "./.github/actions/commit-data" for step in enrich_steps)


def test_workflows_protegem_corpus_bruto_com_repo_privado_e_artefatos_sem_texto():
    daily = (WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8")
    enrich = (WORKFLOW_DIR / "enrich_manual.yml").read_text(encoding="utf-8")
    pages = (WORKFLOW_DIR / "deploy_pages.yml").read_text(encoding="utf-8")
    datasets = (WORKFLOW_DIR / "publish_datasets.yml").read_text(encoding="utf-8")

    for content in (daily, enrich, pages, datasets):
        assert "SNAPSHOT_REPO: ${{ vars.SNAPSHOT_REPO }}" in content
        assert "SNAPSHOT_REPO_TOKEN: ${{ secrets.SNAPSHOT_REPO_TOKEN }}" in content
    assert "coleta-bruta.tar.gz.enc" in daily
    assert "seed/vagas.csv" not in daily
    assert "path: data/\n" not in enrich


def test_ci_valida_api_edge_com_lint_typecheck_e_cobertura():
    ci = yaml.safe_load((WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8"))
    api_job = ci["jobs"]["api"]
    api_runs = "\n".join(step.get("run", "") for step in api_job["steps"])

    assert api_job["defaults"]["run"]["working-directory"] == "api-edge"
    assert any(step.get("uses") == "actions/setup-node@v7" for step in api_job["steps"])
    for command in (
        "npm ci",
        "npm run lint",
        "npm run format:check",
        "npm run typecheck",
        "npm run test:coverage",
    ):
        assert command in api_runs


def test_pages_empacota_worker_edge_e_sincroniza_d1_como_replica_nao_bloqueante():
    build_action = yaml.safe_load(
        (ACTIONS_DIR / "build-pages-site" / "action.yml").read_text(encoding="utf-8")
    )
    build_runs = "\n".join(step.get("run", "") for step in build_action["runs"]["steps"])
    assert "wrangler pages functions build functions" in build_runs
    assert "--outdir _site/_worker.js" in build_runs
    assert "--output-routes-path _site/_routes.json" in build_runs

    sync_action = yaml.safe_load(
        (ACTIONS_DIR / "sync-cloudflare-d1" / "action.yml").read_text(encoding="utf-8")
    )
    sync_runs = "\n".join(step.get("run", "") for step in sync_action["runs"]["steps"])
    assert "wrangler d1 migrations apply tech-skills-br-db --remote" in sync_runs
    assert "python scripts/sync_d1.py" in sync_runs

    daily = yaml.safe_load((WORKFLOW_DIR / "daily_scraper.yml").read_text(encoding="utf-8"))
    daily_steps = daily["jobs"]["scrape-and-update"]["steps"]
    daily_d1 = next(step for step in daily_steps if step.get("id") == "cloudflare_d1")
    assert daily_d1["uses"] == "./.github/actions/sync-cloudflare-d1"
    assert daily_d1["continue-on-error"] is True
    assert "vars.CLOUDFLARE_D1_DATABASE_ID != ''" in daily_d1["if"]

    enrich = yaml.safe_load((WORKFLOW_DIR / "enrich_manual.yml").read_text(encoding="utf-8"))
    enrich_steps = enrich["jobs"]["enrich"]["steps"]
    enrich_d1 = next(step for step in enrich_steps if step.get("id") == "cloudflare_d1")
    assert enrich_d1["uses"] == "./.github/actions/sync-cloudflare-d1"
    assert enrich_d1["continue-on-error"] is True

    deploy_pages = yaml.safe_load((WORKFLOW_DIR / "deploy_pages.yml").read_text(encoding="utf-8"))
    triggers = deploy_pages.get("on") or deploy_pages.get(True)
    push_paths = triggers["push"]["paths"]
    assert "api-edge/**" in push_paths
    assert "functions/**" in push_paths
    assert "migrations/d1/**" in push_paths

