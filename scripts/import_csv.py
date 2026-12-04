"""Importa o CSV de vagas gerado pelo scraper para o SQLite.

    python scripts/import_csv.py                  # pega o CSV mais recente
    python scripts/import_csv.py --csv caminho.csv
    python scripts/import_csv.py --db data/outro.db --recriar

O CSV nao e alterado: o pipeline de raspagem continua sendo a fonte dos dados, e
este script so espelha o ultimo resultado no banco.

A importacao e **idempotente**: a identidade da vaga e o par (source,
external_id), entao rodar de novo atualiza as linhas existentes em vez de
duplicar.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import csv
from datetime import date, datetime
import glob
import logging
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storage import vocabulary  # noqa: E402
from storage.database import (  # noqa: E402
    connect_sqlite,
    database_url,
    init_db,
    url_sem_senha,
)
from storage.dates import parse_published_date, reference_date_from_csv  # noqa: E402
from storage.migrations import migrate_connection  # noqa: E402
from scraper.classifier import default_classifier  # noqa: E402
from scraper.config import PROJECT_ROOT, workplace_override  # noqa: E402
from scraper.consolidation import (  # noqa: E402
    MIN_DATA_CORTE,
    canonical_company as _canonical_company,
    consolidate_description,
)
from scraper.dedupe import identidade_no_link  # noqa: E402
from scraper.geo import default_geo_classifier  # noqa: E402
from scraper.models import (  # noqa: E402
    infer_linkedin_workplace,
    infer_workplace,
    normalize_location,
)
from scraper.skills import default_extractor  # noqa: E402

logger = logging.getLogger("import_csv")

# Campos copiados direto do CSV. `title` e `area` ficam de fora porque sao
# obrigatorios e recebem tratamento proprio (nao podem virar None).
CAMPOS_TEXTO = [
    "company", "seniority", "location", "workplace_type",
    "url", "description", "area_matches", "search_term",
    "regiao", "polo",
]

_VAGA_SELECT_SQL = """
    SELECT id, source, external_id, title, company, area, seniority, location,
           workplace_type, workplace_declared, published_date, url, description,
           regiao, polo, enrich_encerrada, area_score, area_matches, search_term
    FROM vagas
