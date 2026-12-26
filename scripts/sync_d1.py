"""Sincroniza dados derivados (15 colunas, sem description) do SQLite para o Cloudflare D1.

O repositorio privado `diasgarcia/tech-skills-br-data` continua sendo a fonte de
verdade com as descricoes originais. Este script exporta exclusivamente campos
derivados publicos para o D1 (replica de leitura da API v2).

Modos de uso:
    # Sync incremental (padrao do GitHub Actions):
    python scripts/sync_d1.py --db data/vagas.db

    # Previa sem escrever no D1:
    python scripts/sync_d1.py --db data/vagas.db --dry-run

    # Carga inicial controlada (em lotes para respeitar 100k escritas/dia):
    python scripts/sync_d1.py --db data/vagas.db --full --chunk-offset 0 --chunk-limit 5000

    # Sync contra um SQLite local (testes/dev com o mesmo schema do D1):
    python scripts/sync_d1.py --db data/vagas.db --local-sqlite tmp/d1-local.sqlite --full

    # Exportar arquivo SQL derivado (sem description) para `wrangler d1 execute --file`:
    python scripts/sync_d1.py --db data/vagas.db --export-sql tmp/seed_d1.sql --full
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
import time
from typing import Any, Protocol

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scraper.models import normalize_location  # noqa: E402
from scripts.export_pages_data import slugify  # noqa: E402
from storage.database import read_connection  # noqa: E402

logger = logging.getLogger("sync_d1")

# Limite real do Cloudflare D1: no maximo 100 parametros vinculados por statement SQL.
MAX_BIND_PARAMS = 100
VAGA_COLUMNS_COUNT = 20
VAGAS_BATCH_SIZE = 4        # 4 * 20 = 80 <= 100
SKILLS_BATCH_SIZE = 30      # 30 * 3 = 90 <= 100
FTS_BATCH_SIZE = 18         # 18 * 5 = 90 <= 100
DELETE_BATCH_SIZE = 90      # 90 <= 100
SYNC_MARGIN_MINUTES = 5

# Consulta estritamente derivada: NUNCA seleciona `description`.
DERIVED_VAGAS_SQL = """
SELECT id, source, external_id, title, company, area, seniority,
       location, polo, regiao, workplace_type, workplace_declared,
       published_date, url, updated_at
