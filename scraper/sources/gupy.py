"""Coletor da Gupy.

Endpoint usado: o mesmo JSON que o front do Portal Gupy chama no browser.

    GET https://portal.gupy.io/api/job-search/jobs?jobName=<termo>&limit=<n>&offset=<n>

Descoberto inspecionando a aba Network de https://portal.gupy.io/job-search/term=...
Nao e a API oficial `api.gupy.io` (essa exige token de empresa); este endpoint e
publico e nao pede autenticacao.

Detalhes praticos descobertos testando o endpoint ao vivo:
  - `limit` maximo e 100; acima disso a API responde HTTP 400.
  - `offset` maximo e 9.900 (janela de 10.000 itens); `offset >= 10000`
    responde HTTP 400 (`Failed to fetch jobs`).
  - `pagination.total` NAO e confiavel com `limit=100`: vem limitado ao tamanho
    da pagina (`total=100`). Por isso paginamos ate receber pagina vazia,
    pagina incompleta, repeticao de IDs ou apenas datas anteriores ao corte.
  - Os resultados vem ordenados por `publishedDate` decrescente.
  - O portal nao tem filtro nativo de area de TI nem de pais; na rodada padrao
    o coletor usa as consultas amplas de TI em `coletores.yml` (`gupy.consultas`)
    e descarta vagas de fora do Brasil (ex.: Latam com `city` preenchida e
    `state` vazio ou `country` diferente de Brasil).
"""

from __future__ import annotations

import html as _html
import json
import logging
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..config import load_gupy_queries, load_search_terms
from ..enrichment import CHAVE_DETALHES, CHAVE_DIAGNOSTICO
from ..models import Job, normalize, normalize_workplace, strip_html
from .base import JobSource

logger = logging.getLogger(__name__)

API_URL = "https://portal.gupy.io/api/job-search/jobs"
MAX_LIMIT = 100
MAX_OFFSET = 10000
MIN_PUBLISHED_DATE = "2026-01-01"

_ESTADOS_BRASIL = frozenset({
    "acre", "alagoas", "amapa", "amazonas", "bahia", "ceara",
    "distrito federal", "espirito santo", "goias", "maranhao",
    "mato grosso", "mato grosso do sul", "minas gerais", "para",
    "paraiba", "parana", "pernambuco", "piaui", "rio de janeiro",
    "rio grande do norte", "rio grande do sul", "rondonia", "roraima",
    "santa catarina", "sao paulo", "sergipe", "tocantins",
    "ac", "al", "ap", "am", "ba", "ce", "df", "es", "go", "ma",
    "mt", "ms", "mg", "pa", "pb", "pr", "pe", "pi", "rj", "rn",
    "rs", "ro", "rr", "sc", "sp", "se", "to",
})


def parse_gupy_detail(corpo: str, url_final: str = "") -> dict[str, str]:
    """Extrai descricao e empresa declarada na pagina publica da Gupy.

    Aceita tanto JSON-LD JobPosting quanto o estado SSR `__NEXT_DATA__` de
    job boards em versao anterior. Ausencia dos blocos conhecidos em 200 e
    sinalizada com diagnostico, nunca como encerramento definitivo.
    """
    soup = BeautifulSoup(corpo, "html.parser")
    dados: dict[str, str] = {}
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(_html.unescape(script.string or ""))
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            descricao = strip_html(data.get("description") or "")
            if descricao:
                dados["description"] = descricao
            org = data.get("hiringOrganization") or {}
            if isinstance(org, dict):
                empresa = (org.get("name") or "").strip()
                if empresa:
                    dados["company"] = empresa
            break

    next_data = soup.find("script", id="__NEXT_DATA__")
    if next_data is not None:
        try:
            payload = json.loads(next_data.string or "")
            job = payload["props"]["pageProps"]["job"]
        except (KeyError, TypeError, ValueError):
            job = {}
        if isinstance(job, dict):
            if not dados.get("description"):
                partes = [
                    strip_html(job.get(campo) or "")
                    for campo in ("description", "responsibilities", "prerequisites")
                ]
                descricao = " ".join(parte for parte in partes if parte).strip()
                if descricao:
                    dados["description"] = descricao
            if not dados.get("company"):
                career_page = job.get("careerPage") or {}
                if isinstance(career_page, dict):
                    empresa = (career_page.get("name") or "").strip()
                    if empresa:
                        dados["company"] = empresa

    if not dados:
        motivo = (
            "redirecionamento_para_login"
            if "/candidates/signin" in url_final
            else "jobposting_ausente"
        )
        dados[CHAVE_DIAGNOSTICO] = motivo
        dados[CHAVE_DETALHES] = f"url_final={url_final}; corpo={len(corpo)} caracteres"

    return dados

# Paginas de carreiras COMPARTILHADAS (holdings): o careerPageName rotula
# a pagina, nao a empresa. Ex.: Grupo Fertipar -> "Agronegocio". Nesses
# casos a empresa vem do subdominio da URL (grupofertipar.gupy.io).
_PAGINAS_GENERICAS = {
    "agronegocio",
    "banco de talentos",
    "banco talentos",
    "carreiras",
    "vagas",
    "portal de vagas",
    "trabalhe conosco",
    "talentos",
    "gente e gestao",
    "rh",
    "empregos",
    "carreiras e talentos",
}