"""


def _data_iso(valor: str) -> date:
    """Valida --referencia no formato AAAA-MM-DD."""
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Data inválida: {valor!r}. Use o formato AAAA-MM-DD."
        ) from None


def csv_mais_recente(output_dir: Path) -> Path:
    encontrados = sorted(glob.glob(str(output_dir / "vagas_*.csv")))
    if not encontrados:
        raise SystemExit(
            f"Nenhum CSV de vagas em {output_dir}. Rode `python main.py` primeiro."
        )
    return Path(encontrados[-1])


def semear_tecnologias(conn: sqlite3.Connection) -> dict[str, int]:
    """Garante uma linha para cada tecnologia de skills.yml e devolve {nome: id}."""
    existentes = {
        nome: (tid, grupo)
        for tid, nome, grupo in conn.execute("SELECT id, nome, grupo FROM tecnologias")
    }
    resultado: dict[str, int] = {nome: tid for nome, (tid, _) in existentes.items()}
    for nome, grupo in vocabulary.technologies().items():
        atual = existentes.get(nome)
        if atual is None:
            tid = conn.execute(
                "INSERT INTO tecnologias (nome, grupo) VALUES (?, ?)",
                (nome, grupo),
            ).lastrowid
            assert tid is not None
            resultado[nome] = tid
        elif atual[1] != grupo:
            conn.execute(
                "UPDATE tecnologias SET grupo = ? WHERE id = ?",
                (grupo, atual[0]),
            )
    return resultado


def _float_ou_none(valor: str | None) -> float | None:
    try:
        return float(valor) if valor not in (None, "") else None
    except ValueError:
        return None


def _bool_csv(valor: str | None) -> bool:
    return (valor or "").strip().lower() in {"1", "true", "sim", "yes"}


def ler_csv(csv_path: Path):
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        yield from csv.DictReader(fh)


def _persist_vaga(conn: sqlite3.Connection, vaga: dict, *, is_new: bool) -> int:
    if is_new:
        if vaga["id"] is not None:
            conn.execute(
                """
                INSERT INTO vagas (
                    id, source, external_id, title, company, area, seniority, location,
                    workplace_type, workplace_declared, published_date, url, description,
                    regiao, polo, enrich_encerrada, area_score, area_matches, search_term
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vaga["id"], vaga["source"], vaga["external_id"], vaga["title"],
                    vaga["company"], vaga["area"], vaga["seniority"], vaga["location"],
                    vaga["workplace_type"], int(bool(vaga["workplace_declared"])),
                    vaga["published_date"], vaga["url"], vaga["description"],
                    vaga["regiao"], vaga["polo"], int(bool(vaga["enrich_encerrada"])),
                    vaga["area_score"], vaga["area_matches"], vaga["search_term"],
                ),
            )
            return int(vaga["id"])
        cursor = conn.execute(
            """
            INSERT INTO vagas (
                source, external_id, title, company, area, seniority, location,
                workplace_type, workplace_declared, published_date, url, description,
                regiao, polo, enrich_encerrada, area_score, area_matches, search_term
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                vaga["source"], vaga["external_id"], vaga["title"],
                vaga["company"], vaga["area"], vaga["seniority"], vaga["location"],
                vaga["workplace_type"], int(bool(vaga["workplace_declared"])),
                vaga["published_date"], vaga["url"], vaga["description"],
                vaga["regiao"], vaga["polo"], int(bool(vaga["enrich_encerrada"])),
                vaga["area_score"], vaga["area_matches"], vaga["search_term"],
            ),
        )
        assert cursor.lastrowid is not None
        vaga["id"] = int(cursor.lastrowid)
        return vaga["id"]

    conn.execute(
        """
        UPDATE vagas SET
            title = ?, company = ?, area = ?, seniority = ?, location = ?,
            workplace_type = ?, workplace_declared = ?, published_date = ?,
            url = ?, description = ?, regiao = ?, polo = ?,
            enrich_encerrada = ?, area_score = ?, area_matches = ?,
            search_term = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            vaga["title"], vaga["company"], vaga["area"], vaga["seniority"],
            vaga["location"], vaga["workplace_type"], int(bool(vaga["workplace_declared"])),
            vaga["published_date"], vaga["url"], vaga["description"],
            vaga["regiao"], vaga["polo"], int(bool(vaga["enrich_encerrada"])),
            vaga["area_score"], vaga["area_matches"], vaga["search_term"],
            vaga["id"],
        ),
    )
    return int(vaga["id"])


