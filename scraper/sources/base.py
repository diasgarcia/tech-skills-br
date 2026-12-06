"""Contrato comum a todos os portais."""

from __future__ import annotations

import logging
import re
from inspect import signature
from abc import ABC, abstractmethod
from functools import cache

from ..config import Settings
from ..http_client import PoliteSession
from ..models import Job, SourceStats, normalize

logger = logging.getLogger(__name__)


@cache
def _signal_pattern(signal: str) -> re.Pattern:
    normalized = normalize(signal)
    if not normalized:
        return re.compile(r"(?!x)x")
    return re.compile(rf"(?<![a-z0-9]){re.escape(normalized)}(?![a-z0-9])")


class JobSource(ABC):
    """Um portal de vagas.

    Para adicionar um portal novo: herde desta classe, implemente
    `fetch_term` e registre a classe em `scraper/sources/__init__.py`.
    """

    name: str = "base"
    label: str = "Base"
    # Deve mudar quando filtros ou escopo alterarem de forma material o
    # volume esperado. O portao de qualidade compara apenas perfis iguais.
    COLLECTION_PROFILE: str | None = None

    # Teto natural de paginas por termo nesta fonte, descoberto por
    # sondagem (ex.: Solides tem 115 paginas no filtro junior; GeekHunter
    # tem 81). O --max-pages da CLI continua valendo como teto MENOR
    # (pilotos locais), mas nunca deixa a fonte passar deste limite.
    MAX_PAGES_PER_TERM: int = 10

    def __init__(self, session: PoliteSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.stats = SourceStats(
            source=self.name,
            collection_profile=self.COLLECTION_PROFILE,
        )
        self.progress_callback = None

    def report(
        self,
        total: int,
        current_term: str | None = None,
        requests: int | None = None,
        progresso: float | None = None,
    ) -> None:
        """Avisa o coletor externo quantas vagas esta fonte ja tem.

        `progresso` e a fracao do trabalho da fonte ja feita (0..1),
        quando a fonte sabe calcular (termos ou paginas processados).
        """
        if self.progress_callback is not None:
            reqs = requests if requests is not None else self.session.request_count
            arguments = (total, current_term, reqs, progresso)
            try:
                callback_signature = signature(self.progress_callback)
            except (TypeError, ValueError):
                callback_signature = None
            if callback_signature is not None:
                for count in range(len(arguments), 0, -1):
                    try:
                        callback_signature.bind(*arguments[:count])
                    except TypeError:
                        continue
                    arguments = arguments[:count]
                    break
            try:
                self.progress_callback(*arguments)
            except Exception as exc:
                logger.warning("[%s] falha no callback de progresso: %s", self.name, exc)

    def page_limit(self) -> int:
        """Teto efetivo de paginacao: o menor entre CLI e o natural da fonte."""
        return min(self.settings.max_pages_per_term, self.MAX_PAGES_PER_TERM)

    def _term_match_signals(self, term: str) -> list[str]:
        """Sinais exigidos para resultados do termo indicado."""
        return self.settings.term_match_rules.get(term, [])

    def _record_unfetched_term(self, term: str) -> None:
        if term not in self.stats.unfetched_terms:
            self.stats.unfetched_terms.append(term)

    def _should_record_term_http_error(self, term: str, status: int, found: list[Job]) -> bool:
        """Define se um status >= 400 ao fim do termo deve ser registrado como erro."""
        return True

    @abstractmethod
    def fetch_term(self, term: str) -> list[Job]:
        """Coleta as vagas de um unico termo de busca."""

    def fetch(self, terms: list[str]) -> list[Job]:
        """Coleta todos os termos, isolando falhas de um termo dos demais."""
        jobs: list[Job] = []
        total_terms = len(terms)
        for idx, term in enumerate(terms, 1):
            if getattr(self.session, "rate_limited", False):
                remaining = terms[idx - 1:]
                for pending in remaining:
                    self._record_unfetched_term(pending)
                logger.warning(
                    "[%s] coleta interrompida por HTTP 429; %d termos nao tentados.",
                    self.name, len(remaining),
                )
                break
            errors_before = len(self.stats.errors)
            try:
                found = self.fetch_term(term)
            except Exception as exc:  # nao derruba a coleta inteira
                message = f"{self.name}/{term}: {exc}"
                logger.warning("Erro coletando %s", message)
                self.stats.errors.append(message)
                self._record_unfetched_term(term)
                continue
            if getattr(self.session, "rate_limited", False):
                self._record_unfetched_term(term)
            status = getattr(self.session, "last_status_code", None)
            if (
                isinstance(status, int)
                and status >= 400
                and len(self.stats.errors) == errors_before
                and self._should_record_term_http_error(term, status, found)
            ):
                message = f"{self.name}/{term}: HTTP {status} durante a coleta."
                logger.warning(message)
                self.stats.errors.append(message)
            sinais = self._term_match_signals(term)
            if sinais:
                total_encontrado = len(found)
                found = [
                    job
                    for job in found
                    if any(
                        _signal_pattern(sinal).search(job.searchable_text())
                        for sinal in sinais
                    )
                ]
                descartadas = total_encontrado - len(found)
                if descartadas:
                    logger.debug(
                        "[%s] '%s': %d resultados sem o sinal esperado",
                        self.name,
                        term,
                        descartadas,
                    )
            if self.settings.parallel_sources:
                logger.debug("[%s] '%s' -> %d vagas", self.name, term, len(found))
            else:
                logger.info("[%s] '%s' -> %d vagas", self.name, term, len(found))
            jobs.extend(found)
            self.report(
                len(jobs),
                current_term=f"[{idx}/{total_terms}] {term}",
                requests=self.session.request_count,
                progresso=idx / total_terms,
            )
        self.stats.raw_jobs = len(jobs)
        self.stats.requests_made = self.session.request_count
        return jobs

