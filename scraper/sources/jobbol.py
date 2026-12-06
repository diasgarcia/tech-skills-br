"""Jobbol: listagem JSON anonima e detalhes em JSON-LD ou HTML, sem navegador.

A listagem nao traz a descricao. Cada candidato de entrada dentro da janela
recebe uma chamada de detalhe; IDs repetidos reutilizam o detalhe da rodada.
Anuncios promovidos podem furar a ordem de data, entao uma data antiga nao
encerra a paginacao. O teto de paginas continua valendo.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone, UTC
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from ..config import Settings, load_jobbol_searches, load_search_terms
from ..http_client import PoliteSession
from ..models import HIBRIDO, NAO_INFORMADO, PRESENCIAL, REMOTO, Job, normalize
from ..seniority import default_filter
from .base import JobSource

logger = logging.getLogger(__name__)
SITE_URL = "https://candidatos.jobbol.com.br"
API_URL = f"{SITE_URL}/assets/php/buscar-vagas-redis.php"
DETAIL_HOSTS = frozenset({urlsplit(SITE_URL).netloc, "www.jobbol.com.br"})
GONE_ERROR_MIN_COUNT = 5
GONE_ERROR_RATIO = 0.20
MALFORMED_ERROR_MIN_COUNT = 5
MALFORMED_ERROR_RATIO = 0.20
RESULTADOS_POR_PAGINA = 50
FUSO_BRASIL = timezone(timedelta(hours=-3))


def _jobposting(html: str) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except ValueError:
            continue
        nodes = data if isinstance(data, list) else [data]
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if node.get("@type") == "JobPosting":
                return node
            graph = node.get("@graph")
            for item in graph if isinstance(graph, list) else []:
                if isinstance(item, dict) and item.get("@type") == "JobPosting":
                    return item
    return None


def _html_posting(html: str) -> dict | None:
    """Le o detalhe das vagas proprias que nao publicam JobPosting."""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("#vagaContainer .jb-vaga-corpo")
    title = soup.select_one("#vagaContainer h1.pl-manchete-titulo")
    canonical = soup.select_one('link[rel="canonical"]')
    if body is None or title is None or canonical is None:
        return None
    url = urlsplit(canonical.get("href", ""))
    match = re.fullmatch(r"/vaga/([0-9]+)-[^/]+/?", url.path)
    if url.scheme != "https" or url.netloc not in DETAIL_HOSTS or match is None:
        return None

    sections = []
    has_description = False
    for heading in body.select("h2.jb-vaga-secao"):
        label = heading.get_text(" ", strip=True)
        section = normalize(label)
        if section not in {"atividades", "requisitos", "observacoes", "beneficios"}:
            continue
        paragraphs = []
        for sibling in heading.next_siblings:
            if getattr(sibling, "name", None) is None:
                continue
            if sibling.name not in {"p", "ul", "ol"}:
                break
            if sibling.get_text(" ", strip=True):
                paragraphs.append(str(sibling))
        if paragraphs:
            sections.append(f"<p><strong>{label}</strong></p>" + "".join(paragraphs))
            has_description = has_description or section != "beneficios"
    if not has_description:
        return None

    company = body.select_one(".jb-empresa-nome")
    return {
        "title": title.get_text(" ", strip=True),
        "identifier": {"value": f"v{match.group(1)}"},
        "description": "".join(sections),
        "hiringOrganization": {"name": company.get_text(" ", strip=True) if company else ""},
    }


def _descricao(raw: str) -> str:
    """Mantem Observacoes tecnicas antes dos beneficios, que o extrator corta."""
    soup = BeautifulSoup(raw, "html.parser")
    headers = soup.find_all("p")
    observations = next((p for p in headers if normalize(p.get_text(" ", strip=True)) == "observacoes"), None)
    benefits = next((p for p in headers if normalize(p.get_text(" ", strip=True)) == "beneficios"), None)
    if observations is not None and benefits is not None:
        section = [observations]
        for sibling in observations.next_siblings:
            if getattr(sibling, "name", None) == "p" and sibling.find("strong"):
                break
            section.append(sibling)
        observations.string = "Requisitos adicionais (Observações)"
        for node in section:
            benefits.insert_before(node.extract())
    return soup.get_text(" ", strip=True)


def _mesma_vaga(
    posting: dict, response, job_id: str, title: str, listed_url: str | None = None,
) -> bool:
    identifier = posting.get("identifier") or {}
    if listed_url is None and (
        not isinstance(identifier, dict) or str(identifier.get("value", job_id)) == job_id
    ):
        return True
    if not isinstance(identifier, dict):
        return False

    # O ID antigo redireciona para /vaga/{novo_id}-{slug}, cujo JSON-LD usa v{novo_id}.
    final = urlsplit(getattr(response, "url", "") or "")
    match = re.fullmatch(r"/vaga/([0-9]+)-[^/]+/?", final.path)
    if final.scheme != "https" or final.netloc not in DETAIL_HOSTS or match is None:
        return False
    if str(identifier.get("value")) != f"v{match.group(1)}":
        return False
    posting_title = posting.get("title")
    if not isinstance(posting_title, str) or normalize(posting_title) != normalize(title):
        return False
    if listed_url is not None:
        listed = re.fullmatch(r"/vaga/([0-9]+)-[^/]+/?", urlsplit(listed_url).path)
        return listed is not None and listed.group(1) == match.group(1)
    history = getattr(response, "history", None) or []
    return bool(history) and getattr(history[0], "url", "") == f"{SITE_URL}/vaga/{job_id}"


class JobbolSource(JobSource):
    name = "jobbol"
    label = "Jobbol"
    COLLECTION_PROFILE = "last-3d-jsonld-v1"
    MAX_PAGES_PER_TERM = 100

    def __init__(self, session: PoliteSession, settings: Settings) -> None:
        super().__init__(session, settings)
        self.searches = load_jobbol_searches()
        self._details: dict[str, Job | None] = {}
        self._detail_attempts = 0
        self._detail_successes = 0
        self._gone_count = 0
        self._listing_total = 0
        self._malformed_count = 0
        self.stats.collection_profile = f"last-{settings.jobbol_days_back}d-jsonld-v1"

    def fetch(self, terms: list[str]) -> list[Job]:
        self._details.clear()
        self._detail_attempts = 0
        self._detail_successes = 0
        self._gone_count = 0
        self._listing_total = 0
        self._malformed_count = 0
        searches = list(self.searches) if terms == load_search_terms() else terms
        jobs = super().fetch(searches)
        self._verificar_excesso_410()
        self._verificar_excesso_malformados()
        return jobs

    def _verificar_excesso_malformados(self) -> None:
        if not self._malformed_count or not self._listing_total:
            return
        if self._malformed_count == self._listing_total:
            self._erro(
                f"nenhum registro valido na listagem; "
                f"{self._malformed_count}/{self._listing_total} sem ID ou titulo valido"
            )
            return
        if (
            self._malformed_count >= MALFORMED_ERROR_MIN_COUNT
            and self._malformed_count / self._listing_total >= MALFORMED_ERROR_RATIO
        ):
            self._erro(
                f"excesso de registros sem ID ou titulo valido na listagem "
                f"({self._malformed_count}/{self._listing_total})"
            )

    def _verificar_excesso_410(self) -> None:
        if not self._gone_count or not self._detail_attempts:
            return
        if self._detail_successes == 0:
            self._erro(
                f"nenhum detalhe valido obtido; HTTP 410 em "
                f"{self._gone_count}/{self._detail_attempts} detalhes"
            )
            return
        if (
            self._gone_count >= GONE_ERROR_MIN_COUNT
            and self._gone_count / self._detail_attempts >= GONE_ERROR_RATIO
        ):
            self._erro(
                f"excesso de detalhes indisponiveis com HTTP 410 "
                f"({self._gone_count}/{self._detail_attempts} detalhes)"
            )

    def fetch_term(self, term: str) -> list[Job]:
        page_size = min(self.settings.page_size, RESULTADOS_POR_PAGINA)
        params = dict(self.searches.get(term, {"cargo": term}))
        params.update(sort="data_desc", limit=page_size)
        cutoff = datetime.now(UTC) - timedelta(days=self.settings.jobbol_days_back)
        jobs: list[Job] = []
        seen: set[str] = set()
        start_page = max(0, self.settings.start_page - 1)
        params["offset"] = start_page * page_size

        for _ in range(start_page, max(start_page + 1, self.page_limit())):
            payload = self.session.get_json(API_URL, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("vagas"), list):
                self._erro(f"{term}: listagem indisponivel ou fora do formato esperado")
                break
            batch = payload["vagas"]
            if not batch:
                break
            novos = 0
            for raw in batch:
                if getattr(self.session, "rate_limited", False):
                    break
                self._listing_total += 1
                if not isinstance(raw, dict):
                    self._erro(f"{term}: registro fora do formato esperado")
                    continue
                job_id = str(raw.get("jobkey") or "")
                title = raw.get("CARGO") or ""
                if not job_id.isdigit() or not isinstance(title, str) or not title.strip():
                    self._malformed_count += 1
                    logger.warning(
                        "%s: %s: registro ignorado sem ID ou titulo valido (jobkey=%r, cargo=%r)",
                        self.name,
                        term,
                        raw.get("jobkey"),
                        raw.get("CARGO"),
                    )
                    continue
                if job_id in seen:
                    continue
                seen.add(job_id)
                novos += 1
                try:
                    published = datetime.fromtimestamp(int(raw["post_date_epoch"]), UTC)
                except (KeyError, ValueError, TypeError, OverflowError, OSError):
                    self._erro(f"{job_id}: data de publicacao invalida")
                    continue
                if published < cutoff:
                    continue
                if self.settings.only_junior and not default_filter().is_entry_level(title):
                    continue
                if job_id not in self._details:
                    self._details[job_id] = self._detalhe(raw, published, term)
                job = self._details[job_id]
                if job is not None:
                    jobs.append(job)
            if novos == 0 or getattr(self.session, "rate_limited", False):
                break
            total = payload.get("total")
            if isinstance(total, int) and params["offset"] + len(batch) >= total:
                break
            # Respeita o tamanho efetivamente retornado se o servidor reduzir
            # o limit. Avancar pelo tamanho pedido poderia pular anuncios.
            params["offset"] += len(batch)
        return jobs

    def _erro(self, message: str) -> None:
        message = f"{self.name}: {message}"
        logger.warning(message)
        self.stats.errors.append(message)

    def _detalhe(self, raw: dict, published: datetime, term: str) -> Job | None:
        job_id = str(raw["jobkey"])
        url = f"{SITE_URL}/vaga/{job_id}"
        listed_url = None
        link = raw.get("link")
        if link:
            if not isinstance(link, str):
                self._erro(f"{job_id}: link da listagem fora do formato esperado")
                return None
            parsed = urlsplit(urljoin(SITE_URL, link))
            migrated = re.fullmatch(r"/vaga/([0-9]+)-[^/]+/?", parsed.path)
            valid_path = parsed.path == f"/vaga/{job_id}" or (
                migrated is not None and migrated.group(1) == str(raw.get("id_vaga"))
            )
            if parsed.scheme != "https" or parsed.netloc not in DETAIL_HOSTS or not valid_path:
                self._erro(f"{job_id}: link da listagem divergente (link={link!r})")
                return None
            if migrated is not None:
                city_id = str(raw.get("id_cidade") or "")
                query = parsed.query
                if not query and city_id.isdigit():
                    query = urlencode({"cidade": city_id})
                url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))
                listed_url = url
        self._detail_attempts += 1
        response = self.session.get(url)
        if response is None:
            status = getattr(self.session, "last_status_code", None)
            if status == 410:
                self._gone_count += 1
                self.session.last_status_code = None
                logger.info("%s: %s: detalhe encerrado no portal (http=410; url=%s)", self.name, job_id, url)
                return None
            self._erro(f"{job_id}: detalhe indisponivel (http={status}; url={url})")
            return None
        posting = _jobposting(response.text) or _html_posting(response.text)
        if posting is None or not isinstance(posting.get("description"), str) or not posting["description"].strip():
            self._erro(
                f"{job_id}: detalhe sem descricao valida em JSON-LD ou HTML "
                f"(url={getattr(response, 'url', url)})"
            )
            return None
        if not _mesma_vaga(posting, response, job_id, raw["CARGO"], listed_url):
            self._erro(
                f"{job_id}: identidade divergente no detalhe "
                f"(identifier={posting.get('identifier')!r}; url={getattr(response, 'url', url)!r})"
            )
            return None
        org = posting.get("hiringOrganization") or {}
        company = org.get("name", "") if isinstance(org, dict) else ""
        location = ", ".join(str(raw.get(key) or "").strip() for key in ("CIDADE", "ESTADO")
                             if raw.get(key))
        workplace = {
            "presencial": PRESENCIAL, "remota": REMOTO, "remoto": REMOTO,
            "hibrida": HIBRIDO, "hibrido": HIBRIDO,
        }.get(normalize(raw.get("TIPO") or ""), NAO_INFORMADO)
        if workplace == NAO_INFORMADO and posting.get("jobLocationType") == "TELECOMMUTE":
            workplace = REMOTO
        self._detail_successes += 1
        return Job(
            source=self.name, external_id=job_id, title=raw["CARGO"],
            company=company or str(raw.get("EMPRESA") or ""), url=url,
            description=_descricao(posting["description"]), location=location,
            workplace_type=workplace, workplace_declared=workplace != NAO_INFORMADO,
            published_date=published.astimezone(FUSO_BRASIL).date().isoformat(), search_term=term,
        )
