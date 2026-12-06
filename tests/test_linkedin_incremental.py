"""Testes do planejamento incremental e dos grupos OR do LinkedIn."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, UTC
import json
import sqlite3
from unittest.mock import MagicMock

import main
from storage.database import init_db
from scraper.config import (
    Settings,
    expand_linkedin_terms,
    load_linkedin_or_groups,
    load_search_terms,
    load_source_term_exclusions,
    load_term_match_rules,
)
from scraper.http_client import PoliteSession
from scraper.linkedin_state import (
    WINDOW_8H_SECONDS,
    WINDOW_12H_SECONDS,
    WINDOW_24H_SECONDS,
    WINDOW_48H_SECONDS,
    WINDOW_72H_SECONDS,
    linkedin_collection_profile,
    plan_linkedin_collection,
)
from scraper.models import SourceStats
from scraper.quality import build_metrics
from scraper.sources.linkedin import LinkedInSource

from test_sources import LINKEDIN_HTML
from test_sources_fetch import FakeHtmlResponse, FakeSession


def _card_html(job_id: str, title: str = "Desenvolvedor Back-end Júnior") -> str:
    return (
        LINKEDIN_HTML
        .replace("4422123289", job_id)
        .replace("Desenvolvedor Back-end Júnior", title)
    )


def _page_html(items: list[tuple[str, str]]) -> str:
    cards = [
        f'<li><div class="base-card job-search-card" data-entity-urn="urn:li:jobPosting:{jid}">'
        f'<a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/vaga-{jid}">'
        f'<span class="sr-only">{title}</span></a>'
        f'<div class="base-search-card__info">'
        f'<h3 class="base-search-card__title">{title}</h3>'
        f'<h4 class="base-search-card__subtitle">ACME</h4>'
        f'<span class="job-search-card__location">São Paulo, SP</span>'
        f'<time datetime="2026-12-03">Hoje</time>'
        f"</div></div></li>"
        for jid, title in items
    ]
    return "<ul>" + "".join(cards) + "</ul>"


def _insert_run(
    conn: sqlite3.Connection,
    *,
    run_key: str,
    collected_at: datetime,
    source_stats: list[dict],
    status: str = "ok",
    alerts: list[dict] | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO coleta_execucoes (
            run_key, coletada_em, status, escopo_completo,
            vagas_brutas, vagas_elegiveis, requisicoes, fontes_json, alertas_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_key,
            collected_at.astimezone(UTC).replace(tzinfo=None).isoformat(sep=" "),
            status,
            int(status == "ok"),
            100,
            50,
            20,
            json.dumps(source_stats),
            json.dumps(alerts or []),
        ),
    )


def test_grupos_or_do_linkedin_sao_validos_e_consistentes():
    groups = load_linkedin_or_groups()
    all_terms = set(load_search_terms())
    excluded = load_source_term_exclusions("linkedin")
    match_rules = load_term_match_rules()

    assert len(groups) >= 10
    seen_members: set[str] = set()
    for group in groups:
        consulta = str(group["consulta"])
        termos = [str(t) for t in group["termos"]]
        assert 0 < len(consulta) <= 100
        assert " OR " in consulta
        assert len(termos) >= 2
        for termo in termos:
            assert termo in all_terms
            assert termo not in excluded
            assert termo not in seen_members
            seen_members.add(termo)
        # Grupos de nicho com validacao nunca misturam termos sem validacao.
        validated = [bool(match_rules.get(t)) for t in termos]
        assert all(validated) or not any(validated), consulta


def test_expand_linkedin_terms_colapsa_apenas_grupos_com_dois_ou_mais_membros():
    terms = load_search_terms()
    match_rules = load_term_match_rules()

    effective, extra_rules = expand_linkedin_terms(terms, term_match_rules=match_rules)

    assert len(effective) < len(terms)
    assert len(effective) == 29
    assert "analista de integracoes junior" not in effective
    assert '(qa OR "analista de testes") AND junior' in effective
    assert '(dba OR "analista de rpa" OR mainframe OR embarcados) AND junior' in extra_rules
    assert {"dba", "rpa", "mainframe", "cobol", "firmware"} <= set(
        extra_rules['(dba OR "analista de rpa" OR mainframe OR embarcados) AND junior']
    )

    # Busca pontual com apenas 1 termo do grupo nao e convertida em OR.
    single, single_rules = expand_linkedin_terms(["qa junior"], term_match_rules=match_rules)
    assert single == ["qa junior"]
    assert single_rules == {}


def test_linkedin_aplica_sinais_unidos_para_grupo_de_nicho_or():
    html = _page_html([
        ("1", "Mainframe COBOL Junior"),
        ("2", "Analista Comercial Junior"),
        ("3", "Desenvolvedor Firmware Embarcado Junior"),
    ])
    session = FakeSession([FakeHtmlResponse(html), FakeHtmlResponse("")])
    source = LinkedInSource(session=session, settings=Settings(max_pages_per_term=2))

    jobs = source.fetch(["dba junior", "mainframe junior", "embarcados junior"])

    assert [job.external_id for job in jobs] == ["1", "3"]
    assert session.chamadas[0]["keywords"] == (
        '(dba OR "analista de rpa" OR mainframe OR embarcados) AND junior'
    )


def test_linkedin_usa_janela_dinamica_e_perfil_correspondente():
    session = FakeSession([FakeHtmlResponse(LINKEDIN_HTML), FakeHtmlResponse("")])
    settings = Settings(linkedin_window_seconds=WINDOW_8H_SECONDS, max_pages_per_term=2)
    source = LinkedInSource(session=session, settings=settings)

    source.fetch_term("desenvolvedor junior")

    assert session.chamadas[0]["f_TPR"] == "r28800"
    assert source.stats.collection_profile == "last-8h-v5"


def test_linkedin_reordena_termos_prioritarios_e_ignora_obsoletos(monkeypatch):
    fetched: list[str] = []
    settings = Settings(
        linkedin_priority_terms=("termo-inexistente", "devops junior", "qa junior"),
    )
    source = LinkedInSource(session=FakeSession([]), settings=settings)
    monkeypatch.setattr(source, "fetch_term", lambda term: fetched.append(term) or [])

    source.fetch(["desenvolvedor junior", "qa junior", "devops junior"])

    assert fetched == ["devops junior", "qa junior", "desenvolvedor junior"]


def test_linkedin_para_antecipadamente_apos_duas_paginas_conhecidas():
    page1 = _page_html([("100", "Desenvolvedor Python Júnior"), ("101", "Desenvolvedor Sênior")])
    page2 = _page_html([("102", "Analista de Dados Júnior"), ("103", "Recepcionista Júnior")])
    page3 = _page_html([("999", "Desenvolvedor Java Júnior")])
    session = FakeSession([
        FakeHtmlResponse(page1),
        FakeHtmlResponse(page2),
        FakeHtmlResponse(page3),  # nao deve ser buscada
    ])
    settings = Settings(
        max_pages_per_term=5,
        linkedin_known_ids=frozenset({"100", "102"}),
        linkedin_known_pages_stop=2,
    )
    source = LinkedInSource(session=session, settings=settings)

    jobs = source.fetch_term("desenvolvedor junior")

    assert session.request_count == 2
    assert {job.external_id for job in jobs} == {"100", "101", "102", "103"}


def test_linkedin_nao_para_antecipadamente_quando_ha_vaga_elegivel_nova():
    page1 = _page_html([("100", "Desenvolvedor Python Júnior")])
    page2 = _page_html([("101", "Desenvolvedor Python Júnior"), ("200", "Desenvolvedor Go Júnior")])
    page3 = _page_html([("102", "Desenvolvedor Python Júnior")])
    page4 = _page_html([("103", "Desenvolvedor Python Júnior")])
    page5 = _page_html([("999", "Desenvolvedor Rust Júnior")])
    session = FakeSession([
        FakeHtmlResponse(page1),
        FakeHtmlResponse(page2),  # zera contador porque 200 e nova elegivel
        FakeHtmlResponse(page3),  # 1a pagina conhecida seguida
        FakeHtmlResponse(page4),  # 2a pagina conhecida seguida -> para aqui
        FakeHtmlResponse(page5),  # nao deve ser buscada
    ])
    settings = Settings(
        max_pages_per_term=6,
        linkedin_known_ids=frozenset({"100", "101", "102", "103"}),
        linkedin_known_pages_stop=2,
    )
    source = LinkedInSource(session=session, settings=settings)

    jobs = source.fetch_term("desenvolvedor junior")

    assert session.request_count == 4
    assert "200" in {job.external_id for job in jobs}
    assert "999" not in {job.external_id for job in jobs}


def test_linkedin_registra_termos_pendentes_apos_bloqueio_429_e_exporta_em_metricas():
    with PoliteSession(user_agent="t", delay_seconds=0, backoff_factor=0, max_retries=3) as session:
        session.session.get = MagicMock(side_effect=[
            MagicMock(status_code=200, text=_card_html("1")),
            MagicMock(status_code=429, text="limite", headers={}),
            MagicMock(status_code=429, text="limite", headers={}),
        ])
        source = LinkedInSource(session=session, settings=Settings(max_pages_per_term=5))

        jobs = source.fetch(["primeiro", "segundo", "terceiro"])

    assert [job.external_id for job in jobs] == ["1"]
    assert source.stats.unfetched_terms == ["primeiro", "segundo", "terceiro"]
    metrics = build_metrics(jobs, [source.stats], raw_jobs=1, requests=2, full_scope=True)
    assert metrics["source_stats"][0]["unfetched_terms"] == ["primeiro", "segundo", "terceiro"]

    healthy = build_metrics(jobs, [SourceStats("linkedin", raw_jobs=1)], raw_jobs=1, requests=1, full_scope=True)
    assert "unfetched_terms" not in healthy["source_stats"][0]


def test_planejamento_linkedin_escolhe_janela_dinamica_e_recupera_pos_falha(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    now = datetime(2026, 12, 3, 17, 16, tzinfo=UTC)

    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute(
            "INSERT INTO vagas (source, external_id, title, area, enrich_encerrada) VALUES (?, ?, ?, ?, 0)",
            ("linkedin", "44112233", "Dev Python Jr", "Backend"),
        )
        conn.execute(
            "INSERT INTO vagas (source, external_id, title, area, enrich_encerrada) VALUES (?, ?, ?, ?, 0)",
            ("gupy", "99999", "Dev Java Jr", "Backend"),
        )
        conn.commit()

    # Sem historico -> 24h com known_ids carregados.
    plan_no_history = plan_linkedin_collection(db_path, now=now)
    assert plan_no_history.window_seconds == WINDOW_24H_SECONDS
    assert plan_no_history.collection_profile == linkedin_collection_profile(WINDOW_24H_SECONDS)
    assert plan_no_history.known_ids == frozenset({"44112233"})
    assert plan_no_history.priority_terms == ()

    # Ultima rodada saudavel ha 5h (+ uma rodada posterior so de gupy ignorada) -> 8h.
    with closing(sqlite3.connect(db_path)) as conn:
        _insert_run(
            conn,
            run_key="r1",
            collected_at=now - timedelta(hours=5),
            source_stats=[{"source": "linkedin", "raw_jobs": 120, "errors": []}],
        )
        _insert_run(
            conn,
            run_key="r-gupy-only",
            collected_at=now - timedelta(hours=1),
            source_stats=[{"source": "gupy", "raw_jobs": 80, "errors": []}],
        )
        conn.commit()
    plan_8h = plan_linkedin_collection(db_path, now=now)
    assert plan_8h.window_seconds == WINDOW_8H_SECONDS
    assert plan_8h.collection_profile == "last-8h-v5"

    # Ultima rodada saudavel ha 8h -> 12h.
    plan_12h = plan_linkedin_collection(db_path, now=now + timedelta(hours=3))
    assert plan_12h.window_seconds == WINDOW_12H_SECONDS
    assert plan_12h.collection_profile == "last-12h-v5"

    # Intervalo noturno (14h) -> 24h completo.
    plan_24h = plan_linkedin_collection(db_path, now=now + timedelta(hours=9))
    assert plan_24h.window_seconds == WINDOW_24H_SECONDS
    assert plan_24h.collection_profile == "last-24h-v5"

    # Rodada anterior com erro 429 e termos pendentes (mesmo ha 2h) -> volta para 24h e prioriza termos.
    with closing(sqlite3.connect(db_path)) as conn:
        _insert_run(
            conn,
            run_key="r2-blocked",
            collected_at=now - timedelta(hours=2),
            status="warning",
            source_stats=[{
                "source": "linkedin",
                "raw_jobs": 30,
                "errors": ["linkedin: coleta interrompida por bloqueio HTTP 429."],
                "unfetched_terms": ["estagio ti", "trainee AND (tecnologia OR ti)"],
            }],
        )
        conn.commit()
    plan_recovery = plan_linkedin_collection(db_path, now=now)
    assert plan_recovery.window_seconds == WINDOW_24H_SECONDS
    assert plan_recovery.priority_terms == ("estagio ti", "trainee AND (tecnologia OR ti)")
    assert plan_recovery.reason == "recuperacao_pos_falha"


def test_planejamento_linkedin_volta_para_24h_apos_anomalia_de_volume(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    now = datetime(2026, 12, 3, 17, 16, tzinfo=UTC)

    with closing(sqlite3.connect(db_path)) as conn:
        _insert_run(
            conn,
            run_key="r-anomaly",
            collected_at=now - timedelta(hours=4),
            status="warning",
            source_stats=[{"source": "linkedin", "raw_jobs": 2, "errors": []}],
            alerts=[{"rule": "sharp_drop", "severity": "high", "source": "linkedin"}],
        )
        conn.commit()

    plan = plan_linkedin_collection(db_path, now=now)
    assert plan.window_seconds == WINDOW_24H_SECONDS
    assert plan.reason == "recuperacao_pos_falha"


def test_cli_state_db_configura_linkedin_incremental(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute(
            "INSERT INTO vagas (source, external_id, title, area, enrich_encerrada) VALUES (?, ?, ?, ?, 0)",
            ("linkedin", "55555", "Dev Jr", "Backend"),
        )
        _insert_run(
            conn,
            run_key="r1",
            collected_at=datetime.now(UTC) - timedelta(hours=3),
            source_stats=[{"source": "linkedin", "raw_jobs": 50, "errors": []}],
        )
        conn.commit()

    args = main.build_parser().parse_args(["--sources", "linkedin", "--state-db", str(db_path)])
    settings = main._settings_from_args(args, {})

    assert settings.linkedin_window_seconds == WINDOW_8H_SECONDS
    assert settings.linkedin_known_ids == frozenset({"55555"})

    # Quando linkedin nao esta nas fontes, --state-db nao altera os defaults.
    args_gupy = main.build_parser().parse_args(["--sources", "gupy", "--state-db", str(db_path)])
    settings_gupy = main._settings_from_args(args_gupy, {})
    assert settings_gupy.linkedin_window_seconds == WINDOW_24H_SECONDS
    assert settings_gupy.linkedin_known_ids == frozenset()


def test_planejamento_linkedin_amplia_para_48h_e_72h_apos_multiplas_falhas(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    now = datetime(2026, 12, 5, 12, 16, tzinfo=UTC)

    # Ultima rodada saudavel ha 38h (ex.: todas as 3 rodadas do dia seguinte falharam com 429).
    with closing(sqlite3.connect(db_path)) as conn:
        _insert_run(
            conn,
            run_key="r-ok-anterior",
            collected_at=now - timedelta(hours=38),
            source_stats=[{"source": "linkedin", "raw_jobs": 210, "errors": []}],
        )
        for idx, hours_ago in enumerate((24, 19, 14), start=1):
            _insert_run(
                conn,
                run_key=f"r-fail-{idx}",
                collected_at=now - timedelta(hours=hours_ago),
                status="warning",
                source_stats=[{
                    "source": "linkedin",
                    "raw_jobs": 0,
                    "errors": ["linkedin: coleta interrompida por bloqueio HTTP 429."],
                    "unfetched_terms": ["python junior", "dados junior"],
                }],
            )
        conn.commit()

    plan_48h = plan_linkedin_collection(db_path, now=now)
    assert plan_48h.window_seconds == WINDOW_48H_SECONDS
    assert plan_48h.collection_profile == "last-48h-v5"
    assert plan_48h.priority_terms == ("python junior", "dados junior")
    assert plan_48h.reason.startswith("recuperacao_48h")

    # Se passar de 46h (ex.: 2+ dias sem coleta saudavel), sobe ate o teto de 72h.
    plan_72h = plan_linkedin_collection(db_path, now=now + timedelta(hours=20))
    assert plan_72h.window_seconds == WINDOW_72H_SECONDS
    assert plan_72h.collection_profile == "last-72h-v5"
    assert plan_72h.priority_terms == ("python junior", "dados junior")
    assert plan_72h.reason.startswith("recuperacao_72h")

    # Mesmo muito tempo depois (ex.: 1 semana), respeita o teto de 72h.
    plan_cap = plan_linkedin_collection(db_path, now=now + timedelta(days=7))
    assert plan_cap.window_seconds == WINDOW_72H_SECONDS
    assert plan_cap.collection_profile == "last-72h-v5"


def test_planejamento_linkedin_amplia_apos_pausa_sem_execucoes(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    now = datetime(2026, 12, 5, 12, 16, tzinfo=UTC)

    with closing(sqlite3.connect(db_path)) as conn:
        _insert_run(
            conn,
            run_key="r-ok",
            collected_at=now - timedelta(hours=30),
            source_stats=[{"source": "linkedin", "raw_jobs": 150, "errors": []}],
        )
        conn.commit()

    plan_48h = plan_linkedin_collection(db_path, now=now)
    assert plan_48h.window_seconds == WINDOW_48H_SECONDS
    assert plan_48h.priority_terms == ()

    plan_72h = plan_linkedin_collection(db_path, now=now + timedelta(hours=24))
    assert plan_72h.window_seconds == WINDOW_72H_SECONDS


def test_linkedin_429_pontual_na_primeira_pagina_registra_termo_e_segue_coletando():
    with PoliteSession(
        user_agent="t",
        delay_seconds=0,
        backoff_factor=0,
        max_retries=0,
        consecutive_rate_limit_failures_to_abort=5,
    ) as session:
        session.session.get = MagicMock(side_effect=[
            MagicMock(status_code=429, text="limite", headers={}),
            MagicMock(status_code=200, text=_card_html("1")),
            MagicMock(status_code=200, text=""),
            MagicMock(status_code=200, text=_card_html("2")),
            MagicMock(status_code=200, text=""),
        ])
        source = LinkedInSource(session=session, settings=Settings(max_pages_per_term=5))

        jobs = source.fetch(["primeiro", "segundo", "terceiro"])

    assert [job.external_id for job in jobs] == ["1", "2"]
    assert not session.rate_limited
    assert source.stats.unfetched_terms == ["primeiro"]
    assert source.stats.errors == []


def test_linkedin_registra_erro_quando_maioria_dos_termos_falha_com_429():
    with PoliteSession(
        user_agent="t",
        delay_seconds=0,
        backoff_factor=0,
        max_retries=0,
        consecutive_rate_limit_failures_to_abort=5,
    ) as session:
        session.session.get = MagicMock(side_effect=[
            MagicMock(status_code=429, text="limite", headers={}),
            MagicMock(status_code=200, text=_card_html("1")),
            MagicMock(status_code=200, text=""),
            MagicMock(status_code=429, text="limite", headers={}),
        ])
        source = LinkedInSource(session=session, settings=Settings(max_pages_per_term=5))

        jobs = source.fetch(["primeiro", "segundo", "terceiro"])

    assert [job.external_id for job in jobs] == ["1"]
    assert source.stats.unfetched_terms == ["primeiro", "terceiro"]
    assert any("2/3" in erro for erro in source.stats.errors)


def test_planejamento_linkedin_com_poucos_termos_pendentes_mantem_24h_sem_escalar_para_48h(tmp_path):
    db_path = tmp_path / "vagas.db"
    init_db(db_path=db_path)
    now = datetime(2026, 12, 5, 17, 16, tzinfo=UTC)

    with closing(sqlite3.connect(db_path)) as conn:
        _insert_run(
            conn,
            run_key="r-parcial-saudavel",
            collected_at=now - timedelta(hours=5),
            status="ok",
            source_stats=[{
                "source": "linkedin",
                "raw_jobs": 600,
                "errors": [],
                "unfetched_terms": ["estagio ti"],
            }],
        )
        conn.commit()

    plan = plan_linkedin_collection(db_path, now=now)
    assert plan.window_seconds == WINDOW_24H_SECONDS
    assert plan.priority_terms == ("estagio ti",)
