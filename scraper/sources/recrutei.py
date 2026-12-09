"""Coletor do Recrutei Empregos (empregos.recrutei.com.br).

Tudo renderizado no servidor, sem autenticacao:

- O detalhe da vaga (/vaga/{empresa}/{id}-{slug}) traz um bloco
  JSON-LD JobPosting completo: titulo, descricao integral (requisitos,
  atividades e beneficios), datePosted (ISO, data real), validThrough,
  employmentType, hiringOrganization (empresa) e jobLocation
  (cidade/UF). A descricao ja vem completa: a fonte NAO entra na fila
  de enriquecimento.
- A descoberta usa duas vias publicas:
  - Diario (padrao): sitemap-vagas-1.xml com <lastmod> -- pega so as
    vagas mudadas na janela de dias (recrutei_days_back, padrao 24h).
  - Coleta completa (--recrutei-full): paginacao SSR de /vagas?page=N
    (12 por pagina, rel=next). O sitemap cobre so as ~1.000 vagas mais
    recentes; a listagem expoe todas as ativas (~3,7k).
- Checkpoint completo em output/recrutei_partial.csv: cada vaga
  gravada na hora; rodada interrompida retoma sem refazer GET e o
  pipeline confirma o arquivo somente depois da exportacao.

Detalhes descobertos testando ao vivo:

- Sem rate limit (12 requests em rajada, tudo 200) e sem bot-check:
  requests puro funciona.
- robots.txt tem Disallow em /api/ (a API e off-limits), mas sitemap e
  paginas SSR sao publicas de proposito para indexadores: consumir
  essas vias nao e contorno de bloqueio.
- Categorias tech da listagem: tecnologia (609 vagas), dados (297) e
  ti (163); o total ativo e ~3.701.
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
from datetime import datetime, timedelta, UTC
from pathlib import Path

from ..checkpoints import CHECKPOINT_NAMES, JobCheckpoint
from ..models import (
    HIBRIDO,
    NAO_INFORMADO,
    PRESENCIAL,
    REMOTO,
    Job,
    normalize,
)
from .base import JobSource

logger = logging.getLogger(__name__)

PORTAL_URL = "https://empregos.recrutei.com.br"
SITEMAP_URL = f"{PORTAL_URL}/sitemap-vagas-1.xml"
LISTAGEM_URL = f"{PORTAL_URL}/vagas"

CHECKPOINT_NAME = CHECKPOINT_NAMES["recrutei"]

_VAGA_URL_RE = re.compile(r'<loc>([^<]+/vaga/[^<]+)</loc>')
_LASTMOD_RE = re.compile(r"<lastmod>([^<]+)</lastmod>")
# A listagem nao usa ancoras para os cards: as URLs das vagas vem num
# bloco JSON-LD ItemList (e, em menor escala, em hrefs absolutos).
_CARD_ABS_RE = re.compile(r'https://empregos\.recrutei\.com\.br/vaga/[^"\']+')
_CARD_REL_RE = re.compile(r'href="(/vaga/[a-z0-9-]+/[^"]+)"')


def _vid_da_url(url: str) -> str:
    """Id estavel da vaga a partir da URL (/vaga/{empresa}/{id}[-slug]).

    O portal usa dois formatos: numerico (156991-motorista...) e UUID
    (7b2d9a38-9099-...). No numerico, o prefixo antes do primeiro hifen
    e o id; no UUID, o segmento inteiro e o id.
    """
    seg = url.rstrip("/").rsplit("/", 1)[-1]
    if re.fullmatch(r"[0-9a-f]{8}-[0-9a-f-]{20,36}", seg):
        return seg
    return seg.split("-", 1)[0]


class RecruteiSource(JobSource):
    name = "recrutei"
    label = "Recrutei"
    MAX_PAGES_PER_TERM = 1  # sem paginacao por termo; a descoberta e propria

    def fetch(self, terms: list[str]) -> list[Job]:
        """Ignora os termos do projeto: o recorte vem do sitemap/listing."""
        if terms:
            logger.debug("[%s] termos ignorados; descoberta via sitemap/listing", self.name)
        if getattr(self.settings, "recrutei_full", False):
            return self._coletar_completa()
        return self._coletar_sitemap()

    def fetch_term(self, term: str) -> list[Job]:
        del term
        return []

    def _checkpoint_path(self) -> Path:
        return Path(self.settings.output_dir) / CHECKPOINT_NAME

    def _coletar_sitemap(self) -> list[Job]:
        response = self.session.get(SITEMAP_URL)
        if response is None or not response.text.strip():
            logger.warning("[%s] sitemap inacessivel; abortando a coleta", self.name)
            return self._coletar_detalhes([])

        dias = max(1, int(getattr(self.settings, "recrutei_days_back", 1) or 1))
        recencia = datetime.now(UTC) - timedelta(days=dias)
        corte = datetime(2026, 1, 1, tzinfo=UTC)
        limite = max(recencia, corte)

        alvos: list[str] = []
        for m in _VAGA_URL_RE.finditer(response.text):
            lm = _LASTMOD_RE.search(response.text, m.end())
            if lm is None:
                continue
            try:
                data = datetime.fromisoformat(lm.group(1).replace("Z", "+00:00"))
            except ValueError:
                continue
            if data < limite:
                continue
            alvos.append(m.group(1))

        logger.info("[%s] sitemap: %d vagas dentro da janela", self.name, len(alvos)) if not self.settings.parallel_sources else logger.debug(
            "[%s] sitemap: %d vagas dentro da janela", self.name, len(alvos)
        )
        return self._coletar_detalhes(alvos)

    def _coletar_completa(self) -> list[Job]:
        alvos: list[str] = []
        seen_urls: set[str] = set()
        page = 1
        while True:
            response = self.session.get(LISTAGEM_URL, params={"page": page})
            if response is None or not response.text.strip():
                break
            novos = 0
            for url in _CARD_ABS_RE.findall(response.text):
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                alvos.append(url)
                novos += 1
            for href in _CARD_REL_RE.findall(response.text):
                url = f"{PORTAL_URL}{href}"
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                alvos.append(url)
                novos += 1
            if novos == 0:
                break
            if page % 20 == 0:
                logger.info("[%s] listing: %d paginas, %d vagas", self.name, page, len(alvos))
            page += 1
            if page > 600:
                break

        logger.info("[%s] listing completa: %d vagas", self.name, len(alvos))
        return self._coletar_detalhes(alvos)

    def _coletar_detalhes(self, alvos: list[str]) -> list[Job]:
        checkpoint = JobCheckpoint(self._checkpoint_path(), self.name)
        jobs = checkpoint.load()
        seen = {job.external_id for job in jobs}
        recovered_count = len(jobs)
        if seen and not self.settings.parallel_sources:
            logger.info("[%s] retomando checkpoint com %d vagas ja coletadas",
                        self.name, len(seen))
        for idx, url in enumerate(alvos, 1):
            if getattr(self.session, "rate_limited", False):
                break
            if _vid_da_url(url) in seen:
                continue
            page = self.session.get(url)
            if page is None:
                continue
            if not page.text.strip():
                logger.warning(
                    "[%s] body vazio em %s; parando a coleta "
                    "(o checkpoint fica para retomar)", self.name, url,
                )
                break
            job = self._parse_page(page.text, url)
            if job is None or job.external_id in seen:
                continue
            checkpoint.save([*jobs, job])
            seen.add(job.external_id)
            jobs.append(job)
            new_count = len(jobs) - recovered_count
            if new_count % 25 == 0:
                log_progress = logger.debug if self.settings.parallel_sources else logger.info
                log_progress("[%s] progresso: %d vagas novas", self.name, new_count)
                self.report(
                    len(jobs),
                    current_term=f"{new_count} vagas novas",
                    progresso=idx / len(alvos),
                )

        self.stats.raw_jobs = len(jobs)
        self.stats.requests_made = self.session.request_count
        return jobs

    def _parse_page(self, html: str, url: str) -> Job | None:
        for m in re.finditer(
            r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.S
        ):
            try:
                data = json.loads(m.group(1))
            except ValueError:
                continue
            if data.get("@type") != "JobPosting":
                continue

            title = (data.get("title") or "").strip()
            if not title:
                return None

            published = (data.get("datePosted") or "")[:10]
            if published and published < "2026-01-01":
                return None

            org = data.get("hiringOrganization") or {}
            local = data.get("jobLocation") or {}
            endereco = local.get("address") or {}
            cidade = endereco.get("addressLocality") or ""
            uf = endereco.get("addressRegion") or ""
            location = ", ".join(p for p in (cidade, uf) if p)

            # A modalidade/lugar fica no bloco estruturado d2-datablock__cell
            # (layout atual) ou no header legado <h6>, e nao no JSON-LD (que
            # costuma vir sem address para vagas remotas).
            workplace, workplace_declared = self._modalidade_da_pagina(
                html, title, data.get("description") or ""
            )
            if not location:
                location = self._local_do_header(html)

            vid = _vid_da_url(url)
            if not vid:
                return None

            return Job(
                source=self.name,
                external_id=vid,
                title=title,
                company=(org.get("name") or "").strip(),
                url=url,
                description=data.get("description") or "",
                location=location,
                workplace_type=workplace,
                workplace_declared=workplace_declared,
                published_date=published,
                search_term="sitemap" if "sitemap" in url else "listing",
            )
        return None

    @staticmethod
    def _campo_datablock(html: str, label: str) -> str:
        """Extrai o valor de uma celula ``d2-datablock__cell`` pelo rotulo."""
        alvo = normalize(label)
        for m in re.finditer(
            r'<div[^>]*class="[^"]*d2-datablock__cell[^"]*"[^>]*>(.*?)</div>',
            html,
            re.S,
        ):
            bloco = m.group(1)
            lbl_m = re.search(
                r'<span[^>]*class="[^"]*d2-datablock__label[^"]*"[^>]*>(.*?)</span>',
                bloco,
                re.S,
            )
            val_m = re.search(
                r'<span[^>]*class="[^"]*d2-datablock__value[^"]*"[^>]*>(.*?)</span>',
                bloco,
                re.S,
            )
            if not lbl_m or not val_m:
                continue
            lbl_txt = html_lib.unescape(
                re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", lbl_m.group(1)))
            ).strip()
            if normalize(lbl_txt) != alvo:
                continue
            return html_lib.unescape(
                re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", val_m.group(1)))
            ).strip()
        return ""

    @staticmethod
    def _texto_do_header(html: str) -> str:
        """Texto do bloco legado do header da vaga (<h6 ... text-center pb-2>
        com o icone de mapa), onde o portal colocava "Remoto"/"Hibrido"/
        "Presencial" ou a cidade. Devolve "" quando o bloco nao existe."""
        m = re.search(
            r'<h6[^>]*class="[^"]*text-muted text-center pb-2[^"]*"[^>]*>(.*?)</h6>',
            html,
            re.S,
        )
        if not m:
            return ""
        return html_lib.unescape(
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1)))
        ).strip()

    @classmethod
    def _modalidade_da_pagina(
        cls, html: str, titulo: str = "", descricao: str = ""
    ) -> tuple[str, bool]:
        modelo = cls._campo_datablock(html, "Modelo")
        if modelo:
            alvo = normalize(modelo)
            if "remot" in alvo or "home office" in alvo:
                return REMOTO, True
            if "hibrid" in alvo:
                return HIBRIDO, True
            if "presencial" in alvo:
                return PRESENCIAL, True
            if "informado" in alvo:
                return NAO_INFORMADO, False

        texto = cls._texto_do_header(html)
        if not texto:
            return NAO_INFORMADO, False
        alvo = normalize(texto)
        if "remot" in alvo or "home office" in alvo:
            return REMOTO, True
        if "hibrid" in alvo:
            return HIBRIDO, True
        if "presencial" in alvo:
            return PRESENCIAL, True
        if "informado" in alvo:
            return NAO_INFORMADO, False
        # O header legado mostra so a cidade; a modalidade (quando nao e
        # presencial) aparece no titulo ou numa frase explicita da descricao.
        # Mencoes soltas de "home office"/"remoto" na descricao sao armadilha:
        # "Auxilio Home Office" e beneficio e "suporte remoto a clientes"
        # e atividade, nao modalidade de trabalho.
        pistas_titulo = normalize(titulo)
        if "hibrid" in pistas_titulo:
            return HIBRIDO, False
        if "remot" in pistas_titulo or "home office" in pistas_titulo:
            return REMOTO, False
        if "presencial" in pistas_titulo:
            return PRESENCIAL, False
        # O JSON-LD costuma colar texto ("JuniorAtuacao Hibrida"): separar
        # maiuscula colada em minuscula antes de casar as palavras-chave.
        alvo_desc = normalize(
            re.sub(r"([a-z])([A-ZÀ-Ú])", r"\1 \2", descricao or "")
        )
        for m in re.finditer(
            r"\b(modelo|atuacao|trabalho|regime|local|forma|modalidade|jornada)\b",
            alvo_desc,
        ):
            trecho = alvo_desc[m.end(): m.end() + 60]
            if "hibrid" in trecho:
                return HIBRIDO, False
            if "remot" in trecho or "home office" in trecho:
                return REMOTO, False
            if "presencial" in trecho:
                return PRESENCIAL, False
        return PRESENCIAL, False

    @classmethod
    def _modalidade_do_header(cls, html: str, titulo: str = "", descricao: str = "") -> str:
        return cls._modalidade_da_pagina(html, titulo, descricao)[0]

    @classmethod
    def _local_do_header(cls, html: str) -> str:
        texto = cls._campo_datablock(html, "Local") or cls._texto_do_header(html)
        if not texto:
            return ""
        alvo = normalize(texto)
        if alvo in ("remoto", "hibrido", "presencial", "nao informado"):
            return ""
        return texto
