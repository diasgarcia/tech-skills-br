"""Extracao das tecnologias/habilidades citadas em cada vaga.

As regras vivem em `scraper/rules/skills.yml` -- edite la, nao aqui.

Diferente do resto do projeto, aqui o texto passa por uma normalizacao propria
que PRESERVA "#" e "+": com a normalizacao padrao, "C#" viraria "c" e casaria
com qualquer "c" solto no texto.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from pathlib import Path

import yaml

from .config import RULES_DIR
from .models import Job

_WS_RE = re.compile(r"\s+")
_URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.IGNORECASE,
)
_KEEP_RE = re.compile(r"[^a-z0-9#+ ]+")
_BOUNDARY = r"[a-z0-9#+]"
_CASE_BOUNDARY = r"[A-Za-z0-9#+]"
_ROTULO_COLADO_RE = re.compile(
    r"(?<=[^\W_])(?=(?:Forma[cç][aã]o|Requisitos|Qualifica[cç][oõ]es|Responsabilidades|"
    r"Benef[ií]cios|Informa[cç][oõ]es adicionais|[Nn]o[cç][oõ]es (?:de|b[aá]sicas de)|"
    r"Conhecimentos?(?: (?:em|de|e )|(?=[A-ZÀ-ÖØ-Þ]))|Habilidades?(?=[A-ZÀ-ÖØ-Þ:])|"
    r"Profici[eê]ncia |Linguagens? |Diferenciais(?=[A-ZÀ-ÖØ-Þ:])|Desej[aá]vel(?=[A-ZÀ-ÖØ-Þ:])|"
    r"Suporte de|Plataformas? |"
    r"Ter (?:desenvolvido|experi[eê]ncia))(?=\b|[A-ZÀ-ÖØ-Þ]))"
)
_CURSOS_RE = (
    r"engenharia|ci[eê]ncias?|sistemas|tecnologia|inform[aá]tica|matem[aá]tica|estat[ií]stica|"
    r"el[eé]trica|eletrot[eé]cnica|eletr[oô]nica|mecatr[oô]nica|automa[cç][aã]o|"
    r"redes de computadores|an[aá]lise e desenvolvimento de sistemas|[aá]reas? correlatas?"
)
_FORMACAO_RE = re.compile(
    r"\b(?:forma[cç][aã]o(?:\s+acad[eê]mica)?\s*:\s*"
    r"|forma[cç][aã]o\s+(?=(?:" + _CURSOS_RE + r")\b)"
    r"|(?:ensino )?superior\s+(?:tecn[oó]logo|bacharelado)(?:\s+ou\s+(?:tecn[oó]logo|bacharelado))?"
    r"\s+(?=(?:" + _CURSOS_RE + r")\b)"
    r"|(?:ensino\s+)?superior(?:\s+(?:complet[oa]|em\s+andamento|ou|cursando))*\s+nos?\s+cursos?\s+de\s+"
    r"|cursos?\s+t[eé]cnicos?(?:\s+(?:complet[oa]s?|conclu[ií]d[oa]s?|em\s+andamento|ou))*\s+em\s+"
    r"|estudantes?\s+ou\s+formad[oa]s?\s+em\s+[aá]reas?\s+como\s*:?\s*"
    r"|ensino\s+m[eé]dio\s+t[eé]cnico\s+(?:completo\s+)?em\s+cursos?\s+de\s+"
    r"|(?:forma[cç][aã]o|gradua[cç][aã]o|(?:ensino\s+)?superior|bacharelado)\s+"
    r"(?:(?:acad[eê]mica|superior|t[eé]cnic[ao]|tecn[oó]log[ao]|complet[ao]|"
    r"conclu[ií]d[ao]|em andamento|ou|cursando)[\s()]+)*(?:em|na [aá]rea de)"
    r"(?!\s*:?\s*andamento\b)\s*:?\s*"
    r"|(?<!ou )cursando(?:[ \t]+ou[ \t]+ser[ \t]+rec[eé]m-formad[oa](?:\([oa]\))?[ \t]+em\b|"
    r"(?![ \t]+ou\b))[ \t]*:?[ \t]+"
    r"|(?:currently )?pursuing (?:a )?(?:ba|bs|ma|ms)(?:/(?:ba|bs|ma|ms))?"
    r"(?: or (?:ba|bs|ma|ms)(?:/(?:ba|bs|ma|ms))?)? in )"
    r"[^.!?;\r\n•]+(?:;\s*(?:" + _CURSOS_RE + r")\b[^.!?;\r\n•]*)*",
    re.IGNORECASE,
)
_FIM_FORMACAO_RE = re.compile(
    r"\b(?:conhecimentos?|experi[eê]ncia|viv[eê]ncia|dom[ií]nio|familiaridade|"
    r"habilidades?|no[cç][oõ]es|certifica[cç][oõ]es)"
    r"(?:\s+(?:b[aá]sic[ao]s?|avan[cç]ad[ao]s?|intermedi[aá]ri[ao]s?|"
    r"pr[eé]via|pr[aá]tica|t[eé]cnic[ao]s?|s[oó]lid[ao]s?|comprovad[ao]s?|"
    r"obrigat[oó]ri[ao]s?|desej[aá]ve(?:l|is)|espec[ií]fic[ao]s?|profissional))*"
    r"(?:\s*(?::|\b(?:em|de|com|no|na|nos|nas|e\s+ferramentas?|e\s+habilidades?|"
    r"pacote\s+office|excel|sql|python|windows|linux|android|ingl[eê]s|espanhol)\b)"
    r"|\s+(?:obrigat[oó]ri[ao]s?|desej[aá]ve(?:l|is)|espec[ií]fic[ao]s?|comprovad[ao]s?|pr[aá]tica|profissional)\b)"
    r"|\b(?:certificad[oa]s?\s+\w+|certifica[cç][aã]o\s+\w+|profici[eê]ncia\s+em\b|"
    r"linguagens?\s+de\s+programa[cç][aã]o\b|programa[cç][aã]o\s+em\b|"
    r"voc[eê]\s+se\s+destaca\b|diferenciais?\s*:?|desej[aá]vel\s*:|"
    r"foco\s+do\s+est[aá]gio\s*:|pacote\s+office\b|"
    r"ingl[eê]s\s*(?::|\b(?:b[aá]sico|intermedi[aá]rio|avan[cç]ado|fluente|t[eé]cnico)\b)|"
    r"espanhol\s*(?::|\b(?:b[aá]sico|intermedi[aá]rio|avan[cç]ado|fluente|t[eé]cnico)\b)|"
    r"boa\s+comunica[cç][aã]o\b|racioc[ií]nio\s+l[oó]gico\b|cnh\s+categoria\b|"
    r"ter\s+(?:profundo\s+)?conhecimento\b|"
    r"habilidades?\s*(?::|(?=[A-ZÀ-ÖØ-Þ])))",
    re.IGNORECASE,
)
_ENCERRAMENTO_CURSOS_RE = re.compile(
    r"\b(?:ou|e)\s+(?:(?:[aá]reas?|cursos?)\s+)?"
    r"(?:correlat[ao]s?|a\s*fins|relacionad[ao]s?|equivalentes?|pr[oó]xim[ao]s?|similares?)\b",
    re.IGNORECASE,
)

ARQUIVO_SECOES_DESCARTE = RULES_DIR / "secoes_descarte.yml"
ARQUIVO_CONTEXTOS_DESCARTE = RULES_DIR / "contextos_descarte.yml"


def _carregar_secoes_descarte() -> tuple[str, ...]:
    """Secoes de beneficios e termos que o extrator deve ignorar."""
    try:
        with open(ARQUIVO_SECOES_DESCARTE, encoding="utf-8") as fh:
            dados = yaml.safe_load(fh) or {}
    except OSError:
        return ()
    secoes = dados.get("secoes_descarte") or []
    return tuple(s.strip() for s in secoes if isinstance(s, str) and s.strip())


def _carregar_secoes_conteudo() -> tuple[str, ...]:
    """Titulos de secoes que retomam a leitura de requisitos e atividades."""
    try:
        with open(ARQUIVO_SECOES_DESCARTE, encoding="utf-8") as fh:
            dados = yaml.safe_load(fh) or {}
    except OSError:
        return ()
    secoes = dados.get("secoes_conteudo") or []
    return tuple(s.strip() for s in secoes if isinstance(s, str) and s.strip())


def _carregar_contextos_descarte() -> dict[str, list[re.Pattern]]:
    """Regex que removem mencoes a EMPRESA (nao a skill), por tecnologia.

    Ex.: "uma gigante brasileira de hardware e servicos" fala da empresa
    contratante; "hardware" ali nao e uma habilidade pedida.
    """
    try:
        with open(ARQUIVO_CONTEXTOS_DESCARTE, encoding="utf-8") as fh:
            dados = yaml.safe_load(fh) or {}
    except OSError:
        return {}
    regras = dados.get("descartar") or {}
    compiladas: dict[str, list[re.Pattern]] = {}
    for tecnologia, padroes in regras.items():
        lista = []
        for p in padroes or []:
            token = normalize_tech(p)
            if token:
                lista.append(re.compile(rf"(?<!{_BOUNDARY}){re.escape(token)}(?!{_BOUNDARY})"))
        if lista:
            compiladas[tecnologia] = lista
    return compiladas


def _carregar_exclusoes_alias(campo: str) -> dict[str, dict[str, tuple[str, ...]]]:
    """Carrega excecoes contextuais especificas de cada alias.

    Exemplo: o alias "node" de Node.js nao deve casar quando vier antes de
    "red", mas "node red" precisa continuar disponivel para Node-RED.
    """
    try:
        with open(ARQUIVO_CONTEXTOS_DESCARTE, encoding="utf-8") as fh:
            dados = yaml.safe_load(fh) or {}
    except OSError:
        return {}

    resultado: dict[str, dict[str, tuple[str, ...]]] = {}
    for tecnologia, aliases in (dados.get("aliases_contextuais") or {}).items():
        por_alias: dict[str, tuple[str, ...]] = {}
        for alias, configuracao in (aliases or {}).items():
            if not isinstance(configuracao, dict):
                continue
            alias_normalizado = normalize_tech(alias)
            termos = tuple(
                token
                for item in (configuracao.get(campo) or [])
                if (token := normalize_tech(item))
            )
            if alias_normalizado and termos:
                por_alias[alias_normalizado] = termos
        if por_alias:
            resultado[tecnologia] = por_alias
    return resultado


def normalize_tech(text: str | None) -> str:
    """Minusculas, sem acento, mantendo '#' e '+'. Pontuacao vira espaco."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = _KEEP_RE.sub(" ", text.lower())
    return _WS_RE.sub(" ", text).strip()