def importar(
    csv_path: Path,
    db_path: Path | str | None = None,
    recriar: bool = False,
    referencia: date | None = None,
    data_minima: date | None = MIN_DATA_CORTE,
) -> dict:
    init_db(db_path=db_path, recreate=recriar)

    if referencia is None:
        referencia = reference_date_from_csv(csv_path)
    logger.info("Data de referência do CSV: %s", referencia)

    limite_data = data_minima if (referencia is None or referencia >= MIN_DATA_CORTE) else None

    criadas = atualizadas = sem_data = nao_tech = 0

    clf = default_classifier()
    geo = default_geo_classifier()
    skill_extractor = default_extractor()
    valid_areas = set(vocabulary.areas())
    lote_seen_ids: set[tuple[str, str]] = set()

    with closing(connect_sqlite(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        migrate_connection(conn)

        with conn:
            tecnologias = semear_tecnologias(conn)
            conhecidas = {nome.lower(): tid for nome, tid in tecnologias.items()}

            por_chave: dict[tuple[str, str], dict] = {}
            por_id: dict[int, dict] = {}
            por_url_exata: dict[str, dict] = {}
            por_identidade_link: dict[str, dict] = {}
            for row in conn.execute(_VAGA_SELECT_SQL).fetchall():
                existente = dict(row)
                existente["workplace_declared"] = bool(existente["workplace_declared"])
                existente["enrich_encerrada"] = bool(existente["enrich_encerrada"])
                por_chave[(existente["source"], existente["external_id"])] = existente
                por_id[int(existente["id"])] = existente
                url_existente = (existente["url"] or "").strip()
                if url_existente:
                    por_url_exata.setdefault(url_existente, existente)
                    identidade = identidade_no_link(url_existente)
                    if identidade:
                        por_identidade_link.setdefault(identidade, existente)

            with open(csv_path, encoding="utf-8-sig", newline="") as fh:
                for linha in csv.DictReader(fh):
                    source = (linha.get("source") or "").strip()
                    external_id = (linha.get("external_id") or "").strip()
                    if not source or not external_id or not (linha.get("title") or "").strip():
                        continue

                    if (source, external_id) in lote_seen_ids:
                        continue
                    lote_seen_ids.add((source, external_id))

                    if not clf.is_tech(linha.get("title") or "", linha.get("description") or ""):
                        nao_tech += 1
                        continue

                    pub_date = parse_published_date(
                        linha.get("published_date"), referencia
                    )
                    if limite_data and pub_date is not None and pub_date < limite_data:
                        continue

                    vaga = por_chave.get((source, external_id))
                    url_csv = (linha.get("url") or "").strip()
                    identidade_link = identidade_no_link(url_csv)
                    if vaga is None and url_csv:
                        vaga = por_url_exata.get(url_csv)
                    if vaga is None and identidade_link:
                        vaga = por_identidade_link.get(identidade_link)

                    is_new = vaga is None
                    if is_new:
                        desired_id = None
                        db_id = (linha.get("db_id") or "").strip()
                        if db_id.isdigit() and int(db_id) > 0 and int(db_id) not in por_id:
                            desired_id = int(db_id)
                        vaga = {
                            "id": desired_id,
                            "source": source,
                            "external_id": external_id,
                            "title": "",
                            "company": None,
                            "area": "",
                            "seniority": None,
                            "location": None,
                            "workplace_type": None,
                            "workplace_declared": False,
                            "published_date": None,
                            "url": None,
                            "description": None,
                            "regiao": None,
                            "polo": None,
                            "enrich_encerrada": False,
                            "area_score": None,
                            "area_matches": None,
                            "search_term": None,
                        }
                        criadas += 1
                    else:
                        atualizadas += 1

                    declared_workplace_before = (
                        vaga["workplace_type"] if vaga["workplace_declared"] else ""
                    )

                    descricao_preservada = False
                    for campo in CAMPOS_TEXTO:
                        novo = (linha.get(campo) or "").strip() or None
                        if campo == "company" and novo:
                            novo = _canonical_company(novo) or None
                            if novo is None and vaga["company"]:
                                continue
                        if (
                            campo == "company"
                            and novo
                            and "-" in novo
                            and " " not in novo
                            and novo == novo.lower()
                            and vaga["company"]
                            and " " in vaga["company"]
                        ):
                            continue
                        if campo == "description":
                            decision = consolidate_description(vaga["description"], novo)
                            descricao_preservada = decision.preserved
                            novo = decision.text or None
                        vaga[campo] = novo

                    if (linha.get("enrich_encerrada") or "").strip() in ("1", "true", "True"):
                        vaga["enrich_encerrada"] = True

                    workplace_declared = linha.get("workplace_declared")
                    incoming_declared = (
                        workplace_declared not in (None, "")
                        and _bool_csv(workplace_declared)
                    )
                    if incoming_declared:
                        vaga["workplace_declared"] = True
                    elif declared_workplace_before:
                        vaga["workplace_type"] = declared_workplace_before
                        vaga["workplace_declared"] = True

                    curated_workplace = workplace_override(source, external_id)
                    if curated_workplace:
                        vaga["workplace_type"] = curated_workplace
                        vaga["workplace_declared"] = True

                    vaga["title"] = (linha.get("title") or "").strip()

                    area_csv = (linha.get("area") or "").strip()
                    if not area_csv or area_csv not in valid_areas or area_csv == "Outros/TI Geral":
                        ja_tem_area_valida = (
                            vaga["area"] in valid_areas and vaga["area"] != "Outros/TI Geral"
                        )
                        if not (ja_tem_area_valida and not (vaga["description"] or "").strip()):
                            classified = clf.classify(vaga["title"], vaga["description"] or "")
                            vaga["area"] = classified.area
                            vaga["area_score"] = classified.score
                            vaga["area_matches"] = ", ".join(classified.matches)
                    else:
                        vaga["area"] = area_csv
                        vaga["area_score"] = _float_ou_none(linha.get("area_score"))

                    vaga["published_date"] = pub_date.isoformat() if pub_date is not None else None
                    if pub_date is None:
                        sem_data += 1

                    if vaga["source"] == "linkedin":
                        vaga["workplace_type"] = infer_linkedin_workplace(
                            vaga["workplace_type"],
                            vaga["workplace_declared"],
                            location=vaga["location"],
                            title=vaga["title"],
                            description=vaga["description"],
                        )
                    else:
                        vaga["workplace_type"] = infer_workplace(
                            vaga["workplace_type"],
                            location=vaga["location"],
                            title=vaga["title"],
                            description=vaga["description"],
                        )
                    if not vaga["regiao"] or vaga["regiao"] == "Não informado":
                        polo, regiao = geo.classify(vaga["location"], vaga["workplace_type"])
                        vaga["polo"] = polo
                        vaga["regiao"] = regiao

                    vid = _persist_vaga(conn, vaga, is_new=is_new)
                    por_chave[(vaga["source"], vaga["external_id"])] = vaga
                    por_id[vid] = vaga
                    if url_csv:
                        por_url_exata.setdefault(url_csv, vaga)
                    if identidade_link:
                        por_identidade_link.setdefault(identidade_link, vaga)

                    nomes_csv = [
                        n.strip() for n in (linha.get("skills") or "").split(",") if n.strip()
                    ]
                    nomes_extraidos = (
                        skill_extractor.extract(vaga["title"], vaga["description"] or "")
                        if descricao_preservada
                        else []
                    )
                    nomes = sorted(set(nomes_csv) | set(nomes_extraidos))
                    if nomes:
                        ids_novas = [
                            conhecidas[n.lower()]
                            for n in nomes
                            if n.lower() in conhecidas
                        ]
                        if not ids_novas:
                            continue
                        conn.execute(
                            "DELETE FROM vaga_tecnologia WHERE vaga_id = ?",
                            (vid,),
                        )
                        conn.executemany(
                            "INSERT OR IGNORE INTO vaga_tecnologia "
                            "(vaga_id, tecnologia_id) VALUES (?, ?)",
                            [(vid, tid) for tid in ids_novas],
                        )

            if limite_data:
                conn.execute(
                    "DELETE FROM vagas WHERE published_date < ?",
                    (limite_data.isoformat(),),
                )

            for row in conn.execute(
                """
                SELECT id, source, company, location, title, description,
                       workplace_type, workplace_declared, polo, regiao
                FROM vagas
                """
            ).fetchall():
                company = _canonical_company(row["company"]) if row["company"] else row["company"]
                location = normalize_location(row["location"]) if row["location"] else row["location"]
                workplace = row["workplace_type"]
                polo = row["polo"]
                regiao = row["regiao"]

                if row["source"] == "linkedin":
                    reavaliada = infer_linkedin_workplace(
                        workplace,
                        bool(row["workplace_declared"]),
                        location=location,
                        title=row["title"],
                        description=row["description"],
                    )
                    if reavaliada != workplace:
                        workplace = reavaliada
                        polo, regiao = geo.classify(location, reavaliada)

                if row["source"] != "linkedin" and (not workplace or workplace == "Não informado"):
                    workplace = infer_workplace(
                        workplace,
                        location=location,
                        title=row["title"],
                        description=row["description"],
                        source=row["source"],
                    )

                if not regiao or regiao == "Não informado":
                    polo, regiao = geo.classify(location, workplace)

                if (
                    company != row["company"]
                    or location != row["location"]
                    or workplace != row["workplace_type"]
                    or polo != row["polo"]
                    or regiao != row["regiao"]
                ):
                    conn.execute(
                        """
                        UPDATE vagas
                        SET company = ?, location = ?, workplace_type = ?,
                            polo = ?, regiao = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (company, location, workplace, polo, regiao, row["id"]),
                    )

            total_vagas = conn.execute("SELECT COUNT(*) FROM vagas").fetchone()[0] or 0

    return {
        "csv": csv_path.name,
        "referencia": referencia,
        "criadas": criadas,
        "atualizadas": atualizadas,
        "sem_data": sem_data,
        "nao_tech": nao_tech,
        "total": total_vagas,
        "db": url_sem_senha(database_url(db_path)),
    }


def _escrever_resumo_json(path: Path, payload: dict) -> None:
    import json
    from tempfile import NamedTemporaryFile

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Importa o CSV de vagas do scraper para o SQLite.",
    )
    parser.add_argument("--csv", type=Path, action="append", default=None,
                        help="CSV a importar (repita para varios; padrao: o mais recente em output/).")
    parser.add_argument(
        "--db", default=None, metavar="DESTINO",
        help="Banco de destino: caminho de arquivo SQLite. "
             "Padrão: DATABASE_URL, ou data/vagas.db.",
    )
    parser.add_argument("--recriar", action="store_true",
                        help="Apaga e recria as tabelas antes de importar.")
    parser.add_argument(
        "--referencia", type=_data_iso, default=None, metavar="AAAA-MM-DD",
        help=(
            "Data da coleta, usada para resolver datas relativas "
            "('Ontem', 'Há 3 dias'). Padrão: o timestamp no nome do arquivo. "
            "Fixe este valor ao importar um snapshot versionado."
        ),
    )
    parser.add_argument(
        "--summary-json", type=Path, default=None,
        help="Grava os contadores consolidados da importacao em JSON.",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(levelname)-7s %(message)s", stream=sys.stdout
    )

    csv_paths = args.csv or [csv_mais_recente(PROJECT_ROOT / "output")]
    acumulado = {
        "schema_version": 1,
        "csvs": [],
        "criadas": 0,
        "atualizadas": 0,
        "sem_data": 0,
        "nao_tech": 0,
        "total": 0,
        "db": "",
    }
    for indice, csv_path in enumerate(csv_paths):
        resultado = importar(
            csv_path,
            args.db,
            recriar=args.recriar and indice == 0,
            referencia=args.referencia,
        )
        acumulado["csvs"].append(resultado["csv"])
        acumulado["criadas"] += resultado["criadas"]
        acumulado["atualizadas"] += resultado["atualizadas"]
        acumulado["sem_data"] += resultado["sem_data"]
        acumulado["nao_tech"] += resultado["nao_tech"]
        acumulado["total"] = resultado["total"]
        acumulado["db"] = resultado["db"]

        print()
        print(f"  CSV .............. {resultado['csv']}")
        print(f"  Data de referência {resultado['referencia']}")
        print(f"  Criadas .......... {resultado['criadas']}")
        print(f"  Atualizadas ...... {resultado['atualizadas']}")
        print(f"  Sem data ......... {resultado['sem_data']}")
        print(f"  Fora do escopo ... {resultado['nao_tech']}")
        print(f"  Total no banco ... {resultado['total']}")
        print(f"  Banco ............ {resultado['db']}")

    if args.summary_json is not None:
        _escrever_resumo_json(args.summary_json, acumulado)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
