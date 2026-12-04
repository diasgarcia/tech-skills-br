"""Coletor da Gupy.

Endpoint usado: o mesmo JSON que o front do Portal Gupy chama no browser.

    GET https://portal.gupy.io/api/job-search/jobs?jobName=<termo>&limit=<n>&offset=<n>

Descoberto inspecionando a aba Network de https://portal.gupy.io/job-search/term=...
Nao e a API oficial `api.gupy.io` (essa exige token de empresa); este endpoint e
publico e nao pede autenticacao.

Detalhes praticos descobertos testando o endpoint ao vivo:
  - `limit` maximo e 100; acima disso a API responde HTTP 400.
  - `pagination.total` NAO e confiavel: vem limitado ao tamanho da pagina
    (com limit=100 ele responde total=100 mesmo havendo centenas de vagas).
    Por isso paginamos ate receber uma pagina vazia, e nao ate bater o `total`.
"""

from __future__ import annotations

import html as _html
import json
import logging
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..enrichment import CHAVE_DETALHES, CHAVE_DIAGNOSTICO
from ..models import Job, normalize, normalize_workplace, strip_html
from .base import JobSource

logger = logging.getLogger(__name__)

API_URL = "https://portal.gupy.io/api/job-search/jobs"
MAX_LIMIT = 100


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


class GupySource(JobSource):
    name = "gupy"
    label = "Gupy (portal.gupy.io)"
    MAX_PAGES_PER_TERM = 20

    def fetch_term(self, term: str) -> list[Job]:
        jobs: list[Job] = []
        seen_ids: set[str] = set()
        limit = min(self.settings.page_size, MAX_LIMIT)
        start_page = max(0, self.settings.start_page - 1)
        end_page = max(start_page + 1, self.page_limit())

        for page in range(start_page, end_page):

            offset = page * limit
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

            new_in_page = 0
            for raw in batch:
                job = self._parse(raw, term)
                if job is None or job.external_id in seen_ids:
                    continue
                seen_ids.add(job.external_id)
                jobs.append(job)
                new_in_page += 1

            if len(batch) < limit:
                break  # ultima pagina
            if new_in_page == 0:
                break  # API repetindo resultados; evita loop inutil

        return jobs

    def _parse(self, raw: dict, term: str) -> Job | None:
        job_id = raw.get("id")
        title = raw.get("name")
        if job_id is None or not title:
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
        if pub_date and pub_date < "2026-01-01":
            return None

        return Job(
            source=self.name,
            external_id=str(job_id),
            title=title,
            company=_nome_empresa(raw),
            url=url,
            description=raw.get("description") or "",
            location=location,
            workplace_type=normalize_workplace(
                raw.get("workplaceType")
                or ("remote" if raw.get("isRemoteWork") else "")
            ),
            published_date=pub_date,
            search_term=term,
        )