FROM vagas
ORDER BY id ASC
"""

DERIVED_SKILLS_SQL = """
SELECT vt.vaga_id, t.nome
FROM vaga_tecnologia vt
JOIN tecnologias t ON t.id = vt.tecnologia_id
ORDER BY vt.vaga_id ASC, t.nome ASC
"""


@dataclass(frozen=True)
class DerivedVaga:
    id: int
    source: str
    external_id: str
    title: str
    company: str
    area: str
    area_slug: str
    seniority: str
    seniority_slug: str
    location: str
    regiao: str
    polo: str
    workplace_type: str
    workplace_slug: str
    workplace_declared: int
    published_date: str
    url: str
    skills: tuple[str, ...]
    skills_json: str
    skills_text: str
    updated_at: str

    def to_row_params(self) -> tuple[Any, ...]:
        return (
            self.id,
            self.source,
            self.external_id,
            self.title,
            self.company,
            self.area,
            self.area_slug,
            self.seniority,
            self.seniority_slug,
            self.location,
            self.regiao,
            self.polo,
            self.workplace_type,
            self.workplace_slug,
            self.workplace_declared,
            self.published_date,
            self.url,
            self.skills_json,
            self.skills_text,
            self.updated_at,
        )


@dataclass(frozen=True)
class SyncResult:
    mode: str
    total_local: int
    total_remote_before: int
    upserted_vagas: int
    upserted_skills: int
    deleted_vagas: int
    estimated_writes: int
    statements_executed: int
    dry_run: bool
    synced_at: str


class D1Client(Protocol):
    def execute(self, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        """Executa uma instrucao SQL parametrizada e devolve as linhas retornadas."""


class CloudflareD1RestClient:
    """Cliente HTTP para a API REST oficial do Cloudflare D1."""

    def __init__(
        self,
        account_id: str,
        database_id: str,
        api_token: str,
        *,
        timeout: float = 30.0,
        max_retries: int = 3,
        session: requests.Session | None = None,
    ) -> None:
        if not account_id.strip() or not database_id.strip() or not api_token.strip():
            raise ValueError("CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_D1_DATABASE_ID e CLOUDFLARE_API_TOKEN sao obrigatorios.")
        self.url = (
            f"https://api.cloudflare.com/client/v4/accounts/{account_id.strip()}"
            f"/d1/database/{database_id.strip()}/query"
        )
        self.timeout = timeout
        self.max_retries = max_retries
        self._owns_session = session is None
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {api_token.strip()}",
                "Content-Type": "application/json",
            }
        )
        self.statement_count = 0

    def close(self) -> None:
        if self._owns_session:
            self.session.close()

    def __enter__(self) -> CloudflareD1RestClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def execute(self, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if len(params) > MAX_BIND_PARAMS:
            raise ValueError(f"Excesso de parametros para o D1 ({len(params)} > {MAX_BIND_PARAMS}).")
        payload = {"sql": sql, "params": list(params)}
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.session.post(self.url, json=payload, timeout=self.timeout)
                if response.status_code in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                    time.sleep(min(2.0 ** attempt, 10.0))
                    continue
                response.raise_for_status()
                body = response.json()
                if not body.get("success", False):
                    errors = body.get("errors") or body
                    raise RuntimeError(f"Erro na API D1: {errors}")
                self.statement_count += 1
                results = body.get("result") or []
                if not results:
                    return []
                first = results[0]
                if not first.get("success", True):
                    raise RuntimeError(f"Falha na execucao SQL no D1: {first}")
                return list(first.get("results") or [])
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0 ** attempt, 10.0))
                    continue
                raise RuntimeError(f"Falha ao comunicar com Cloudflare D1: {exc}") from exc
        raise RuntimeError(f"Falha ao comunicar com Cloudflare D1: {last_error}")


class LocalSqliteD1Client:
    """Cliente compativel com o contrato D1 para testes e execucao local."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.statement_count = 0

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()

    def __enter__(self) -> LocalSqliteD1Client:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def execute(self, sql: str, params: list[Any] | tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if len(params) > MAX_BIND_PARAMS:
            raise ValueError(f"Excesso de parametros para o D1 ({len(params)} > {MAX_BIND_PARAMS}).")
        cursor = self.conn.execute(sql, list(params))
        self.conn.commit()
        self.statement_count += 1
        if cursor.description is None:
            return []
        return [dict(row) for row in cursor.fetchall()]


def _normalize_iso_date(raw: str | None) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    return text[:10]


def _parse_utc_timestamp(raw: str | None) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def load_derived_vagas(db_path: Path | str | None = None) -> list[DerivedVaga]:
    """Carrega apenas as 15 colunas derivadas do SQLite local (nunca `description`)."""
    with read_connection(db_path) as conn:
        skills_by_vaga: dict[int, list[str]] = defaultdict(list)
        for vaga_id, nome in conn.execute(DERIVED_SKILLS_SQL):
            clean = (nome or "").strip()
            if clean:
                skills_by_vaga[int(vaga_id)].append(clean)

        rows = conn.execute(DERIVED_VAGAS_SQL).fetchall()

    derived: list[DerivedVaga] = []
    for row in rows:
        vid = int(row["id"])
        source = (row["source"] or "").strip()
        external_id = (row["external_id"] or "").strip()
        title = (row["title"] or "").strip()
        company = (row["company"] or "").strip() or "Confidencial"
        area = (row["area"] or "").strip() or "Outros/TI Geral"
        seniority = (row["seniority"] or "").strip() or "Não informado"
        location = normalize_location(row["location"]) or "Não informado"
        regiao = (row["regiao"] or "").strip() or "Não informado"
        polo = (row["polo"] or "").strip() or "Não informado"
        workplace = (row["workplace_type"] or "").strip() or "Não informado"
        workplace_declared = 1 if row["workplace_declared"] else 0
        published_date = _normalize_iso_date(row["published_date"])
        url = (row["url"] or "").strip()
        updated_at = (row["updated_at"] or "").strip()
        skills = tuple(sorted(set(skills_by_vaga.get(vid, ()))))
        skills_json = json.dumps(list(skills), ensure_ascii=False, separators=(",", ":"))
        skills_text = " ".join(skills)

        derived.append(
            DerivedVaga(
                id=vid,
                source=source,
                external_id=external_id,
                title=title,
                company=company,
                area=area,
                area_slug=slugify(area),
                seniority=seniority,
                seniority_slug=slugify(seniority),
                location=location,
                regiao=regiao,
                polo=polo,
                workplace_type=workplace,
                workplace_slug=slugify(workplace),
                workplace_declared=workplace_declared,
                published_date=published_date,
                url=url,
                skills=skills,
                skills_json=skills_json,
                skills_text=skills_text,
                updated_at=updated_at,
            )
        )
    return derived


def _chunks(items: list[Any], size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _get_remote_meta(client: D1Client, chave: str) -> str | None:
    rows = client.execute("SELECT valor FROM sync_meta WHERE chave = ?", [chave])
    if not rows:
        return None
    val = rows[0].get("valor")
    return str(val).strip() if val is not None else None


def _get_remote_ids(client: D1Client) -> set[int]:
    rows = client.execute("SELECT id FROM vagas")
    return {int(row["id"]) for row in rows}


def _select_delta(
    local_vagas: list[DerivedVaga],
    remote_ids: set[int],
    last_synced_at: str | None,
    *,
    full: bool,
    chunk_offset: int = 0,
    chunk_limit: int | None = None,
) -> tuple[list[DerivedVaga], list[int]]:
    local_ids = {v.id for v in local_vagas}
    if full or not last_synced_at:
        selected = local_vagas[chunk_offset : (chunk_offset + chunk_limit) if chunk_limit is not None else None]
        removed = sorted(remote_ids - local_ids) if chunk_offset == 0 and chunk_limit is None else []
        return selected, removed

    cutoff_dt = _parse_utc_timestamp(last_synced_at)
    if cutoff_dt is not None:
        cutoff_dt = cutoff_dt - timedelta(minutes=SYNC_MARGIN_MINUTES)

    selected = []
    for vaga in local_vagas:
        if vaga.id not in remote_ids:
            selected.append(vaga)
            continue
        updated_dt = _parse_utc_timestamp(vaga.updated_at)
        if cutoff_dt is None or updated_dt is None or updated_dt >= cutoff_dt:
            selected.append(vaga)

    if chunk_offset or chunk_limit is not None:
        selected = selected[chunk_offset : (chunk_offset + chunk_limit) if chunk_limit is not None else None]

    removed = sorted(remote_ids - local_ids)
    return selected, removed


def _delete_ids(client: D1Client, ids: list[int]) -> int:
    count = 0
    for batch in _chunks(ids, DELETE_BATCH_SIZE):
        placeholders = ",".join("?" for _ in batch)
        client.execute(f"DELETE FROM vagas_fts WHERE rowid IN ({placeholders})", batch)
        client.execute(f"DELETE FROM vaga_skill WHERE vaga_id IN ({placeholders})", batch)
        client.execute(f"DELETE FROM vagas WHERE id IN ({placeholders})", batch)
        count += 3
    return count


def _upsert_vagas(client: D1Client, vagas: list[DerivedVaga]) -> int:
    statements = 0
    row_placeholders = "(" + ",".join("?" for _ in range(VAGA_COLUMNS_COUNT)) + ")"

    for batch in _chunks(vagas, VAGAS_BATCH_SIZE):
        values_sql = ",".join(row_placeholders for _ in batch)
        params: list[Any] = []
        for vaga in batch:
            params.extend(vaga.to_row_params())
        sql = (
            "INSERT INTO vagas ("
            "id, source, external_id, title, company, area, area_slug, "
            "seniority, seniority_slug, location, regiao, polo, "
            "workplace_type, workplace_slug, workplace_declared, "
            "published_date, url, skills_json, skills_text, updated_at"
            f") VALUES {values_sql} "
            "ON CONFLICT(id) DO UPDATE SET "
            "source=excluded.source, external_id=excluded.external_id, "
            "title=excluded.title, company=excluded.company, "
            "area=excluded.area, area_slug=excluded.area_slug, "
            "seniority=excluded.seniority, seniority_slug=excluded.seniority_slug, "
            "location=excluded.location, regiao=excluded.regiao, polo=excluded.polo, "
            "workplace_type=excluded.workplace_type, workplace_slug=excluded.workplace_slug, "
            "workplace_declared=excluded.workplace_declared, "
            "published_date=excluded.published_date, url=excluded.url, "
            "skills_json=excluded.skills_json, skills_text=excluded.skills_text, "
            "updated_at=excluded.updated_at"
        )
        client.execute(sql, params)
        statements += 1

    # Regrava vaga_skill apenas para os IDs alterados
    vaga_ids = [v.id for v in vagas]
    for id_batch in _chunks(vaga_ids, DELETE_BATCH_SIZE):
        placeholders = ",".join("?" for _ in id_batch)
        client.execute(f"DELETE FROM vaga_skill WHERE vaga_id IN ({placeholders})", id_batch)
        statements += 1

    skill_rows: list[tuple[int, str, str]] = [
        (vaga.id, skill, slugify(skill))
        for vaga in vagas
        for skill in vaga.skills
    ]
    for batch in _chunks(skill_rows, SKILLS_BATCH_SIZE):
        values_sql = ",".join("(?,?,?)" for _ in batch)
        params = [item for row in batch for item in row]
        client.execute(
            f"INSERT OR IGNORE INTO vaga_skill (vaga_id, skill, skill_slug) VALUES {values_sql}",
            params,
        )
        statements += 1

    # Regrava FTS5 apenas para os IDs alterados
    for id_batch in _chunks(vaga_ids, DELETE_BATCH_SIZE):
        placeholders = ",".join("?" for _ in id_batch)
        client.execute(f"DELETE FROM vagas_fts WHERE rowid IN ({placeholders})", id_batch)
        statements += 1

    for batch in _chunks(vagas, FTS_BATCH_SIZE):
        values_sql = ",".join("(?,?,?,?,?)" for _ in batch)
        params = []
        for vaga in batch:
            params.extend((vaga.id, vaga.title, vaga.company, vaga.location, vaga.skills_text))
        client.execute(
            f"INSERT INTO vagas_fts (rowid, title, company, location, skills_text) VALUES {values_sql}",
            params,
        )
        statements += 1

    return statements


def sync_to_d1(
    client: D1Client,
    db_path: Path | str | None = None,
    *,
    full: bool = False,
    dry_run: bool = False,
    chunk_offset: int = 0,
    chunk_limit: int | None = None,
    snapshot_sha256: str | None = None,
) -> SyncResult:
    """Executa o sync incremental (ou completo) do SQLite local para o D1."""
    if chunk_offset < 0:
        raise ValueError("chunk_offset nao pode ser negativo.")
    if chunk_limit is not None and chunk_limit < 1:
        raise ValueError("chunk_limit deve ser maior que zero.")

    synced_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    local_vagas = load_derived_vagas(db_path)
    remote_ids = _get_remote_ids(client)
    last_synced_at = _get_remote_meta(client, "last_synced_at")
    mode = "full" if (full or not last_synced_at) else "incremental"

    to_upsert, to_delete = _select_delta(
        local_vagas,
        remote_ids,
        last_synced_at,
        full=full,
        chunk_offset=chunk_offset,
        chunk_limit=chunk_limit,
    )
    upserted_skills = sum(len(v.skills) for v in to_upsert)
    estimated_writes = (len(to_upsert) * 2) + upserted_skills + (len(to_delete) * 2)

    statements = 0
    if not dry_run:
        if to_delete:
            statements += _delete_ids(client, to_delete)
        if to_upsert:
            statements += _upsert_vagas(client, to_upsert)

        is_partial_chunk = chunk_limit is not None and (chunk_offset + len(to_upsert)) < len(local_vagas)
        if not is_partial_chunk:
            meta_entries = [
                ("last_synced_at", synced_at, synced_at),
                ("total_vagas", str(len(local_vagas)), synced_at),
            ]
            if snapshot_sha256:
                meta_entries.append(("snapshot_sha256", snapshot_sha256, synced_at))
            for chave, valor, atualizado_em in meta_entries:
                client.execute(
                    "INSERT INTO sync_meta (chave, valor, atualizado_em) VALUES (?, ?, ?) "
                    "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor, atualizado_em=excluded.atualizado_em",
                    [chave, valor, atualizado_em],
                )
                statements += 1

    return SyncResult(
        mode=mode,
        total_local=len(local_vagas),
        total_remote_before=len(remote_ids),
        upserted_vagas=len(to_upsert),
        upserted_skills=upserted_skills,
        deleted_vagas=len(to_delete),
        estimated_writes=estimated_writes,
        statements_executed=statements,
        dry_run=dry_run,
        synced_at=synced_at,
    )


def _sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    escaped = str(value).replace("'", "''")
    return f"'{escaped}'"


def export_seed_sql(
    output_path: Path,
    db_path: Path | str | None = None,
    *,
    chunk_offset: int = 0,
    chunk_limit: int | None = None,
    include_skills: bool = True,
    include_fts: bool = True,
) -> dict[str, int]:
    """Gera arquivo SQL derivado (sem `description`) para carga inicial via `wrangler d1 execute --file`."""
    vagas = load_derived_vagas(db_path)
    selected = vagas[chunk_offset : (chunk_offset + chunk_limit) if chunk_limit is not None else None]
    synced_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    skills_count = 0
    with open(output_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("-- Seed derivado publico para Cloudflare D1 (15 colunas, SEM description)\n")
        for batch in _chunks(selected, 50):
            tuples = [
                "(" + ",".join(_sql_literal(p) for p in vaga.to_row_params()) + ")"
                for vaga in batch
            ]
            fh.write(
                "INSERT OR REPLACE INTO vagas ("
                "id,source,external_id,title,company,area,area_slug,"
                "seniority,seniority_slug,location,regiao,polo,"
                "workplace_type,workplace_slug,workplace_declared,"
                "published_date,url,skills_json,skills_text,updated_at"
                ") VALUES " + ",".join(tuples) + ";\n"
            )
        if include_skills:
            skill_rows = [
                (vaga.id, skill, slugify(skill))
                for vaga in selected
                for skill in vaga.skills
            ]
            skills_count = len(skill_rows)
            for batch in _chunks(skill_rows, 200):
                tuples = [
                    f"({vid},{_sql_literal(skill)},{_sql_literal(sslug)})"
                    for vid, skill, sslug in batch
                ]
                fh.write(
                    "INSERT OR IGNORE INTO vaga_skill (vaga_id,skill,skill_slug) VALUES "
                    + ",".join(tuples)
                    + ";\n"
                )
        if include_fts:
            for batch in _chunks(selected, 100):
                ids_sql = ",".join(str(v.id) for v in batch)
                fh.write(f"DELETE FROM vagas_fts WHERE rowid IN ({ids_sql});\n")
                tuples = [
                    "("
                    + ",".join(
                        (
                            str(v.id),
                            _sql_literal(v.title),
                            _sql_literal(v.company),
                            _sql_literal(v.location),
                            _sql_literal(v.skills_text),
                        )
                    )
                    + ")"
                    for v in batch
                ]
                fh.write(
                    "INSERT INTO vagas_fts (rowid,title,company,location,skills_text) VALUES "
                    + ",".join(tuples)
                    + ";\n"
                )
        fh.write(
            "INSERT OR REPLACE INTO sync_meta (chave,valor,atualizado_em) VALUES "
            f"('last_synced_at',{_sql_literal(synced_at)},{_sql_literal(synced_at)}),"
            f"('total_vagas',{_sql_literal(str(len(vagas)))},{_sql_literal(synced_at)});\n"
        )
    return {"vagas": len(selected), "skills": skills_count}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=None, help="Arquivo SQLite local (padrao: data/vagas.db).")
    parser.add_argument("--full", action="store_true", help="Reenvia todas as vagas (carga inicial).")
    parser.add_argument("--dry-run", action="store_true", help="Calcula delta sem escrever no D1.")
    parser.add_argument("--chunk-offset", type=int, default=0, help="Deslocamento para carga inicial em lotes.")
    parser.add_argument("--chunk-limit", type=int, default=None, help="Limite de vagas por lote.")
    parser.add_argument("--snapshot-sha256", default=None, help="Hash SHA-256 opcional do snapshot de origem.")
    parser.add_argument("--local-sqlite", type=Path, default=None, help="Sincroniza para um SQLite local em vez da API REST.")
    parser.add_argument("--export-sql", type=Path, default=None, help="Exporta arquivo SQL derivado para wrangler d1 execute.")
    parser.add_argument("--account-id", default=os.getenv("CLOUDFLARE_ACCOUNT_ID", ""))
    parser.add_argument("--database-id", default=os.getenv("CLOUDFLARE_D1_DATABASE_ID", ""))
    parser.add_argument("--api-token", default=os.getenv("CLOUDFLARE_D1_API_TOKEN") or os.getenv("CLOUDFLARE_API_TOKEN", ""))
    args = parser.parse_args(argv)

    if args.export_sql is not None:
        summary = export_seed_sql(
            args.export_sql,
            args.db,
            chunk_offset=args.chunk_offset,
            chunk_limit=args.chunk_limit,
        )
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    if args.local_sqlite is not None:
        with LocalSqliteD1Client(args.local_sqlite) as client:
            result = sync_to_d1(
                client,
                args.db,
                full=args.full,
                dry_run=args.dry_run,
                chunk_offset=args.chunk_offset,
                chunk_limit=args.chunk_limit,
                snapshot_sha256=args.snapshot_sha256,
            )
    else:
        with CloudflareD1RestClient(args.account_id, args.database_id, args.api_token) as client:
            result = sync_to_d1(
                client,
                args.db,
                full=args.full,
                dry_run=args.dry_run,
                chunk_offset=args.chunk_offset,
                chunk_limit=args.chunk_limit,
                snapshot_sha256=args.snapshot_sha256,
            )

    print(json.dumps(asdict(result), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
