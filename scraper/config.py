"""Configuracao central do projeto.

Tudo que voce provavelmente vai querer ajustar (termos de busca, delays, caminhos)
esta neste arquivo ou nos YAMLs em `scraper/rules/`.
"""

from __future__ import annotations

import os
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = Path(__file__).resolve().parent / "rules"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"


def _load_dotenv(env_path: Path | None = None) -> None:
    """Carrega variaveis de .env sem depender obrigatoriamente de python-dotenv."""
    path = env_path or (PROJECT_ROOT / ".env")
    if not path.is_file():
        return
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(path)
    except ImportError:
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip()
                    if (v.startswith('"') and v.endswith('"')) or (
                        v.startswith("'") and v.endswith("'")
                    ):
                        v = v[1:-1]
                    os.environ.setdefault(k, v)
        except OSError:
            pass


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)




@lru_cache(maxsize=1)
def _collector_rules() -> dict:
    with open(RULES_DIR / "coletores.yml", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_search_terms() -> list[str]:
    """Termos de busca do projeto, declarados em coletores.yml."""
    dados = _collector_rules()
    termos = dados.get("termos") or []
    return [str(t).strip() for t in termos if str(t).strip()]


def load_source_term_exclusions(source: str) -> set[str]:
    """Termos omitidos apenas na fonte indicada."""
    termos = (_collector_rules().get(source) or {}).get("termos_excluidos") or []
    return {str(term).strip() for term in termos if str(term).strip()}


def load_linkedin_or_groups() -> list[dict[str, object]]:
    """Grupos booleanos OR declarados para o LinkedIn em coletores.yml."""
    raw_groups = (_collector_rules().get("linkedin") or {}).get("grupos_or") or []
    groups: list[dict[str, object]] = []
    for entry in raw_groups:
        if not isinstance(entry, dict):
            continue
        consulta = str(entry.get("consulta") or "").strip()
        termos = [
            str(term).strip()
            for term in (entry.get("termos") or [])
            if str(term).strip()
        ]
        if consulta and len(termos) >= 2:
            groups.append({"consulta": consulta, "termos": termos})
    return groups


def expand_linkedin_terms(
    terms: list[str],
    *,
    excluded: set[str] | None = None,
    groups: list[dict[str, object]] | None = None,
    term_match_rules: dict[str, list[str]] | None = None,
) -> tuple[list[str], dict[str, list[str]]]:
    """Aplica exclusoes e colapsa grupos OR do LinkedIn preservando a ordem.

    Um grupo OR so substitui seus membros quando pelo menos 2 termos dele
    estao presentes na lista pedida (preservando buscas pontuais via `--terms`).
    Quando todos os membros colapsados exigem sinais de validacao, a consulta
    combinada herda a uniao desses sinais.
    """
    excluded = excluded if excluded is not None else load_source_term_exclusions("linkedin")
    groups = groups if groups is not None else load_linkedin_or_groups()
    match_rules = term_match_rules if term_match_rules is not None else {}

    filtered = [term for term in terms if term not in excluded]
    present = set(filtered)

    member_to_group: dict[str, dict[str, object]] = {}
    active_members_by_query: dict[str, list[str]] = {}
    for group in groups:
        consulta = str(group["consulta"])
        members = [str(t) for t in group["termos"] if str(t) in present]
        if len(members) >= 2:
            active_members_by_query[consulta] = members
            for member in members:
                member_to_group[member] = group

    effective: list[str] = []
    emitted_queries: set[str] = set()
    extra_match_rules: dict[str, list[str]] = {}

    for term in filtered:
        group = member_to_group.get(term)
        if group is None:
            effective.append(term)
            continue
        consulta = str(group["consulta"])
        if consulta in emitted_queries:
            continue
        emitted_queries.add(consulta)
        effective.append(consulta)
        members = active_members_by_query[consulta]
        if all(match_rules.get(member) for member in members):
            merged: list[str] = []
            seen_signals: set[str] = set()
            for member in members:
                for signal in match_rules[member]:
                    if signal not in seen_signals:
                        seen_signals.add(signal)
                        merged.append(signal)
            extra_match_rules[consulta] = merged

    return effective, extra_match_rules


def load_term_match_rules() -> dict[str, list[str]]:
    """Sinais exigidos nos resultados de buscas textuais muito especificas."""
    dados = _collector_rules()

    regras = dados.get("validacao_de_termos") or {}
    return {
        str(termo).strip(): [
            str(sinal).strip() for sinal in sinais or [] if str(sinal).strip()
        ]
        for termo, sinais in regras.items()
        if str(termo).strip()
    }


def load_advertiser_exclusions() -> dict[str, str]:
    """Anunciantes excluidos somente quando a fonte propria esta na rodada."""
    regras = _collector_rules().get("anunciantes_intermediarios") or {}
    return {str(empresa).strip(): str(fonte).strip() for empresa, fonte in regras.items()}


def load_jobbol_searches() -> dict[str, dict[str, str]]:
    """Buscas nativas que cobrem TI e as categorias separadas de entrada."""
    return (_collector_rules().get("jobbol") or {}).get("buscas") or {}


def load_gupy_queries() -> list[str]:
    """Consultas amplas de TI usadas pela Gupy na rodada padrao."""
    consultas = (_collector_rules().get("gupy") or {}).get("consultas") or []
    return [str(q).strip() for q in consultas if str(q).strip()]


@lru_cache(maxsize=1)
def load_workplace_overrides() -> dict[tuple[str, str], str]:
    """Carrega modalidades conferidas no campo oficial do portal."""
    with open(RULES_DIR / "workplace_overrides.yml", encoding="utf-8") as fh:
        dados = yaml.safe_load(fh) or {}

    return {
        (str(source).strip().lower(), str(external_id).strip()): str(workplace).strip()
        for source, jobs in dados.items()
        for external_id, workplace in (jobs or {}).items()
        if str(source).strip() and str(external_id).strip() and str(workplace).strip()
    }


def workplace_override(source: str, external_id: str) -> str:
    return load_workplace_overrides().get(
        ((source or "").strip().lower(), (external_id or "").strip()),
        "",
    )


# Matriz de delays da rodada padrao (wiki "Limites e Bloqueios").
# LinkedIn 2.0s (com tolerancia a 429 intermitente por pagina/termo),
# InfoJobs 2.0s (bloqueio suave), Vagas.com 2.0s (Cloudflare),
# Solides 2.0s e as demais 1.0s-1.5s.
DELAYS_PADRAO: dict[str, float] = {
    "linkedin": 2.0,
    "infojobs": 2.0,
    "vagas": 2.0,
    "solides": 2.0,
    "gupy": 1.0,
    "trampos": 1.0,
    "geekhunter": 1.0,
    "abler": 1.0,
    "recrutei": 1.0,
    "jobbol": 1.5,
}



@dataclass
class Settings:
    """Parametros de execucao. Sobrescritos pela CLI em `main.py`."""

    search_terms: list[str] = field(default_factory=load_search_terms)
    term_match_rules: dict[str, list[str]] = field(default_factory=load_term_match_rules)
    advertiser_exclusions: dict[str, str] = field(default_factory=load_advertiser_exclusions)
    sources: list[str] = field(default_factory=lambda: default_sources())

    output_dir: Path = DEFAULT_OUTPUT_DIR

    delay_seconds: float = 1.0
    timeout_seconds: float = 30.0
    max_retries: int = 3
    backoff_factor: float = 1.5
    # Cooldown isolado por fonte ao receber HTTP 429: espera 5 minutos ate
    # 2 vezes por sessao; na terceira ocorrencia encerra apenas aquela fonte.
    rate_limit_cooldown_seconds: float = 300.0
    max_rate_limit_pauses: int = 2
    user_agent: str = USER_AGENT

    # Delay por fonte: sobrescreve o delay padrao para a fonte indicada.
    # A matriz e o padrao da rodada (ver a wiki "Limites e Bloqueios"):
    # LinkedIn 2.0s (tolerante a 429 intermitente), InfoJobs e Vagas.com 2.0s
    # (bloqueio suave e Cloudflare), Solides 2.0s e as demais 1.0s-1.5s.
    # Os flags da CLI sobrescrevem por cima quando usados.
    source_delays: dict[str, float] = field(
        default_factory=lambda: dict(DELAYS_PADRAO)
    )

    # Coleta paralela entre fontes: cada fonte roda em thread propria
    # com sessao propria; o delay vale por dominio. Padrao da rodada.
    parallel_sources: bool = True
    quality_gate: bool = False

    page_size: int = 100  # a API da Gupy rejeita limit > 100 (HTTP 400)
    start_page: int = 1
    max_pages_per_term: int = 15

    # Abler: janela de recencia do sitemap (lastmod). Padrao 1 = ultimas
    # 24h (rodada diaria); a coleta completa usa um valor grande via
    # --abler-days. O corte de 2026 (data minima do projeto) vale sempre.
    abler_days_back: int = 1

    # Recrutei: janela de recencia do sitemap (padrao 24h na rodada
    # diaria). A coleta completa usa --recrutei-full (paginacao SSR da
    # listagem, que expoe todas as vagas ativas; o sitemap cobre so as
    # ~1.000 mais recentes).
    recrutei_days_back: int = 1
    recrutei_full: bool = False

    # Jobbol: a listagem nao tem filtro de dias verificado. O coletor aplica
    # este recorte antes de buscar os detalhes, sem parar em anuncios antigos
    # promovidos. Um valor maior permite uma carga inicial do historico ativo.
    jobbol_days_back: int = 3

    only_junior: bool = True

    # Se False, o pipeline nao busca descricoes do LinkedIn durante a coleta.
    # Util no fluxo agendado, onde o enriquecimento roda depois da importacao
    # (so para vagas pendentes, via scripts/enrich_descriptions.py).
    enrich_linkedin: bool = True

    # Planejamento incremental do LinkedIn (preenchido via --state-db).
    # Padrao: janela de 24h, sem IDs conhecidos e sem reordenacao de termos.
    linkedin_window_seconds: int = 86400
    linkedin_known_ids: frozenset[str] = field(default_factory=frozenset)
    linkedin_priority_terms: tuple[str, ...] = ()
    linkedin_known_pages_stop: int = 2
    linkedin_max_consecutive_429: int = 5

    def __post_init__(self) -> None:
        for name in ("page_size", "start_page", "max_pages_per_term", "abler_days_back", "recrutei_days_back",
                     "jobbol_days_back", "linkedin_window_seconds", "linkedin_max_consecutive_429"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} deve ser maior que zero.")
        if self.linkedin_known_pages_stop < 0:
            raise ValueError("linkedin_known_pages_stop nao pode ser negativo.")
        if self.page_size > 100:
            raise ValueError("page_size deve ser no maximo 100.")
        for name in ("delay_seconds", "timeout_seconds", "backoff_factor", "rate_limit_cooldown_seconds"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0 or (name == "timeout_seconds" and value == 0):
                raise ValueError(f"{name} possui valor invalido.")
        if self.max_retries < 0:
            raise ValueError("max_retries nao pode ser negativo.")
        if self.max_rate_limit_pauses < 0:
            raise ValueError("max_rate_limit_pauses nao pode ser negativo.")
        if any(not math.isfinite(delay) or delay < 0 for delay in self.source_delays.values()):
            raise ValueError("O atraso por fonte deve ser um numero finito nao negativo.")

    def ensure_output_dir(self) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        return self.output_dir


def default_sources() -> list[str]:
    from scraper.sources import DEFAULT_SOURCES

    return list(DEFAULT_SOURCES)