def _normalized_offsets(raw: str) -> list[int]:
    """Mapeia cada caractere normalizado para sua posicao no texto original.

    NFKD pode expandir caracteres e a compactacao de espacos muda os indices.
    O mapa permite aplicar os mesmos descartes sem perder a caixa dos aliases.
    """
    offsets: list[int] = []
    pending_space: int | None = None
    for index, original in enumerate(raw):
        decomposed = unicodedata.normalize("NFKD", original)
        characters = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
        for char in characters:
            if "a" <= char <= "z" or "0" <= char <= "9" or char in "#+":
                if pending_space is not None:
                    offsets.append(pending_space)
                    pending_space = None
                offsets.append(index)
            elif offsets and pending_space is None:
                pending_space = index
    return offsets


def _compile_alias(
    alias: str, suffixes: tuple[str, ...] = (), prefixes: tuple[str, ...] = (),
) -> re.Pattern:
    token = normalize_tech(alias)
    if not token:
        return re.compile(r"(?!x)x")
    suffix_guard = ""
    if suffixes:
        alternatives = "|".join(re.escape(suffix) for suffix in suffixes)
        suffix_guard = rf"(?!\s+(?:{alternatives})(?!{_BOUNDARY}))"
    prefix_guard = "".join(rf"(?<!\b{re.escape(prefix)} )" for prefix in prefixes)
    return re.compile(
        rf"(?<!{_BOUNDARY}){prefix_guard}{re.escape(token)}{suffix_guard}(?!{_BOUNDARY})"
    )


