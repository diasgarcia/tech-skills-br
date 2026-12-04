"""Estruturas de dados compartilhadas entre coleta, classificacao e exportacao."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any

from .text import _WS_RE, normalize, strip_html
from .workplace import (
    HIBRIDO,
    NAO_INFORMADO,
    PRESENCIAL,
    REMOTO,
    WORKPLACE_ORDER,
    infer_linkedin_workplace,
    infer_workplace,
    normalize_workplace,
)

__all__ = [
    "HIBRIDO",
    "Job",
    "NAO_INFORMADO",
    "PRESENCIAL",
    "REMOTO",
    "SourceStats",
    "WORKPLACE_ORDER",
    "infer_linkedin_workplace",
    "infer_workplace",
    "normalize",
    "normalize_location",
    "normalize_workplace",
    "strip_html",
]

_NEARBY_CITIES_NOTICE_RE = re.compile(
    r"^(?P<place>.+?)\s+a empresa aceita candidaturas de .+?"
    r"\s+e cidades pr[oó]ximas\.?$",
    re.IGNORECASE,
)
_NATIONAL_CANDIDACY_NOTICE_RE = re.compile(
    r"\s+a empresa aceita candidaturas de qualquer cidade do brasil\.?$",
    re.IGNORECASE,
)
_LOCATION_COUNTRY_RE = re.compile(r"\s*[,/]\s*(?:brasil|brazil|br)$", re.IGNORECASE)
_LOCATION_REGION_RE = re.compile(r"\s+e regi[aã]o$", re.IGNORECASE)
_LOCATION_STATE_RE = re.compile(r"^(.+?)\s*[,/–-]\s*([^,/–-]+)$")
_STATE_UFS = {
    "acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM",
    "bahia": "BA", "ceara": "CE", "distrito federal": "DF",
    "espirito santo": "ES", "goias": "GO", "maranhao": "MA",
    "mato grosso": "MT", "mato grosso do sul": "MS", "minas gerais": "MG",
    "para": "PA", "paraiba": "PB", "parana": "PR", "pernambuco": "PE",
    "piaui": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
    "rio grande do sul": "RS", "rondonia": "RO", "roraima": "RR",
    "santa catarina": "SC", "sao paulo": "SP", "sergipe": "SE", "tocantins": "TO",
}


def normalize_location(text: str | None) -> str:
    """Padroniza cidade/UF e abrangencia, sem inferir estados pela cidade."""
    location = _WS_RE.sub(" ", (text or "")).strip()
    location = _NATIONAL_CANDIDACY_NOTICE_RE.sub("", location)
    nearby = _NEARBY_CITIES_NOTICE_RE.match(location)
    if nearby:
        location = f"{nearby.group('place')} e Região"

    regional = bool(_LOCATION_REGION_RE.search(location))
    location = _LOCATION_REGION_RE.sub("", location)
    has_country = bool(_LOCATION_COUNTRY_RE.search(location))
    location = _LOCATION_COUNTRY_RE.sub("", location).strip()
    normalized = normalize(location)
    if normalized in {"brasil", "brazil", "br", "nacional", "todo brasil", "todo o brasil"}:
        location = "Brasil"
    elif re.fullmatch(
        r"(?:100 |totalmente )?(?:remot[oa]|remote|home office)(?: 100)?"
        r"(?: (?:remot[oa]|remote|home office))*", normalized,
    ):
        location = "Remoto"
    else:
        state = _LOCATION_STATE_RE.match(location)
        if state:
            city, raw_state = state.groups()
            uf = _STATE_UFS.get(normalize(raw_state), raw_state.upper())
            if uf in _STATE_UFS.values():
                location = f"{city.strip()}, {uf}"
            elif has_country:
                location += ", Brasil"
        elif location.upper() in _STATE_UFS.values():
            location = location.upper()
        elif has_country:
            location += ", Brasil"

    return location + (" e Região" if regional else "")


@dataclass
class Job:
    """Uma vaga normalizada, independente do portal de origem."""

    source: str
    external_id: str
    title: str
    company: str = ""
    url: str = ""
    description: str = ""
    location: str = ""
    workplace_type: str = ""
    workplace_declared: bool = False
    published_date: str = ""
    search_term: str = ""
    area: str = ""
    area_score: float = 0.0
    area_matches: str = ""
    seniority: str = ""
    skills: list[str] = field(default_factory=list)
    regiao: str = ""
    polo: str = ""

    def __post_init__(self) -> None:
        self.title = _WS_RE.sub(" ", (self.title or "")).strip()
        self.company = _WS_RE.sub(" ", (self.company or "")).strip()
        self.description = strip_html(self.description)
        self.location = normalize_location(self.location)

    @property
    def source_key(self) -> str:
        """Identidade exata dentro de um portal."""
        return f"{self.source}:{self.external_id}"

    def searchable_text(self) -> str:
        return normalize(f"{self.title} {self.description}")

    def to_row(self, description_chars: int | None = None) -> dict[str, Any]:
        row = asdict(self)
        if description_chars is not None:
            row["description"] = self.description[:description_chars]
        row["skills"] = ", ".join(self.skills)
        return row


@dataclass
class SourceStats:
    """Contadores por portal, para o relatorio final."""

    source: str
    requests_made: int = 0
    raw_jobs: int = 0
    errors: list[str] = field(default_factory=list)
    collection_profile: str | None = None
    unfetched_terms: list[str] = field(default_factory=list)
