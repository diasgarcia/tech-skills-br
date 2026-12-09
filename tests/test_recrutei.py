"""Testes do coletor do Recrutei, com fixtures capturadas do portal (offline)."""

import csv
from datetime import datetime, timedelta, UTC

import pytest

from scraper.config import Settings
from scraper.checkpoints import JobCheckpoint
from scraper.sources.recrutei import CHECKPOINT_NAME, RecruteiSource, _vid_da_url


def _lastmod(horas_atras: int) -> str:
    """Data de lastmod relativa a agora: fixtures de janela nao expiram."""
    return (datetime.now(UTC) - timedelta(hours=horas_atras)).strftime(
        "%Y-%m-%dT%H:%M:%S+00:00"
    )


SITEMAP_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://empregos.recrutei.com.br/vaga/alpha-estagio/153211-estagio-em-ti</loc>
    <lastmod>{_lastmod(1)}</lastmod>
  </url>
  <url>
    <loc>https://empregos.recrutei.com.br/vaga/outra/999999-antiga</loc>
    <lastmod>2026-08-01T10:00:00+00:00</lastmod>
  </url>
</urlset>
"""

LISTAGEM_HTML = """
<html><body>
<p>Exibindo Resultados 1 - 12 de um total de <strong>144</strong> vagas</p>
<script type="application/ld+json">
{"@type":"ItemList","itemListElement":[
 {"url":"https://empregos.recrutei.com.br/vaga/alpha-estagio/153211-estagio-em-ti","name":"Estagio em TI"},
 {"url":"https://empregos.recrutei.com.br/vaga/anonimo/7b2d9a38-9099-439b-873e-917a82d70feb","name":"Gerente"}
]}
</script>
<link rel="next" href="https://empregos.recrutei.com.br/vagas?page=2" />
</body></html>
"""

DETALHE_HTML = """
<html><head>
<script type="application/ld+json">
{
 "@context": "https://schema.org",
 "@type": "JobPosting",
 "title": "EST\\u00c1GIO EM TECNOLOGIA DA INFORMA\\u00c7\\u00c3O - HOME OFFICE",
 "description": "Nosso cliente busca estagiario para atuar na implantacao de solucoes.\\nRequisitos: Logica de programacao.\\nAtividades: Mapeamento de processos.",
 "datePosted": "2026-08-06T12:58:17.000000Z",
 "employmentType": ["INTERN"],
 "hiringOrganization": {"@type": "Organization", "name": "Alpha Estagio"},
 "jobLocation": {"@type": "Place", "address": {
   "@type": "PostalAddress", "addressLocality": "Belo Horizonte",
   "addressRegion": "MG", "addressCountry": "Brasil"}}
}
</script>
</head><body></body></html>
"""

VAGA_URL = "https://empregos.recrutei.com.br/vaga/alpha-estagio/153211-estagio-em-ti"

DETALHE_REMOTO_HTML = """
<html><head>
<script type="application/ld+json">
{
 "@context": "https://schema.org",
 "@type": "JobPosting",
 "title": "Desenvolvimento Analytics Junior",
 "description": "desc",
 "datePosted": "2026-08-31T12:00:00.000000Z",
 "hiringOrganization": {"@type": "Organization", "name": "Digisystem"}
}
</script>
</head><body>
<h6 class="text-muted text-center pb-2"><i class="mdi mdi-map-marker mr-2"></i> Remoto </h6>
</body></html>
"""

DETALHE_CIDADE_HTML = """
<html><head>
<script type="application/ld+json">
{
 "@context": "https://schema.org",
 "@type": "JobPosting",
 "title": "Analista de Suporte Junior",
 "description": "desc",
 "datePosted": "2026-08-31T12:00:00.000000Z",
 "hiringOrganization": {"@type": "Organization", "name": "Acme"}
}
</script>
</head><body>
<h6 class="text-muted text-center pb-2"><i class="mdi mdi-map-marker mr-2"></i> Brasília, DF, Brasil </h6>
</body></html>
"""


def _source(**kw):
    base = dict(output_dir=kw.pop("output_dir", None) or "output", recrutei_days_back=1)
    base.update(kw)
    return RecruteiSource(session=None, settings=Settings(**base))


def test_parse_page_mapeia_campos():
    src = _source()

    job = src._parse_page(DETALHE_HTML, VAGA_URL)

    assert job is not None
    assert job.source == "recrutei"
    assert job.external_id == "153211"
    assert "TECNOLOGIA DA INFORMA" in job.title
    assert job.company == "Alpha Estagio"
    assert job.location == "Belo Horizonte, MG"
    assert job.published_date == "2026-08-06"
    assert "Logica de programacao" in job.description
    assert job.url == VAGA_URL


def test_parse_page_ignora_vaga_anterior_a_2026():
    antiga = DETALHE_HTML.replace("2026-08-06", "2025-12-01")
    src = _source()

    job = src._parse_page(antiga, VAGA_URL)

    assert job is None


def test_parse_page_ignora_html_sem_jobposting():
    src = _source()

    job = src._parse_page("<html>sem json-ld</html>", VAGA_URL)

    assert job is None


def test_parse_page_le_modalidade_remota_do_header():
    src = _source()

    job = src._parse_page(DETALHE_REMOTO_HTML, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Remoto"
    assert job.location == ""


def test_parse_page_le_cidade_do_header():
    src = _source()

    job = src._parse_page(DETALHE_CIDADE_HTML, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Presencial"
    assert job.location == "Brasília, DF"


def test_parse_page_modalidade_do_header_prevalece_sobre_cidade_do_jsonld():
    html = DETALHE_REMOTO_HTML.replace(
        '"hiringOrganization": {"@type": "Organization", "name": "Digisystem"}',
        '"hiringOrganization": {"@type": "Organization", "name": "Digisystem"},'
        ' "jobLocation": {"@type": "Place", "address": {'
        '"@type": "PostalAddress", "addressLocality": "Belo Horizonte",'
        ' "addressRegion": "MG", "addressCountry": "Brasil"}}',
    )
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Remoto"
    assert job.location == "Belo Horizonte, MG"


def test_parse_page_cidade_no_header_com_hibrido_no_titulo():
    html = DETALHE_CIDADE_HTML.replace(
        '"title": "Analista de Suporte Junior"',
        '"title": "Analista de Suporte de Sistemas Junior | Hibrido"',
    )
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Híbrido"
    assert job.location == "Brasília, DF"


def test_parse_page_modalidade_explicita_na_descricao():
    html = DETALHE_CIDADE_HTML.replace(
        '"description": "desc"',
        '"description": "Atividades de suporte. Forma de trabalho: Hibrido. Requisitos."',
    )
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Híbrido"
    assert job.location == "Brasília, DF"


def test_parse_page_modalidade_em_modelo_de_trabalho():
    html = DETALHE_CIDADE_HTML.replace(
        '"description": "desc"',
        '"description": "Estamos trabalhando em modelo hibrido, com escritorio em Sao Paulo."',
    )
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Híbrido"


def test_parse_page_modalidade_colada_ao_titulo():
    html = DETALHE_CIDADE_HTML.replace(
        '"description": "desc"',
        '"description": "JuniorAtua\\u00e7\\u00e3o Hibrida/remota; - Faria Lima; Inicio Imediato."',
    )
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Híbrido"


def test_parse_page_ignora_mencoes_soltas_de_home_office_na_descricao():
    html = DETALHE_CIDADE_HTML.replace(
        '"description": "desc"',
        '"description": "Suporte remoto a clientes. Beneficios: Auxilio Home Office."',
    )
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == "Presencial"
    assert job.location == "Brasília, DF"


@pytest.mark.parametrize(
    ("modelo_html", "local_html", "expected_workplace", "expected_declared", "expected_location"),
    [
        ("Remoto", "Remoto", "Remoto", True, ""),
        ("Híbrido", "São Paulo, SP", "Híbrido", True, "São Paulo, SP"),
        ("Presencial", "São José dos Pinhais, PR", "Presencial", True, "São José dos Pinhais, PR"),
        ("Não informado", "Curitiba, PR", "Não informado", False, "Curitiba, PR"),
    ],
)
def test_parse_page_le_datablock_novo_modelo_e_local(
    modelo_html, local_html, expected_workplace, expected_declared, expected_location
):
    html = f"""
    <html><head>
    <script type="application/ld+json">
    {{
     "@context": "https://schema.org",
     "@type": "JobPosting",
     "title": "Desenvolvedor Backend Junior",
     "description": "Desenvolvedor Perfil Jr .NET",
     "datePosted": "2026-12-08T16:10:44.000000Z",
     "hiringOrganization": {{"@type": "Organization", "name": "Digisystem"}},
     "jobLocation": {{"@type": "Place", "address": {{
       "@type": "PostalAddress", "addressLocality": "",
       "addressRegion": "", "addressCountry": "Brasil"}}}}
    }}
    </script>
    </head><body>
    <div class="d2-datablock__cell">
      <span class="d2-datablock__label">Regime</span>
      <span class="d2-datablock__value">CLT</span>
    </div>
    <div class="d2-datablock__cell">
      <span class="d2-datablock__label">Modelo</span>
      <span class="d2-datablock__value">{modelo_html}</span>
    </div>
    <div class="d2-datablock__cell">
      <span class="d2-datablock__label">Local</span>
      <span class="d2-datablock__value">{local_html}</span>
    </div>
    </body></html>
    """
    src = _source()

    job = src._parse_page(html, VAGA_URL)

    assert job is not None
    assert job.workplace_type == expected_workplace
    assert job.workplace_declared is expected_declared
    assert job.location == expected_location


def test_vid_da_url_aceita_numerico_e_uuid():
    uuid_url = (
        "https://empregos.recrutei.com.br/vaga/anonimo/7b2d9a38-9099-439b-873e-917a82d70feb"
    )

    numeric_id = _vid_da_url(VAGA_URL)
    uuid_id = _vid_da_url(uuid_url)

    assert numeric_id == "153211"
    assert uuid_id == "7b2d9a38-9099-439b-873e-917a82d70feb"


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeSession:
    def __init__(self, responses):
        self._responses = list(responses)
        self.request_count = 0

    def get(self, url, params=None):
        self.request_count += 1
        if not self._responses:
            return None
        response = self._responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


def _source_com_sessao(tmp_path, responses, **kw):
    base = dict(output_dir=tmp_path, recrutei_days_back=1)
    base.update(kw)
    return RecruteiSource(session=FakeSession(responses), settings=Settings(**base))


def test_coleta_completa_percorre_a_listagem_e_para_no_fim(tmp_path):
    src = _source_com_sessao(
        tmp_path,
        [
            FakeResponse(LISTAGEM_HTML),          # page 1
            FakeResponse("<html>sem vagas</html>"),  # page 2 (fim)
            FakeResponse(DETALHE_HTML),           # detalhe 1 (153211)
            FakeResponse("<html>sem jobposting</html>"),  # detalhe 2 (uuid)
        ],
        recrutei_full=True,
    )

    jobs = src.fetch([])

    assert [j.external_id for j in jobs] == ["153211"]


def test_coleta_sitemap_usa_a_janela_de_dias(tmp_path):
    src = _source_com_sessao(
        tmp_path,
        [
            FakeResponse(SITEMAP_XML),
            FakeResponse(DETALHE_HTML),
        ],
    )

    jobs = src.fetch([])

    # so a vaga de 04/09 esta dentro das ultimas 24h
    assert [j.external_id for j in jobs] == ["153211"]


def test_checkpoint_grava_e_retoma(tmp_path):
    sitemap2 = SITEMAP_XML.replace(
        '999999-antiga</loc>',
        '999999-fresca</loc>'
    ).replace('2026-08-01T10:00:00+00:00', _lastmod(2))
    src = _source_com_sessao(
        tmp_path,
        [
            FakeResponse(sitemap2),
            FakeResponse(DETALHE_HTML),
            FakeResponse(""),  # body vazio: para e mantem o checkpoint
        ],
    )

    jobs = src.fetch([])
    checkpoint = tmp_path / CHECKPOINT_NAME
    with open(checkpoint, encoding="utf-8-sig", newline="") as fh:
        linhas = list(csv.DictReader(fh))

    assert len(jobs) == 1
    assert checkpoint.is_file()
    assert [linha["external_id"] for linha in linhas] == ["153211"]


def test_coleta_completa_preserva_checkpoint_ate_exportacao(tmp_path):
    src = _source_com_sessao(
        tmp_path,
        [
            FakeResponse(LISTAGEM_HTML),
            FakeResponse("<html>sem vagas</html>"),
            FakeResponse(DETALHE_HTML),
            FakeResponse("<html>sem jobposting</html>"),
        ],
        recrutei_full=True,
    )

    src.fetch([])

    checkpoint_exists = (tmp_path / CHECKPOINT_NAME).exists()

    assert checkpoint_exists


def test_retomada_devolve_salvas_e_novas_sem_refazer_get(tmp_path):
    recovered = _source()._parse_page(DETALHE_HTML, VAGA_URL)
    JobCheckpoint(tmp_path / CHECKPOINT_NAME, "recrutei").save([recovered])
    new_url = "https://empregos.recrutei.com.br/vaga/acme/999999-analista"
    src = _source_com_sessao(tmp_path, [FakeResponse(DETALHE_CIDADE_HTML)])

    jobs = src._coletar_detalhes([VAGA_URL, new_url, new_url])

    assert [job.external_id for job in jobs] == ["153211", "999999"]
    assert jobs[0] == recovered
    assert src.session.request_count == 1


def test_sitemap_indisponivel_nao_esconde_checkpoint(tmp_path):
    recovered = _source()._parse_page(DETALHE_HTML, VAGA_URL)
    JobCheckpoint(tmp_path / CHECKPOINT_NAME, "recrutei").save([recovered])
    src = _source_com_sessao(tmp_path, [None])

    jobs = src.fetch([])

    assert jobs == [recovered]
    assert src.stats.raw_jobs == 1


def test_interrupcao_e_retomada_equivalem_a_coleta_completa(tmp_path):
    targets = [VAGA_URL, "https://empregos.recrutei.com.br/vaga/acme/999999-analista"]
    interrupted = _source_com_sessao(tmp_path, [FakeResponse(DETALHE_HTML), KeyboardInterrupt()])
    resumed = _source_com_sessao(tmp_path, [FakeResponse(DETALHE_CIDADE_HTML)])
    uninterrupted = _source_com_sessao(
        tmp_path / "completa", [FakeResponse(DETALHE_HTML), FakeResponse(DETALHE_CIDADE_HTML)],
    )

    with pytest.raises(KeyboardInterrupt):
        interrupted._coletar_detalhes(targets)
    restored_jobs = resumed._coletar_detalhes(targets)
    complete_jobs = uninterrupted._coletar_detalhes(targets)

    assert restored_jobs == complete_jobs
    assert resumed.session.request_count == 1