def _compile_case_alias(alias: str) -> re.Pattern:
    """Alias casado no texto original, preservando maiusculas/minusculas."""
    token = _WS_RE.sub(" ", alias).strip()
    if not token:
        return re.compile(r"(?!x)x")
    return re.compile(rf"(?<!{_CASE_BOUNDARY}){re.escape(token)}(?!{_CASE_BOUNDARY})")


class SkillExtractor:
    """Encontra tecnologias no texto da vaga, a partir de `skills.yml`."""

    def __init__(
        self,
        rules: dict,
        secoes_descarte: list[str] | None = None,
        secoes_conteudo: list[str] | None = None,
        contextos_descarte: dict[str, list[re.Pattern]] | None = None,
        exclusoes_sufixo_alias: dict[str, dict[str, tuple[str, ...]]] | None = None,
        exclusoes_prefixo_alias: dict[str, dict[str, tuple[str, ...]]] | None = None,
    ) -> None:
        self.skills: dict[str, list[re.Pattern]] = {}
        self.case_sensitive: dict[str, list[re.Pattern]] = {}
        self.groups: dict[str, str] = {}
        descarte = (
            tuple(s.strip() for s in secoes_descarte if s.strip())
            if secoes_descarte is not None
            else _carregar_secoes_descarte()
        )
        conteudo = (
            tuple(s.strip() for s in secoes_conteudo if s.strip())
            if secoes_conteudo is not None
            else _carregar_secoes_conteudo()
        )
        self.secoes_descarte = {normalize_tech(secao) for secao in descarte}
        titulos = self.secoes_descarte | {normalize_tech(secao) for secao in conteudo}
        alternativas = sorted(filter(None, titulos), key=lambda titulo: (-len(titulo), titulo))
        self._titulos_secao = re.compile("|".join(map(re.escape, alternativas))) if alternativas else None
        self.contextos_descarte = (
            contextos_descarte
            if contextos_descarte is not None
            else _carregar_contextos_descarte()
        )
        self.exclusoes_sufixo_alias = (
            exclusoes_sufixo_alias
            if exclusoes_sufixo_alias is not None
            else _carregar_exclusoes_alias("nao_seguido_por")
        )
        self.exclusoes_prefixo_alias = (
            exclusoes_prefixo_alias
            if exclusoes_prefixo_alias is not None
            else _carregar_exclusoes_alias("nao_precedido_por")
        )
        for group, entries in (rules or {}).items():
            for canonical, rule in (entries or {}).items():
                case_patterns = []
                if isinstance(rule, dict):
                    aliases = rule.get("aliases")
                    patterns = [
                        re.compile(rf"(?<!{_BOUNDARY})(?:{pattern})(?!{_BOUNDARY})")
                        for pattern in rule.get("padroes", ())
                    ]
                    case_patterns.extend(
                        re.compile(rf"(?<!{_CASE_BOUNDARY})(?:{pattern})(?!{_CASE_BOUNDARY})")
                        for pattern in rule.get("padroes_originais", ())
                    )
                else:
                    aliases = rule
                    patterns = []
                exclusoes_canonicas = self.exclusoes_sufixo_alias.get(canonical, {})
                prefixos_canonicos = self.exclusoes_prefixo_alias.get(canonical, {})
                for a in (aliases or [canonical]):
                    case_only = a.startswith("~")
                    if case_only:
                        a = a[1:]
                    suffixes = exclusoes_canonicas.get(normalize_tech(a), ())
                    prefixes = prefixos_canonicos.get(normalize_tech(a), ())
                    if any(c.isupper() for c in a):
                        # Alias com maiuscula casa no texto original preservando
                        # caixa ("Go" != "go" != "GO"). A nao ser que o alias
                        # comece com "~" (so caixa exata), mantem tambem o
                        # casamento normal, insensivel a caixa (ex.: "pfSense").
                        case_patterns.append(_compile_case_alias(a))
                        if not case_only:
                            patterns.append(_compile_alias(a, suffixes, prefixes))
                    else:
                        patterns.append(_compile_alias(a, suffixes, prefixes))
                self.skills[canonical] = patterns
                self.case_sensitive[canonical] = case_patterns
                self.groups[canonical] = group

    @classmethod
    def from_file(cls, path: Path | None = None) -> SkillExtractor:
        path = path or (RULES_DIR / "skills.yml")
        with open(path, encoding="utf-8") as fh:
            return cls(yaml.safe_load(fh) or {})

    @staticmethod
    def _e_titulo_de_secao(raw: str, inicio: int, fim: int) -> bool:
        """Distingue cabecalho de uma palavra no meio de uma frase."""
        antes = raw[:inicio].rstrip(" \t")
        depois = raw[fim:].lstrip(" \t")
        inicio_de_linha = not antes or antes.endswith(("\n", "\r"))
        rotulo = raw[inicio:fim]
        titulo = rotulo[:1].isupper()
        # Aceita cabecalhos colados pelo HTML, mas nao substrings de palavras.
        if (inicio and raw[inicio - 1].isalnum() and not titulo) or (
            fim < len(raw) and raw[fim].isalnum() and not raw[fim].isupper()
        ):
            return False
        delimitado = depois.startswith((":", "?", "\n", "\r", "|", "-", "–"))
        # Os portais frequentemente achatam o HTML: "Benefícios Vale transporte".
        proxima_letra = re.search(r"[^\W\d_]", depois)
        proximo_titulo = bool(proxima_letra and proxima_letra[0].isupper())
        titulo_composto = titulo and len(rotulo.split()) > 1
        return inicio_de_linha or delimitado or (titulo and proximo_titulo) or titulo_composto

    def _textos_permitidos(self, raw: str) -> tuple[str, str]:
        """Aplica os mesmos trechos de descarte nas duas formas do texto."""
        normalized = normalize_tech(raw)
        excluded: list[tuple[int, int]] = []
        sections = list(self._titulos_secao.finditer(normalized)) if self._titulos_secao else []
        education = list(_FORMACAO_RE.finditer(raw))
        offsets = _normalized_offsets(raw) if sections or education else None
        if offsets is not None:
            discard_start = None
            section_starts = []
            for section in sections:
                position = offsets[section.start()]
                if not self._e_titulo_de_secao(raw, position, offsets[section.end() - 1] + 1):
                    continue
                section_starts.append(section.start())
                if discard_start is not None:
                    excluded.append((discard_start, section.start()))
                discard_start = section.start() if section[0] in self.secoes_descarte else None
            if discard_start is not None:
                excluded.append((discard_start, len(normalized)))

            for mention in education:
                start = bisect_left(offsets, mention.start())
                end = bisect_left(offsets, mention.end())
                next_section = bisect_left(section_starts, start + 1)
                if next_section < len(section_starts):
                    end = min(end, section_starts[next_section])
                closing = _ENCERRAMENTO_CURSOS_RE.search(mention[0])
                if closing:
                    end = min(end, bisect_left(offsets, mention.start() + closing.end()))
                technical = _FIM_FORMACAO_RE.search(mention[0])
                if technical:
                    end = min(end, bisect_left(offsets, mention.start() + technical.start()))
                excluded.append((start, end))

        for padroes in self.contextos_descarte.values():
            for padrao in padroes:
                excluded.extend(match.span() for match in padrao.finditer(normalized))
        if not excluded:
            return raw, normalized
        if offsets is None:
            offsets = _normalized_offsets(raw)
        raw_chars = list(raw)
        normalized_chars = list(normalized)
        for start, end in excluded:
            if start == end:
                continue
            normalized_chars[start:end] = " " * (end - start)
            raw_start, raw_end = offsets[start], offsets[end - 1] + 1
            raw_chars[raw_start:raw_end] = " " * (raw_end - raw_start)
        return "".join(raw_chars), "".join(normalized_chars)

    def extract(self, *texts: str) -> list[str]:
        """Tecnologias citadas nos textos, sem repetir, em ordem alfabetica."""
        raw = _URL_RE.sub(" ", "\n".join(t for t in texts if t))
        raw = _ROTULO_COLADO_RE.sub(" ", raw)
        raw, haystack = self._textos_permitidos(raw)
        if not haystack.strip():
            return []
        found = [
            name
            for name, patterns in self.skills.items()
            if any(p.search(haystack) for p in patterns)
            or any(p.search(raw) for p in self.case_sensitive.get(name, ()))
        ]
        return sorted(found)


