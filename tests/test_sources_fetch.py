"""Testes das funcoes de paginacao/coleta das fontes, com sessao falsa (offline)."""

import pytest
from unittest.mock import MagicMock

from scraper.config import Settings, load_gupy_queries, load_search_terms
from scraper.models import Job
from scraper.http_client import PoliteSession
from scraper.sources.base import JobSource
from scraper.sources.gupy import API_URL, MAX_OFFSET, GupySource
from scraper.sources.infojobs import InfoJobsSource
from scraper.sources.linkedin import LinkedInSource
from scraper.sources.trampos import TramposSource
from scraper.sources.vagas_com import VagasComSource

from test_sources import GUPY_JOB, INFOJOBS_HTML, LINKEDIN_HTML


class FakeSession:
    """Devolve as respostas enfileiradas, registrando cada chamada."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.request_count = 0
        self.chamadas = []

    def _proximo(self, params):
        self.chamadas.append(params)
        self.request_count += 1
        if not self._responses:
            return None
        return self._responses.pop(0)

    def get(self, url, params=None):
        return self._proximo(params)

    def get_json(self, url, params=None):
        return self._proximo(params)


class FakeHtmlResponse:
    def __init__(self, text):
        self.text = text


def _settings(**kw):
    base = dict(start_page=1, max_pages_per_term=10)
    base.update(kw)
    return Settings(**base)


def test_gupy_pagina_deduplica_e_para_em_repeticao():
    outro = dict(GUPY_JOB, id=999, name="Analista de Suporte Junior")
    session = FakeSession(
        [
            {"data": [GUPY_JOB, GUPY_JOB, outro]},
            {"data": [outro]},
            {"data": [dict(GUPY_JOB, id=777)]},  # nunca deve ser buscada
        ]
    )
    source = GupySource(session=session, settings=_settings(page_size=1))

    jobs = source.fetch_term("desenvolvedor junior")
    offsets = [p["offset"] for p in session.chamadas]

    assert {j.external_id for j in jobs} == {"11617525", "999"}
    assert session.request_count == 2
    assert offsets == [0, 1]


def test_gupy_para_quando_api_falha():
    session = FakeSession([None, {"data": [GUPY_JOB]}])
    source = GupySource(session=session, settings=_settings())

    jobs = source.fetch_term("x")

    assert jobs == []
    assert session.request_count == 1
    assert len(source.stats.errors) == 1


def test_gupy_usa_rota_publica_do_portal():
    assert API_URL == "https://portal.gupy.io/api/job-search/jobs"


def test_gupy_registra_http_404_sem_confundir_com_pagina_vazia():
    session = FakeSession([None])
    session.last_status_code = 404
    source = GupySource(session=session, settings=_settings())

    jobs = source.fetch(["desenvolvedor junior"])

    assert jobs == []
    assert source.stats.raw_jobs == 0
    assert source.stats.requests_made == 1
    assert "HTTP 404" in source.stats.errors[0]


def test_gupy_pagina_vazia_valida_nao_e_falha():
    source = GupySource(session=FakeSession([{"data": []}]), settings=_settings())

    jobs = source.fetch_term("x")

    assert jobs == []
    assert source.stats.errors == []


@pytest.mark.parametrize("payload", [{}, [], {"data": None}, {"data": {"id": 1}}])
def test_gupy_registra_resposta_fora_do_contrato(payload):
    source = GupySource(session=FakeSession([payload]), settings=_settings())

    jobs = source.fetch_term("x")

    assert jobs == []
    assert "formato esperado" in source.stats.errors[0]


def test_gupy_preserva_paginas_validas_antes_da_falha():
    session = FakeSession([{"data": [GUPY_JOB]}, None])
    source = GupySource(session=session, settings=_settings(page_size=1))

    jobs = source.fetch(["x"])

    assert [job.external_id for job in jobs] == ["11617525"]
    assert source.stats.raw_jobs == 1
    assert source.stats.errors


def test_gupy_usa_consultas_amplas_na_rodada_padrao(monkeypatch):
    source = GupySource(session=FakeSession([]), settings=_settings())
    fetched = []

    def fake_fetch_term(term):
        fetched.append(term)
        return []

    monkeypatch.setattr(source, "fetch_term", fake_fetch_term)

    source.fetch(load_search_terms())

    assert fetched == load_gupy_queries()
    assert source.stats.collection_profile == "tech-broad-v1"


def test_gupy_respeita_termos_customizados(monkeypatch):
    source = GupySource(session=FakeSession([]), settings=_settings())
    fetched = []

    def fake_fetch_term(term):
        fetched.append(term)
        return []

    monkeypatch.setattr(source, "fetch_term", fake_fetch_term)

    source.fetch(["desenvolvedor junior", "qa junior"])

    assert fetched == ["desenvolvedor junior", "qa junior"]


def test_gupy_para_antes_do_limite_de_offset():
    session = FakeSession([{"data": [GUPY_JOB]}])
    settings = _settings(page_size=100, start_page=(MAX_OFFSET // 100) + 1, max_pages_per_term=200)
    source = GupySource(session=session, settings=settings)

    jobs = source.fetch_term("ti")

    assert jobs == []
    assert session.request_count == 0
    assert source.stats.errors == []


def test_gupy_para_quando_pagina_inteira_e_anterior_ao_corte():
    antiga = dict(GUPY_JOB, id=200, publishedDate="2025-12-31T10:00:00.000Z")
    session = FakeSession(
        [
            {"data": [antiga]},
            {"data": [GUPY_JOB]},
        ]
    )
    source = GupySource(session=session, settings=_settings(page_size=1))

    jobs = source.fetch_term("ti")

    assert jobs == []
    assert session.request_count == 1


def test_gupy_continua_paginando_apos_pagina_so_com_vagas_estrangeiras():
    latam = dict(GUPY_JOB, id=300, city="Bogotá", state="", country="")
    brasil = dict(GUPY_JOB, id=301, city="São Paulo", state="São Paulo", country="")
    session = FakeSession(
        [
            {"data": [latam]},
            {"data": [brasil]},
            {"data": []},
        ]
    )
    source = GupySource(session=session, settings=_settings(page_size=1))

    jobs = source.fetch_term("help desk")

    assert [job.external_id for job in jobs] == ["301"]
    assert session.request_count == 3


def test_linkedin_pagina_deduplica_e_para_em_repeticao():
    session = FakeSession(
        [
            FakeHtmlResponse(LINKEDIN_HTML),
            FakeHtmlResponse(LINKEDIN_HTML),
            FakeHtmlResponse(LINKEDIN_HTML),  # nunca deve ser buscada
        ]
    )
    source = LinkedInSource(session=session, settings=_settings(max_pages_per_term=4))

    jobs = source.fetch_term("desenvolvedor junior")
    starts = [p["start"] for p in session.chamadas]

    assert [j.external_id for j in jobs] == ["4422123289"]
    assert session.request_count == 2
    assert starts == [0, 10]
    assert all(p["f_TPR"] == "r86400" for p in session.chamadas)
    assert all(p["sortBy"] == "DD" for p in session.chamadas)
    assert source.stats.collection_profile == "last-24h-v5"


def test_linkedin_exclui_plural_e_preserva_singular_sem_mudar_lista_global(monkeypatch):
    terms = ["analista de integracoes junior", "analista de integracao junior", "desenvolvedor junior"]
    source = LinkedInSource(session=FakeSession([]), settings=_settings())
    fetched = []
    progress = []

    def fetch_term(term):
        fetched.append(term)
        return [Job(source="linkedin", external_id=term, title="Analista de Integração Júnior")]

    monkeypatch.setattr(source, "fetch_term", fetch_term)
    source.progress_callback = lambda *args: progress.append(args)

    jobs = source.fetch(terms)

    assert fetched == ["analista de integracao junior", "desenvolvedor junior"]
    assert len(jobs) == 2
    assert source.stats.raw_jobs == 2
    assert terms == ["analista de integracoes junior", "analista de integracao junior", "desenvolvedor junior"]
    assert progress[-1][1] == "[2/2] desenvolvedor junior"
    assert progress[-1][-1] == 1


def test_linkedin_nao_faz_chamadas_para_termo_excluido():
    session = FakeSession([FakeHtmlResponse(LINKEDIN_HTML)])
    source = LinkedInSource(session=session, settings=_settings())

    jobs = source.fetch(["analista de integracoes junior"])

    assert jobs == []
    assert session.request_count == 0
    assert source.stats.errors == []


def test_exclusao_linkedin_nao_remove_busca_da_gupy(monkeypatch):
    source = GupySource(session=FakeSession([]), settings=_settings())
    fetched = []

    def fetch_term(term):
        fetched.append(term)
        return []

    monkeypatch.setattr(source, "fetch_term", fetch_term)

    source.fetch(["analista de integracoes junior"])

    assert fetched == ["analista de integracoes junior"]


def test_linkedin_anunciantes_intermediarios_nao_encerram_paginacao():
    blocked = LINKEDIN_HTML.replace("ACME Tecnologia", "Jobbol")
    allowed = LINKEDIN_HTML.replace("4422123289", "9999999")
    session = FakeSession([FakeHtmlResponse(blocked), FakeHtmlResponse(allowed), FakeHtmlResponse("")])
    source = LinkedInSource(session=session, settings=_settings())

    jobs = source.fetch_term("desenvolvedor junior")

    assert [job.external_id for job in jobs] == ["4422123289", "9999999"]
    assert session.request_count == 3


def test_linkedin_para_em_pagina_vazia():
    segunda_vaga = LINKEDIN_HTML.replace("4422123289", "9999999")
    session = FakeSession(
        [
            FakeHtmlResponse(LINKEDIN_HTML),
            FakeHtmlResponse(segunda_vaga),
            FakeHtmlResponse("<html></html>"),
            FakeHtmlResponse(LINKEDIN_HTML),  # nunca deve ser buscada
        ]
    )
    source = LinkedInSource(session=session, settings=_settings(max_pages_per_term=4))

    jobs = source.fetch_term("desenvolvedor junior")

    assert {j.external_id for j in jobs} == {"4422123289", "9999999"}
    assert session.request_count == 3


def test_linkedin_para_quando_api_falha():
    session = FakeSession([None])
    source = LinkedInSource(session=session, settings=_settings())

    jobs = source.fetch_term("x")

    assert jobs == []


def test_fetch_registra_falha_http_sem_excecao():
    session = FakeSession([None])
    session.last_status_code = 403
    source = LinkedInSource(session=session, settings=_settings())

    jobs = source.fetch(["x"])

    assert jobs == []
    assert source.stats.errors == ["linkedin/x: HTTP 403 durante a coleta."]


def test_fetch_preserva_resultados_antes_de_falha_http():
    session = FakeSession([FakeHtmlResponse(LINKEDIN_HTML), None])
    session.last_status_code = 503
    source = LinkedInSource(session=session, settings=_settings())

    jobs = source.fetch(["x"])

    assert [job.external_id for job in jobs] == ["4422123289"]
    assert "HTTP 503" in source.stats.errors[0]


def test_linkedin_tolera_429_intermitente_e_continua_nos_demais_termos():
    with PoliteSession(
        user_agent="t",
        delay_seconds=0,
        backoff_factor=0,
        max_retries=1,
        consecutive_rate_limit_failures_to_abort=3,
    ) as session:
        card2 = LINKEDIN_HTML.replace("4422123289", "4422123290")
        session.session.get = MagicMock(side_effect=[
            MagicMock(status_code=200, text=LINKEDIN_HTML),
            MagicMock(status_code=429, text="limite", headers={}),
            MagicMock(status_code=429, text="limite", headers={}),
            MagicMock(status_code=200, text=card2),
            MagicMock(status_code=200, text=""),
        ])
        source = LinkedInSource(session=session, settings=_settings())

        jobs = source.fetch(["primeiro", "segundo"])

        assert [job.external_id for job in jobs] == ["4422123289", "4422123290"]
        assert not session.rate_limited
        assert source.stats.errors == []
        assert source.stats.unfetched_terms == []


def test_linkedin_preserva_vagas_e_para_os_demais_termos_apos_bloqueio(caplog):
    with PoliteSession(user_agent="t", delay_seconds=0, backoff_factor=0, max_retries=3) as session:
        session.session.get = MagicMock(side_effect=[
            MagicMock(status_code=200, text=LINKEDIN_HTML),
            MagicMock(status_code=429, text="limite", headers={}),
            MagicMock(status_code=429, text="limite", headers={}),
        ])
        source = LinkedInSource(session=session, settings=_settings())

        jobs = source.fetch(["primeiro", "segundo", "terceiro"])

        assert [job.external_id for job in jobs] == ["4422123289"]
        assert session.session.get.call_count == 3
        assert session.rate_limited
        assert "HTTP 429" in source.stats.errors[0]
        assert "2 termos nao tentados" in caplog.text


def test_fetch_nao_duplica_erro_ja_registrado_pela_fonte():
    session = FakeSession([None])
    session.last_status_code = 404
    source = GupySource(session=session, settings=_settings())

    source.fetch(["x"])

    assert len(source.stats.errors) == 1


def test_vagas_com_pagina_e_deduplica():
    session = FakeSession(
        [
            FakeHtmlResponse(
                '<ul><li class="vaga"><a class="link-detalhes-vaga" data-id-vaga="1" '
                'title="Dev Jr" href="/vagas/v1/dev"><h2 class="cargo">Dev Jr</h2></a></li></ul>'
            ),
            FakeHtmlResponse("<html></html>"),
        ]
    )
    source = VagasComSource(session=session, settings=_settings(max_pages_per_term=3))

    jobs = source.fetch_term("desenvolvedor junior")
    paginas = [p["pagina"] for p in session.chamadas]

    assert [j.external_id for j in jobs] == ["1"]
    assert session.request_count == 2
    assert paginas == [1, 2]


def test_vagas_com_para_em_repeticao():
    html = (
        '<ul><li class="vaga"><a class="link-detalhes-vaga" data-id-vaga="1" '
        'title="Dev Jr" href="/vagas/v1/dev"><h2 class="cargo">Dev Jr</h2></a></li></ul>'
    )
    session = FakeSession([FakeHtmlResponse(html), FakeHtmlResponse(html)])
    source = VagasComSource(session=session, settings=_settings(max_pages_per_term=3))

    jobs = source.fetch_term("x")

    assert len(jobs) == 1
    assert session.request_count == 2


def test_trampos_para_no_total_pages():
    payload = {"opportunities": [{"id": 1, "name": "Dev .Net C#"}],
               "pagination": {"total_pages": 2}}
    session = FakeSession([payload, dict(payload), dict(payload)])
    source = TramposSource(session=session, settings=_settings(max_pages_per_term=10))

    jobs = source.fetch_term("desenvolvedor")

    assert [j.external_id for j in jobs] == ["1"]
    assert session.request_count == 2


def test_trampos_para_quando_api_falha():
    session = FakeSession([None])
    source = TramposSource(session=session, settings=_settings())

    jobs = source.fetch_term("x")

    assert jobs == []


class _FonteDeTeste(JobSource):
    name = "teste"

    def fetch_term(self, term: str) -> list[Job]:
        if term == "explode":
            raise RuntimeError("portal caiu")
        return [Job(source=self.name, external_id=f"{term}-1", title=term)]


def test_fetch_isola_falha_de_um_termo():
    source = _FonteDeTeste(session=FakeSession([]), settings=_settings())

    jobs = source.fetch(["ok1", "explode", "ok2"])

    assert [j.title for j in jobs] == ["ok1", "ok2"]
    assert source.stats.raw_jobs == 2
    assert any("explode" in e for e in source.stats.errors)


class _FonteComBuscaImprecisa(JobSource):
    name = "imprecisa"

    def fetch_term(self, term: str) -> list[Job]:
        return [
            Job(source=self.name, external_id="1", title="Mainframe Tester Júnior"),
            Job(source=self.name, external_id="2", title="Operador Técnico N1 Júnior"),
            Job(
                source=self.name,
                external_id="3",
                title="Analista de TI Júnior",
                description="Manutenção de sistemas legados em COBOL.",
            ),
        ]


def test_fetch_exige_sinal_de_busca_especifica():
    settings = _settings(
        term_match_rules={"mainframe junior": ["mainframe", "cobol"]}
    )
    source = _FonteComBuscaImprecisa(session=FakeSession([]), settings=settings)

    jobs = source.fetch(["mainframe junior"])

    assert [job.external_id for job in jobs] == ["1", "3"]
    assert source.stats.raw_jobs == 2


def test_fetch_mantem_flexiveis_os_termos_sem_validacao():
    source = _FonteComBuscaImprecisa(
        session=FakeSession([]), settings=_settings(term_match_rules={})
    )

    jobs = source.fetch(["desenvolvedor junior"])

    assert [job.external_id for job in jobs] == ["1", "2", "3"]


@pytest.mark.parametrize(
    "term,title,description",
    [
        ("dba junior", "Database Administrator Junior", ""),
        ("analista de rpa junior", "UiPath Developer Junior", ""),
        ("analista de telecom junior", "Analista de Telecom Júnior", ""),
        ("mainframe junior", "Mainframe Tester Júnior", ""),
        ("embarcados junior", "Analista Júnior", "Desenvolvimento de firmware."),
        ("desenvolvedor de jogos junior", "Unity Developer Junior", ""),
        ("suporte aplicacoes junior", "Suporte a Sistemas Júnior", ""),
        ("analista de integracao junior", "Analista de Integração Júnior", ""),
        ("analista de integracoes junior", "Integration Analyst Junior", ""),
    ],
)
def test_fetch_aceita_sinais_das_funcoes_auditadas(term, title, description):
    class Fonte(JobSource):
        name = "auditada"

        def fetch_term(self, current_term: str) -> list[Job]:
            return [
                Job(
                    source=self.name,
                    external_id="1",
                    title=title,
                    description=description,
                )
            ]

    source = Fonte(session=FakeSession([]), settings=_settings())

    jobs = source.fetch([term])

    assert [job.external_id for job in jobs] == ["1"]


def test_infojobs_pagina_deduplica_e_para_em_repeticao():
    session = FakeSession(
        [
            FakeHtmlResponse(INFOJOBS_HTML),
            FakeHtmlResponse(INFOJOBS_HTML),
            FakeHtmlResponse(INFOJOBS_HTML),  # nunca deve ser buscada
        ]
    )
    source = InfoJobsSource(session=session, settings=_settings(max_pages_per_term=4))

    jobs = source.fetch_term("desenvolvedor")
    paginas = [p["Page"] for p in session.chamadas]

    assert {j.external_id for j in jobs} == {"11985552", "11983931"}
    assert session.request_count == 2
    assert paginas == [1, 2]
    assert all(p["Antiguedad"] == "2" for p in session.chamadas)
    assert source.stats.collection_profile == "last-3d-v1"


def test_infojobs_para_em_pagina_vazia():
    session = FakeSession(
        [
            FakeHtmlResponse(INFOJOBS_HTML),
            FakeHtmlResponse("<html></html>"),
        ]
    )
    source = InfoJobsSource(session=session, settings=_settings(max_pages_per_term=4))

    jobs = source.fetch_term("desenvolvedor")

    assert len(jobs) == 2
    assert session.request_count == 2


def test_infojobs_para_em_body_vazio():
    """200 com body vazio = bloqueio suave do portal: para o termo."""
    session = FakeSession(
        [
            FakeHtmlResponse(INFOJOBS_HTML),
            FakeHtmlResponse(""),
            FakeHtmlResponse(INFOJOBS_HTML),  # nunca deve ser buscada
        ]
    )
    source = InfoJobsSource(session=session, settings=_settings(max_pages_per_term=4))

    jobs = source.fetch_term("desenvolvedor")

    assert len(jobs) == 2
    assert session.request_count == 2


def test_infojobs_fetch_separa_termos_junior_dos_filtros_nativos():
    """Estagio/trainee/aprendiz vem dos filtros nativos; junior da busca textual."""
    session = FakeSession([])
    source = InfoJobsSource(session=session, settings=_settings(max_pages_per_term=4))

    source.fetch(["desenvolvedor junior", "estagio ti", "trainee tecnologia", "devops junior"])
    chaves = [sorted(p) for p in session.chamadas]

    # 4 filtros nativos + 2 termos junior; estagio/trainee nao repetem.
    assert session.request_count == 6
    assert chaves[0] == ["Antiguedad", "Page", "categoria", "tipocontrato"]  # Estágio
    assert chaves[1] == ["Antiguedad", "Page", "categoria", "im"]            # Estagiário
    assert chaves[4] == ["Antiguedad", "Page", "Palabra", "categoria"]       # termo junior
    assert all(p["Antiguedad"] == "2" for p in session.chamadas)
    assert session.chamadas[4]["Palabra"] == "desenvolvedor junior"
    assert session.chamadas[5]["Palabra"] == "devops junior"
