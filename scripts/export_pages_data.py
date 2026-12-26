"""Exporta os dados consolidados do banco SQLite para a pasta `site/public/api/`.

Gera os endpoints estaticos JSON compactos que alimentam o site e funcionam como API publica:
  - `site/public/api/resumo.json`          -> Metadados gerais, KPIs e distribuicoes
  - `site/public/api/vagas.json`           -> Lista consolidada de todas as vagas
  - `site/public/api/vagas-recentes.json`  -> Anuncios publicados nos ultimos 30 dias
  - `site/public/api/areas.json`           -> Ranking das areas tecnicas (com slug e endpoint)
  - `site/public/api/tecnologias.json`     -> Ranking de tecnologias citadas nos anuncios
  - `site/public/api/fontes/{index,<slug>}.json`       -> Indice e vagas por portal
  - `site/public/api/areas/{index,<slug>}.json`        -> Indice e vagas por area tecnica
  - `site/public/api/modalidades/{index,<slug>}.json`  -> Indice e vagas por modalidade
  - `site/public/api/senioridades/{index,<slug>}.json` -> Indice e vagas por senioridade
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import re
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from storage.database import read_connection
from scraper.models import normalize_location
from scraper.text import normalize

PAGES_API_DIR = ROOT_DIR / "site" / "public" / "api"
API_SUBDIRS = ("fontes", "areas", "modalidades", "senioridades")
PERFIS_VALIDOS = ("completo", "hibrido")
_SLUG_SEP_RE = re.compile(r"[^a-z0-9]+")

logger = logging.getLogger(__name__)


def slugify(value: str | None) -> str:
    """Converte um rotulo para slug ASCII estavel (sem acentos nem espacos)."""
    slug = _SLUG_SEP_RE.sub("-", normalize(value or "")).strip("-")
    return slug or "nao-informado"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))


def _write_grouped_endpoints(
    out_dir: Path,
    folder: str,
    index_items: list[dict],
    jobs_by_slug: dict[str, list[dict]],
) -> Path:
    sub_dir = out_dir / folder
    sub_dir.mkdir(parents=True, exist_ok=True)
    for stale in sub_dir.glob("*.json"):
        stale.unlink()

    index_path = sub_dir / "index.json"
    _write_json(index_path, index_items)
    for item in index_items:
        slug = item["slug"]
        _write_json(sub_dir / f"{slug}.json", jobs_by_slug.get(slug, []))
    return index_path


def percentual(quantidade: int, base: int) -> float:
    """Protege a divisão sem alterar a quantidade publicada."""
    return round(100.0 * quantidade / base, 1) if base else 0.0


def _parse_iso_date(raw: str | date | None) -> date | None:
    if not raw:
        return None
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _parse_utc_timestamp(raw: str | None) -> datetime | None:
    if not raw:
        return None
    ts = datetime.fromisoformat(str(raw))
    return ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)


def _has_healthy_source(fontes_json: str | None) -> bool:
    if not fontes_json:
        return False
    try:
        fontes = json.loads(fontes_json)
    except (TypeError, ValueError):
        return False
    if not isinstance(fontes, list):
        return False
    return any(
        isinstance(item, dict)
        and not item.get("errors")
        and int(item.get("raw_jobs") or 0) > 0
        for item in fontes
    )


def _resolve_site_freshness(
    conn, gerado_em: datetime
) -> tuple[str | None, str | None, str, bool]:
    has_execucoes = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'coleta_execucoes'"
    ).fetchone()
    if not has_execucoes:
        return None, None, "sem_historico", False

    rows = conn.execute(
        """
        SELECT coletada_em, escopo_completo, vagas_brutas, fontes_json
        FROM coleta_execucoes
        WHERE status IN ('ok', 'warning')
        ORDER BY coletada_em DESC
        LIMIT 50
        """
    ).fetchall()

    ultima_coleta_dt: datetime | None = None
    ultima_completa_dt: datetime | None = None
    coleta_parcial = False

    for raw_ts, escopo_completo, vagas_brutas, fontes_json in rows:
        ts = _parse_utc_timestamp(raw_ts)
        if ts is None:
            continue
        is_complete = bool(escopo_completo)
        if is_complete and ultima_completa_dt is None:
            ultima_completa_dt = ts
        if ultima_coleta_dt is None and (
            is_complete
            or (int(vagas_brutas or 0) > 0 and _has_healthy_source(fontes_json))
        ):
            ultima_coleta_dt = ts
            coleta_parcial = not is_complete
        if ultima_coleta_dt is not None and ultima_completa_dt is not None:
            break

    if ultima_coleta_dt is None:
        return None, None, "sem_historico", False

    horas = (gerado_em - ultima_coleta_dt).total_seconds() / 3600
    estado_frescor = "em_dia" if horas <= 24 else "atrasado"
    return (
        ultima_coleta_dt.isoformat(),
        ultima_completa_dt.isoformat() if ultima_completa_dt is not None else None,
        estado_frescor,
        coleta_parcial,
    )


def export_all_pages_data(
    output_dir: Path | None = None,
    db_path: str | Path | None = None,
    *,
    generated_at: datetime | None = None,
    perfil: str = "completo",
) -> dict[str, Path]:
    """Exporta os endpoints; a data de atualização é a geração em UTC.

    Perfis suportados:
      - ``completo`` (padrão): gera todos os JSONs estáticos e recortes por pasta.
      - ``hibrido``: gera apenas ``resumo.json``, ``areas.json``, ``tecnologias.json``
        e ``vagas-recentes.json`` (contingência), deixando listagem/filtros para ``/api/v2/*``.

    O período refere-se exclusivamente às datas de publicação dos anúncios.
    Não é inferida uma data de coleta a partir desses campos.
    """
    if perfil not in PERFIS_VALIDOS:
        raise ValueError(f"Perfil inválido '{perfil}'. Use um de: {', '.join(PERFIS_VALIDOS)}.")

    is_hibrido = perfil == "hibrido"
    out_dir = output_dir or PAGES_API_DIR
    gerado_em = generated_at or datetime.now(UTC)
    if gerado_em.tzinfo is None:
        raise ValueError("generated_at deve incluir o fuso horário")
    gerado_em = gerado_em.astimezone(UTC)
    hoje = gerado_em.astimezone(timezone(timedelta(hours=-3))).date()
    inicio_recentes = hoje - timedelta(days=29)

    out_dir.mkdir(parents=True, exist_ok=True)

    with read_connection(db_path) as conn:
        total_vagas = conn.execute("SELECT COUNT(id) FROM vagas").fetchone()[0] or 0

        if total_vagas == 0:
            logger.warning("Nenhuma vaga encontrada no banco para exportar.")

        (
            ultima_coleta,
            ultima_coleta_completa,
            estado_frescor,
            coleta_parcial,
        ) = _resolve_site_freshness(conn, gerado_em)

        total_empresas = conn.execute(
            "SELECT COUNT(DISTINCT company) FROM vagas WHERE company IS NOT NULL"
        ).fetchone()[0] or 0

        min_raw, max_raw = conn.execute(
            "SELECT MIN(published_date), MAX(published_date) FROM vagas WHERE published_date IS NOT NULL"
        ).fetchone()
        data_min = _parse_iso_date(min_raw)
        data_max = _parse_iso_date(max_raw)

        area_rows = conn.execute(
            "SELECT area, COUNT(id) AS total FROM vagas GROUP BY area ORDER BY total DESC"
        ).fetchall()
        areas_payload = [
            {
                "area": a,
                "slug": slugify(a),
                "vagas": c,
                "percentual": percentual(c, total_vagas),
                "endpoint": (
                    f"/api/v2/vagas?area={slugify(a)}"
                    if is_hibrido
                    else f"/api/areas/{slugify(a)}.json"
                ),
            }
            for a, c in area_rows
        ]

        # Todo o vocabulario, inclusive tecnologias sem nenhuma mencao.
        tech_rows = conn.execute(
            """
            SELECT t.nome, t.grupo, COUNT(vt.vaga_id) AS total_vagas
            FROM tecnologias t
            LEFT JOIN vaga_tecnologia vt ON t.id = vt.tecnologia_id
            GROUP BY t.id, t.nome, t.grupo
            ORDER BY total_vagas DESC, t.nome ASC
            """
        ).fetchall()

        vagas_com_tech = conn.execute(
            "SELECT COUNT(DISTINCT vaga_id) FROM vaga_tecnologia"
        ).fetchone()[0] or 0

        tecnologias_payload = [
            {
                "posicao": idx + 1,
                "nome": nome,
                "grupo": grupo,
                "vagas": c,
                "percentual_total": percentual(c, total_vagas),
                "percentual_base_tech": percentual(c, vagas_com_tech),
            }
            for idx, (nome, grupo, c) in enumerate(tech_rows)
        ]

        workplace_rows = conn.execute(
            "SELECT COALESCE(NULLIF(TRIM(workplace_type), ''), 'Não informado') AS modalidade, "
            "COUNT(id) AS total FROM vagas GROUP BY modalidade ORDER BY total DESC, modalidade ASC"
        ).fetchall()
        modalidades = [
            {
                "modalidade": m,
                "slug": slugify(m),
                "vagas": c,
                "percentual": percentual(c, total_vagas),
                "endpoint": (
                    f"/api/v2/vagas?modalidade={slugify(m)}"
                    if is_hibrido
                    else f"/api/modalidades/{slugify(m)}.json"
                ),
            }
            for m, c in workplace_rows
        ]

        source_rows = conn.execute(
            "SELECT COALESCE(NULLIF(TRIM(source), ''), 'Não informado') AS fonte, "
            "COUNT(id) AS total FROM vagas GROUP BY fonte ORDER BY total DESC, fonte ASC"
        ).fetchall()
        fontes = [
            {
                "fonte": f,
                "slug": slugify(f),
                "vagas": c,
                "percentual": percentual(c, total_vagas),
                "endpoint": (
                    f"/api/v2/vagas?fonte={slugify(f)}"
                    if is_hibrido
                    else f"/api/fontes/{slugify(f)}.json"
                ),
            }
            for f, c in source_rows
        ]

        seniority_rows = conn.execute(
            "SELECT COALESCE(NULLIF(TRIM(seniority), ''), 'Não informado') AS senioridade, "
            "COUNT(id) AS total FROM vagas GROUP BY senioridade ORDER BY total DESC, senioridade ASC"
        ).fetchall()
        senioridades = [
            {
                "senioridade": s,
                "slug": slugify(s),
                "vagas": c,
                "percentual": percentual(c, total_vagas),
                "endpoint": (
                    f"/api/v2/vagas?senioridade={slugify(s)}"
                    if is_hibrido
                    else f"/api/senioridades/{slugify(s)}.json"
                ),
            }
            for s, c in seniority_rows
        ]

        regiao_rows = conn.execute(
            "SELECT regiao, COUNT(id) AS total FROM vagas "
            "GROUP BY regiao ORDER BY total DESC"
        ).fetchall()
        regioes = [
            {"regiao": r or "Não informado", "vagas": c, "percentual": percentual(c, total_vagas)}
            for r, c in regiao_rows
        ]

        polo_rows = conn.execute(
            "SELECT polo, COUNT(id) AS total FROM vagas "
            "GROUP BY polo ORDER BY total DESC LIMIT 15"
        ).fetchall()
        polos = [
            {"polo": p or "Não informado", "vagas": c, "percentual": percentual(c, total_vagas)}
            for p, c in polo_rows
        ]

        skills_by_area = {}
        presenca_por_skill = {}
        for area_info in areas_payload:
            area_name = area_info["area"]
            area_tech_rows = conn.execute(
                """
                SELECT t.nome, t.grupo, COUNT(v.id) AS vagas
                FROM tecnologias t
                JOIN vaga_tecnologia vt ON t.id = vt.tecnologia_id
                JOIN vagas v ON v.id = vt.vaga_id
                WHERE v.area = ?
                GROUP BY t.id, t.nome, t.grupo
                ORDER BY vagas DESC
                """,
                (area_name,),
            ).fetchall()

            area_base_tech = conn.execute(
                """
                SELECT COUNT(DISTINCT v.id)
                FROM vagas v
                JOIN vaga_tecnologia vt ON v.id = vt.vaga_id
                WHERE v.area = ?
                """,
                (area_name,),
            ).fetchone()[0] or 0

            for nome, _, quantidade in area_tech_rows:
                presenca = presenca_por_skill.setdefault(
                    nome, {"nome": nome, "areas": 0, "media_percentual": 0.0}
                )
                presenca["areas"] += 1
                presenca["media_percentual"] += (
                    100.0 * quantidade / area_info["vagas"] / len(areas_payload)
                )

            skills_by_area[area_name] = {
                "total_vagas": area_info["vagas"],
                "vagas_com_tech": area_base_tech,
                "skills": [
                    {
                        "nome": nome,
                        "grupo": grupo,
                        "vagas": c,
                        "percentual": percentual(c, area_base_tech),
                    }
                    for nome, grupo, c in area_tech_rows
                ],
            }

        habilidade_entre_areas = None
        if presenca_por_skill:
            habilidade_entre_areas = min(
                presenca_por_skill.values(),
                key=lambda skill: (-skill["media_percentual"], -skill["areas"], skill["nome"]),
            )
            habilidade_entre_areas = {
                **habilidade_entre_areas,
                "total_areas": len(areas_payload),
                "media_percentual": round(habilidade_entre_areas["media_percentual"], 1),
            }

        resumo_payload = {
            "metadados": {
                "total_vagas": total_vagas,
                "total_empresas": total_empresas,
                "periodo": (
                    f"{data_min:%d/%m/%Y} a {data_max:%d/%m/%Y}"
                    if data_min and data_max else "Não informado"
                ),
                "data_atualizacao": gerado_em.strftime("%d/%m/%Y"),
                "gerado_em": gerado_em.isoformat(),
                "ultima_coleta": ultima_coleta,
                "ultima_coleta_completa": ultima_coleta_completa,
                "coleta_parcial": coleta_parcial,
                "estado_frescor": estado_frescor,
                "endpoints_disponiveis": (
                    [
                        "/api/resumo.json",
                        "/api/vagas-recentes.json",
                        "/api/areas.json",
                        "/api/tecnologias.json",
                        "/api/v2/vagas",
                        "/api/v2/filtros",
                        "/api/v2/health",
                        "/api/v2/docs",
                    ]
                    if is_hibrido
                    else [
                        "/api/resumo.json",
                        "/api/vagas.json",
                        "/api/vagas-recentes.json",
                        "/api/areas.json",
                        "/api/tecnologias.json",
                        "/api/fontes/index.json",
                        "/api/areas/index.json",
                        "/api/modalidades/index.json",
                        "/api/senioridades/index.json",
                    ]
                ),
            },
            "areas": areas_payload,
            "fontes": fontes,
            "modalidades": modalidades,
            "senioridades": senioridades,
            "regioes": regioes,
            "polos": polos,
            "skills_by_area": skills_by_area,
            "habilidade_entre_areas": habilidade_entre_areas,
        }

        vagas_db = conn.execute(
            """
            SELECT id, title, company, area, seniority, location, polo, regiao,
                   workplace_type, workplace_declared, published_date, source, url
            FROM vagas
            ORDER BY published_date IS NULL, published_date DESC, id DESC
            """
        ).fetchall()

        skills_por_vaga: dict[int, list[str]] = defaultdict(list)
        for vaga_id, nome in conn.execute(
            """
            SELECT vt.vaga_id, t.nome
            FROM vaga_tecnologia vt
            JOIN tecnologias t ON t.id = vt.tecnologia_id
            """
        ):
            skills_por_vaga[vaga_id].append(nome)

    vagas_payload = []
    vagas_recentes_payload = []
    vagas_por_fonte: dict[str, list[dict]] = defaultdict(list)
    vagas_por_area: dict[str, list[dict]] = defaultdict(list)
    vagas_por_modalidade: dict[str, list[dict]] = defaultdict(list)
    vagas_por_senioridade: dict[str, list[dict]] = defaultdict(list)

    for v in vagas_db:
        pub_date = _parse_iso_date(v["published_date"])
        senioridade = (v["seniority"] or "").strip() or "Não informado"
        modalidade = (v["workplace_type"] or "").strip() or "Não informado"
        fonte = (v["source"] or "").strip() or "Não informado"
        area = (v["area"] or "").strip() or "Não informado"
        vaga = {
            "id": v["id"],
            "titulo": v["title"],
            "empresa": v["company"] or "Confidencial",
            "area": v["area"],
            "senioridade": senioridade,
            "localidade": normalize_location(v["location"]) or "Não informado",
            "polo": v["polo"],
            "regiao": v["regiao"],
            "modalidade": modalidade,
            "modalidade_declarada": bool(v["workplace_declared"]),
            "data_publicacao": pub_date.strftime("%d/%m/%Y") if pub_date else None,
            "fonte": v["source"],
            "url": v["url"],
            "tecnologias": sorted(skills_por_vaga.get(v["id"], ())),
        }
        vagas_payload.append(vaga)
        vagas_por_fonte[slugify(fonte)].append(vaga)
        vagas_por_area[slugify(area)].append(vaga)
        vagas_por_modalidade[slugify(modalidade)].append(vaga)
        vagas_por_senioridade[slugify(senioridade)].append(vaga)
        if pub_date and inicio_recentes <= pub_date <= hoje:
            vagas_recentes_payload.append(vaga)

    files = {
        "resumo": out_dir / "resumo.json",
        "areas": out_dir / "areas.json",
        "tecnologias": out_dir / "tecnologias.json",
        "vagas_recentes": out_dir / "vagas-recentes.json",
    }

    _write_json(files["resumo"], resumo_payload)
    _write_json(files["areas"], areas_payload)
    _write_json(files["tecnologias"], tecnologias_payload)
    _write_json(files["vagas_recentes"], vagas_recentes_payload)

    if is_hibrido:
        stale_vagas = out_dir / "vagas.json"
        if stale_vagas.is_file():
            stale_vagas.unlink()
        for folder in API_SUBDIRS:
            sub_dir = out_dir / folder
            if sub_dir.is_dir():
                for stale in sub_dir.glob("*.json"):
                    stale.unlink()
                try:
                    sub_dir.rmdir()
                except OSError:
                    pass
        logger.info("Endpoints estáticos (perfil híbrido) exportados em: %s", out_dir)
        return files

    files["vagas"] = out_dir / "vagas.json"
    _write_json(files["vagas"], vagas_payload)

    files["fontes_index"] = _write_grouped_endpoints(
        out_dir,
        "fontes",
        [
            {
                "slug": item["slug"],
                "nome": item["fonte"],
                "vagas": item["vagas"],
                "percentual": item["percentual"],
                "endpoint": item["endpoint"],
            }
            for item in fontes
        ],
        vagas_por_fonte,
    )
    files["areas_index"] = _write_grouped_endpoints(
        out_dir,
        "areas",
        [
            {
                "slug": item["slug"],
                "nome": item["area"],
                "vagas": item["vagas"],
                "percentual": item["percentual"],
                "endpoint": item["endpoint"],
            }
            for item in areas_payload
        ],
        vagas_por_area,
    )
    files["modalidades_index"] = _write_grouped_endpoints(
        out_dir,
        "modalidades",
        [
            {
                "slug": item["slug"],
                "nome": item["modalidade"],
                "vagas": item["vagas"],
                "percentual": item["percentual"],
                "endpoint": item["endpoint"],
            }
            for item in modalidades
        ],
        vagas_por_modalidade,
    )
    files["senioridades_index"] = _write_grouped_endpoints(
        out_dir,
        "senioridades",
        [
            {
                "slug": item["slug"],
                "nome": item["senioridade"],
                "vagas": item["vagas"],
                "percentual": item["percentual"],
                "endpoint": item["endpoint"],
            }
            for item in senioridades
        ],
        vagas_por_senioridade,
    )

    logger.info("Endpoints da API estática exportados em: %s", out_dir)
    return files


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    parser = argparse.ArgumentParser(description="Exporta a API JSON estática para site/public/api/.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Diretório de saída.")
    parser.add_argument("--db", type=Path, default=None, help="Arquivo SQLite existente.")
    parser.add_argument(
        "--perfil",
        choices=PERFIS_VALIDOS,
        default="completo",
        help="Perfil de exportação: 'completo' (todos os JSONs) ou 'hibrido' (4 JSONs leves + API v2 no D1).",
    )
    args = parser.parse_args()
    export_all_pages_data(args.output_dir, args.db, perfil=args.perfil)


if __name__ == "__main__":
    main()