@lru_cache(maxsize=1)
def default_extractor() -> SkillExtractor:
    return SkillExtractor.from_file()


def attach_skills(jobs: list[Job], extractor: SkillExtractor | None = None) -> list[Job]:
    """Preenche `job.skills`. Deve rodar ANTES da exportacao, que trunca a descricao."""
    extractor = extractor or default_extractor()
    for job in jobs:
        job.skills = extractor.extract(job.title, job.description)
    return jobs


def skills_by_area(jobs: list[Job], top_n: int = 8) -> dict[str, list[tuple[str, int]]]:
    """Top-N tecnologias por area: {area: [(tecnologia, n_vagas), ...]}."""
    counters: dict[str, Counter] = {}
    for job in jobs:
        counters.setdefault(job.area, Counter()).update(job.skills)
    return {
        area: counter.most_common(top_n)
        for area, counter in counters.items()
        if counter
    }


def jobs_with_skills_by_area(jobs: list[Job]) -> dict[str, int]:
    """Quantas vagas de cada area possuem ao menos uma skill identificada.

    Base dos percentuais condicionais do ranking. Ausencia de match nao
    prova ausencia de requisito: pode haver texto incompleto ou termo
    desconhecido pelo vocabulario. Nao equivale ao total de anuncios da area.
    """
    base: dict[str, int] = {}
    for job in jobs:
        if job.skills:
            base[job.area] = base.get(job.area, 0) + 1
    return base


def overall_skill_counts(jobs: list[Job], top_n: int = 20) -> list[tuple[str, int]]:
    counter: Counter = Counter()
    for job in jobs:
        counter.update(job.skills)
    return counter.most_common(top_n)
