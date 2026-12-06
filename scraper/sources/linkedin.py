"""Coletor do LinkedIn Jobs pela API de convidado (sem login).

    GET https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search
        ?keywords=<termo>&geoId=106057199&f_TPR=r86400&sortBy=DD&start=<n>

E o endpoint que o proprio site chama para carregar mais resultados na busca
publica. Devolve um fragmento HTML com 10 cards por chamada, e responde 200 ate
com o User-Agent do projeto -- nao exige navegador nem sessao.

**A localizacao precisa ser o geoId.** Passar `location=Brasil` (em portugues)
falha em silencio: a API responde 200 e devolve vagas dos Estados Unidos
("Brooklyn, NY", "San Francisco Bay Area"). `location=Brazil` em ingles filtra
quase tudo, mas o geoId e o unico que acertou 10 de 10 nos testes.

Limitacao: o card da busca **nao traz a descricao da vaga**. A classificacao
desta fonte se apoia so no titulo -- que no LinkedIn costuma ser descritivo
("Desenvolvedor Back-end Junior"). Buscar a descricao exigiria uma requisicao
por vaga, o que multiplicaria a carga no portal e aumentaria o risco de bloqueio.

Esta e a fonte com maior chance de passar a bloquear no futuro. Se isso
acontecer, `PoliteSession.get` devolve None, o coletor devolve o que tiver e a
coleta das outras fontes segue normalmente.
"""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from ..classifier import default_classifier
from ..config import (
    Settings,
    expand_linkedin_terms,
    load_source_term_exclusions,
    workplace_override,
)
from ..http_client import PoliteSession
from ..linkedin_state import WINDOW_24H_SECONDS, linkedin_collection_profile
from ..models import (
    HIBRIDO,
    NAO_INFORMADO,
    PRESENCIAL,
    REMOTO,
    Job,
    normalize,
    normalize_workplace,
)
from ..seniority import default_filter
from .base import JobSource


logger = logging.getLogger(__name__)

API_URL = (
    "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
)

# geoId do Brasil no LinkedIn. Ver o docstring: o nome do pais em portugues
# nao filtra nada e traz vagas dos EUA sem qualquer aviso.
GEO_ID_BRASIL = "106057199"

# As rodadas regulares sao incrementais. Como o projeto coleta tres vezes ao
# dia, 24 horas dao sobreposicao suficiente sem reler todo o historico em cada
# termo. A base consolidada preserva as vagas encontradas em rodadas anteriores.
FILTRO_ULTIMAS_24_HORAS = "r86400"
ORDENACAO_MAIS_RECENTES = "DD"

RESULTADOS_POR_PAGINA = 10

_ID_RE = re.compile(r"(\d+)$")
_WS_RE = re.compile(r"\s+")


DETAIL_API_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"