def _nome_empresa(raw: dict) -> str:
    nome = (raw.get("careerPageName") or "").strip()
    if normalize(nome) in _PAGINAS_GENERICAS:
        slug = urlparse(raw.get("careerPageUrl") or "").hostname or ""
        slug = slug.split(".")[0]
        palavras = [p.capitalize() for p in re.split(r"[-_ ]+", slug) if p]
        derivado = " ".join(palavras)
        if derivado:
            return derivado
    return nome


def _eh_vaga_brasil(raw: dict) -> bool:
    """Descarta vagas publicadas fora do Brasil no Portal Gupy.

    Na API atual do portal, vagas presenciais ou hibridas no Brasil trazem
    `state` com o nome da UF; vagas da America Latina (Bogota, Lima, Santiago,
    etc.) vem com `city` preenchida e `state` vazio. Vagas remotas nacionais
    sem cidade nem estado continuam elegiveis.
    """
    country = normalize(raw.get("country") or "")
    if country and country not in {"brasil", "brazil"}:
        return False
    state = normalize(raw.get("state") or "")
    city = (raw.get("city") or "").strip()
    if state:
        return state in _ESTADOS_BRASIL
    if city and not country:
        return False
    return True


class GupySource(JobSource):
    name = "gupy"
    label = "Gupy (portal.gupy.io)"
    COLLECTION_PROFILE = "tech-broad-v1"
    MAX_PAGES_PER_TERM = 20

    def fetch(self, terms: list[str]) -> list[Job]:
        """Usa consultas amplas de TI na rodada padrao; respeita --terms customizado."""
        consultas = load_gupy_queries()
        effective = consultas if consultas and terms == load_search_terms() else terms
        return super().fetch(effective)

    def fetch_term(self, term: str) -> list[Job]:
        jobs: list[Job] = []
        seen_raw_ids: set[str] = set()
        limit = min(self.settings.page_size, MAX_LIMIT)
        start_page = max(0, self.settings.start_page - 1)
        end_page = max(start_page + 1, self.page_limit())

        for page in range(start_page, end_page):
            offset = page * limit
            if offset >= MAX_OFFSET:
                break

            payload = self.session.get_json(
                API_URL,
                params={"jobName": term, "limit": limit, "offset": offset},
            )

            if payload is None:
                status = getattr(self.session, "last_status_code", None)
                motivo = f"HTTP {status}" if status and status >= 400 else "falha de rede ou resposta nao-JSON"
                message = f"{self.name}/{term}: {motivo} (offset={offset})."
                self.stats.errors.append(message)
                logger.warning(message)
                break

            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                message = f"{self.name}/{term}: resposta fora do formato esperado (offset={offset})."
                self.stats.errors.append(message)
                logger.warning(message)
                break

            batch = payload["data"]
            if not batch:
                break  # fim real da paginacao

            new_raw_in_page = 0
            older_in_page = 0
            for raw in batch:
                if not isinstance(raw, dict):
                    continue
                pub_date = (raw.get("publishedDate") or "")[:10]
                if pub_date and pub_date < MIN_PUBLISHED_DATE:
                    older_in_page += 1
                    continue
                raw_id = raw.get("id")
                if raw_id is None:
                    continue
                ext_id = str(raw_id)
                if ext_id in seen_raw_ids:
                    continue
                seen_raw_ids.add(ext_id)
                new_raw_in_page += 1

                job = self._parse(raw, term)
                if job is not None:
                    jobs.append(job)

            if len(batch) < limit:
                break  # ultima pagina
            if older_in_page == len(batch):
                break  # ordenacao decrescente por data; paginas seguintes sao mais antigas
            if new_raw_in_page == 0 and older_in_page == 0:
                break  # API repetindo resultados; evita loop inutil

        return jobs

    def _parse(self, raw: dict, term: str) -> Job | None:
        job_id = raw.get("id")
        title = raw.get("name")
        if job_id is None or not title:
            return None

        if not _eh_vaga_brasil(raw):
            return None

        city = (raw.get("city") or "").strip()
        state = (raw.get("state") or "").strip()
        location = ", ".join(part for part in (city, state) if part)
        if not location:
            location = (raw.get("country") or "").strip()

        url = raw.get("jobUrl") or raw.get("careerPageUrl") or ""
        if "&inactive" in url.lower():
            return None

        pub_date = (raw.get("publishedDate") or "")[:10]
        if pub_date and pub_date < MIN_PUBLISHED_DATE:
            return None

        raw_description = raw.get("description") or ""
        norm_desc = normalize(strip_html(raw_description))
        if "nao e uma vaga real" in norm_desc or "teste em producao" in norm_desc:
            return None

        return Job(
            source=self.name,
            external_id=str(job_id),
            title=title,
            company=_nome_empresa(raw),
            url=url,
            description=raw_description,
            location=location,
            workplace_type=normalize_workplace(
                raw.get("workplaceType")
                or ("remote" if raw.get("isRemoteWork") else "")
            ),
            published_date=pub_date,
            search_term=term,
        )