def parse_linkedin_description(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    node = soup.select_one(".show-more-less-html__markup, .description__text")
    return _WS_RE.sub(" ", node.get_text(" ", strip=True)).strip() if node else ""


class LinkedInSource(JobSource):

    name = "linkedin"
    label = "LinkedIn Jobs"
    COLLECTION_PROFILE = linkedin_collection_profile(WINDOW_24H_SECONDS)
    # O portal entrega ate ~1.000 vagas por termo (medido: sem repeticao
    # pagina a pagina ate o start=990). O teto classico da busca guest.
    MAX_PAGES_PER_TERM = 100

    def __init__(self, session: PoliteSession, settings: Settings) -> None:
        super().__init__(session, settings)
        self._window_seconds = settings.linkedin_window_seconds
        self.stats.collection_profile = linkedin_collection_profile(self._window_seconds)
        self._known_ids = settings.linkedin_known_ids
        self._extra_match_rules: dict[str, list[str]] = {}
        self._had_429 = False
        self._seniority_filter = (
            default_filter() if (self._known_ids and settings.only_junior) else None
        )
        self._classifier = (
            default_classifier() if (self._known_ids and settings.only_junior) else None
        )

    def _term_match_signals(self, term: str) -> list[str]:
        return self._extra_match_rules.get(term) or super()._term_match_signals(term)

    def _order_terms(self, terms: list[str]) -> list[str]:
        priority = self.settings.linkedin_priority_terms
        if not priority:
            return terms
        available = set(terms)
        front: list[str] = []
        seen: set[str] = set()
        for term in priority:
            if term in available and term not in seen:
                front.append(term)
                seen.add(term)
        if not front:
            return terms
        return front + [term for term in terms if term not in seen]

    def _is_early_stop_page(self, batch: list[Job]) -> bool:
        """Indica se a pagina so trouxe vagas elegiveis ja presentes no banco."""
        if not self._known_ids:
            return False
        known_hits = 0
        for job in batch:
            if job.external_id in self._known_ids:
                known_hits += 1
                continue
            if self._seniority_filter is not None and self._classifier is not None:
                if (
                    self._seniority_filter.blocks_entry(job.title, job.description)
                    or not self._seniority_filter.is_entry_level(job.title)
                    or not self._classifier.is_tech(job.title, job.description)
                ):
                    continue
            return False
        return known_hits > 0

    def _should_record_term_http_error(self, term: str, status: int, found: list[Job]) -> bool:
        if status == 429 and not getattr(self.session, "rate_limited", False):
            return False
        return True

    def fetch(self, terms: list[str]) -> list[Job]:
        effective, extra_match_rules = expand_linkedin_terms(
            terms,
            excluded=load_source_term_exclusions(self.name),
            term_match_rules=self.settings.term_match_rules,
        )
        self._extra_match_rules = extra_match_rules
        self._had_429 = False
        ordered = self._order_terms(effective)
        jobs = super().fetch(ordered)
        if ordered and not getattr(self.session, "rate_limited", False) and not self.stats.errors:
            if self._had_429 and not jobs:
                message = "linkedin: nenhuma vaga obtida devido a bloqueios HTTP 429."
                logger.warning(message)
                self.stats.errors.append(message)
            elif len(self.stats.unfetched_terms) >= max(1, (len(ordered) + 1) // 2):
                message = (
                    f"linkedin: {len(self.stats.unfetched_terms)}/{len(ordered)} "
                    "termos ficaram sem coleta por HTTP 429."
                )
                logger.warning(message)
                self.stats.errors.append(message)
        return jobs

    def fetch_term(self, term: str) -> list[Job]:
        jobs: list[Job] = []
        seen: set[str] = set()
        consecutive_known_pages = 0
        known_pages_stop = self.settings.linkedin_known_pages_stop

        start_page = max(0, self.settings.start_page - 1)
        end_page = max(start_page + 1, self.page_limit())

        for page in range(start_page, end_page):
            response = self.session.get(
                API_URL,
                params={
                    "keywords": term,
                    "geoId": GEO_ID_BRASIL,
                    "f_TPR": f"r{self._window_seconds}",
                    "sortBy": ORDENACAO_MAIS_RECENTES,
                    "start": page * RESULTADOS_POR_PAGINA,
                },
            )

            if response is None:
                if getattr(self.session, "last_status_code", None) == 429:
                    self._had_429 = True
                    if not getattr(self.session, "rate_limited", False):
                        if page == start_page:
                            self._record_unfetched_term(term)
                            logger.warning(
                                "[linkedin] '%s': HTTP 429 na pagina inicial; "
                                "seguindo para o proximo termo.",
                                term,
                            )
                        else:
                            logger.warning(
                                "[linkedin] '%s': HTTP 429 na pagina %d; "
                                "preservando %d vaga(s) e seguindo para o proximo termo.",
                                term,
                                page + 1,
                                len(jobs),
                            )
                break

            batch = self._parse_page(response.text, term)
            if not batch:
                break

            novos = 0
            for job in batch:
                if job.external_id in seen:
                    continue
                seen.add(job.external_id)
                novos += 1
                jobs.append(job)

            if novos == 0:
                break  # a API comecou a repetir resultados

            if known_pages_stop > 0 and self._known_ids:
                if self._is_early_stop_page(batch):
                    consecutive_known_pages += 1
                    if consecutive_known_pages >= known_pages_stop:
                        logger.debug(
                            "[linkedin] '%s': parada antecipada na pagina %d "
                            "(%d paginas seguidas ja conhecidas no banco).",
                            term,
                            page + 1,
                            consecutive_known_pages,
                        )
                        break
                else:
                    consecutive_known_pages = 0

        return jobs

    def _parse_page(self, html: str, term: str) -> list[Job]:
        soup = BeautifulSoup(html, "html.parser")
        jobs: list[Job] = []
        for card in soup.select("div.base-card"):
            job = self._parse_card(card, term)
            if job is not None:
                jobs.append(job)
        return jobs

    def _parse_card(self, card, term: str) -> Job | None:
        urn = card.get("data-entity-urn") or ""
        match = _ID_RE.search(urn)
        title = self._text(card.select_one("h3.base-search-card__title"))
        if match is None or not title:
            return None

        link = card.select_one("a.base-card__full-link")
        url = (link.get("href") or "").split("?")[0] if link else ""

        momento = card.select_one("time")
        publicada = (momento.get("datetime") or "") if momento else ""

        location = self._text(card.select_one("span.job-search-card__location"))
        card_text = self._text(card)
        external_id = match.group(1)
        workplace_label = self._workplace_label(card) or workplace_override(
            self.name, external_id
        )

        return Job(
            source=self.name,
            external_id=external_id,
            title=title,
            company=self._text(card.select_one("h4.base-search-card__subtitle")),
            url=url,
            description="",  # o card da busca nao traz a descricao
            location=location,
            workplace_type=self._modalidade(
                location,
                card_text,
                title,
                workplace_label=workplace_label,
            ),
            workplace_declared=bool(
                workplace_label
                and normalize_workplace(workplace_label) != NAO_INFORMADO
            ),
            published_date=publicada[:10],
            search_term=term,
        )

    @staticmethod
    def _modalidade(
        location: str,
        card_text: str = "",
        title: str = "",
        *,
        workplace_label: str = "",
    ) -> str:
        """Infere a modalidade com base no padrao do LinkedIn.

        - Campo de modalidade do card -> rotulo declarado pelo anunciante
        - Card/Local/Titulo contendo modalidade explicita -> modalidade indicada
        - Cidade sem modalidade -> Não informado

        A modalidade declarada no card tem prioridade sobre titulo, descricao
        resumida e localizacao. O titulo ainda cobre anuncios que escrevem
        "Trabalho Remoto" sem preencher o campo padrao.
        """
        declared = normalize_workplace(workplace_label)
        if declared != NAO_INFORMADO:
            return declared

        full_text = normalize(f"{location} {card_text} {title}")
        if not full_text:
            return NAO_INFORMADO
        if "hibrid" in full_text or "hybrid" in full_text:
            return HIBRIDO
        if "remoto" in full_text or "remote" in full_text:
            return REMOTO
        if "presencial" in full_text or "on site" in full_text or "onsite" in full_text:
            return PRESENCIAL
        return NAO_INFORMADO

    @classmethod
    def _workplace_label(cls, card) -> str:
        """Le o rotulo de modalidade que o LinkedIn inclui no card, quando ha."""
        selectors = (
            ".job-search-card__workplace-type",
            ".job-search-card__metadata-item",
            "[data-test*='workplace']",
        )
        for node in card.select(", ".join(selectors)):
            label = cls._text(node)
            if normalize_workplace(label) != NAO_INFORMADO:
                return label
        return ""




    @staticmethod
    def _text(node) -> str:
        if node is None:
            return ""
        return _WS_RE.sub(" ", node.get_text(" ", strip=True)).strip()
