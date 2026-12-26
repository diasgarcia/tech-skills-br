"""Testes unitarios do sync incremental para o Cloudflare D1 (100% offline)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from unittest.mock import MagicMock

import pytest

from scripts.sync_d1 import (
    CloudflareD1RestClient,
    DERIVED_VAGAS_SQL,
    LocalSqliteD1Client,
    MAX_BIND_PARAMS,
    export_seed_sql,
    load_derived_vagas,
    sync_to_d1,
)
from storage.database import init_db

MIGRATION_0001 = (
    Path(__file__).resolve().parents[1] / "migrations" / "d1" / "0001_criar_tabelas_iniciais.sql"
)


def _criar_banco_origem(db_path: Path) -> None:
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    with conn:
        conn.execute(
            """
            INSERT INTO vagas (
                id, source, external_id, title, company, area, seniority,
                location, regiao, polo, workplace_type, workplace_declared,
                published_date, url, description, updated_at
            ) VALUES
                (1, 'gupy', 'g1', 'Desenvolvedor Python Júnior', 'Acme Tech',
                 'Backend', 'Júnior', 'São Paulo, SP', 'Sudeste', 'São Paulo',
                 'Remoto', 1, '2026-12-20', 'https://example.com/1',
                 'TEXTO_BRUTO_SECRETO_1', '2026-12-25 10:00:00'),
                (2, 'linkedin', 'l2', 'Estágio em Dados', 'Beta Corp',
                 'Data', 'Estágio', 'Curitiba, PR', 'Sul', 'Curitiba',
                 'Híbrido', 1, '2026-12-22', 'https://example.com/2',
                 'TEXTO_BRUTO_SECRETO_2', '2026-12-26 12:00:00')
            """
        )
        conn.execute(
            "INSERT INTO tecnologias (id, nome, grupo) VALUES (10, 'Python', 'Linguagens'), (11, 'SQL', 'Banco de Dados')"
        )
        conn.execute("INSERT INTO vaga_tecnologia (vaga_id, tecnologia_id) VALUES (1, 10), (1, 11), (2, 11)")
    conn.close()


def _criar_d1_local(d1_path: Path) -> LocalSqliteD1Client:
    client = LocalSqliteD1Client(d1_path)
    client.conn.executescript(MIGRATION_0001.read_text(encoding="utf-8"))
    return client


def test_consulta_derivada_nunca_seleciona_description():
    sql_lower = DERIVED_VAGAS_SQL.lower()

    assert "description" not in sql_lower


def test_load_derived_vagas_carrega_campos_derivados_sem_descricao(tmp_path):
    origem = tmp_path / "vagas.db"
    _criar_banco_origem(origem)

    vagas = load_derived_vagas(origem)

    assert len(vagas) == 2
    assert vagas[0].id == 1
    assert vagas[0].area_slug == "backend"
    assert vagas[0].workplace_slug == "remoto"
    assert vagas[0].seniority_slug == "junior"
    assert vagas[0].skills == ("Python", "SQL")
    assert json.loads(vagas[0].skills_json) == ["Python", "SQL"]
    assert all("TEXTO_BRUTO_SECRETO" not in str(v.to_row_params()) for v in vagas)


def test_sync_full_e_incremental_atualiza_apenas_delta_e_remove_deletadas(tmp_path):
    origem = tmp_path / "vagas.db"
    _criar_banco_origem(origem)
    client = _criar_d1_local(tmp_path / "d1.sqlite")

    first = sync_to_d1(client, origem, full=True, snapshot_sha256="a" * 64)
    conn = sqlite3.connect(origem)
    with conn:
        conn.execute("DELETE FROM vaga_tecnologia WHERE vaga_id = 1")
        conn.execute("DELETE FROM vagas WHERE id = 1")
        conn.execute(
            "UPDATE vagas SET title = 'Estágio em Engenharia de Dados', updated_at = '2099-01-01 00:00:00' WHERE id = 2"
        )
    conn.close()
    second = sync_to_d1(client, origem)
    rows_after = client.execute("SELECT id, title FROM vagas ORDER BY id")
    fts_hits = client.execute("SELECT rowid FROM vagas_fts WHERE vagas_fts MATCH ?", ["engenharia"])
    client.close()

    assert first.mode == "full"
    assert first.upserted_vagas == 2
    assert first.upserted_skills == 3
    assert second.mode == "incremental"
    assert second.upserted_vagas == 1
    assert second.deleted_vagas == 1
    assert rows_after == [{"id": 2, "title": "Estágio em Engenharia de Dados"}]
    assert fts_hits == [{"rowid": 2}]


def test_sync_dry_run_nao_escreve_no_d1(tmp_path):
    origem = tmp_path / "vagas.db"
    _criar_banco_origem(origem)
    client = _criar_d1_local(tmp_path / "d1.sqlite")

    result = sync_to_d1(client, origem, full=True, dry_run=True)
    rows = client.execute("SELECT id FROM vagas")
    client.close()

    assert result.dry_run is True
    assert result.upserted_vagas == 2
    assert result.statements_executed == 0
    assert rows == []


def test_export_seed_sql_gera_dump_executavel_sem_description(tmp_path):
    origem = tmp_path / "vagas.db"
    seed_sql = tmp_path / "seed.sql"
    _criar_banco_origem(origem)
    client = _criar_d1_local(tmp_path / "d1.sqlite")

    summary = export_seed_sql(seed_sql, origem)
    conteudo = seed_sql.read_text(encoding="utf-8")
    client.conn.executescript(conteudo)
    vagas_count = client.execute("SELECT COUNT(*) AS n FROM vagas")[0]["n"]
    fts_count = client.execute("SELECT COUNT(*) AS n FROM vagas_fts WHERE vagas_fts MATCH ?", ["python"])[0]["n"]
    client.close()

    assert summary == {"vagas": 2, "skills": 3}
    assert "TEXTO_BRUTO_SECRETO" not in conteudo
    assert "description" not in conteudo.lower().split("sem description", 1)[-1]
    assert vagas_count == 2
    assert fts_count == 1


def test_rest_client_rejeita_excesso_de_parametros_e_envia_payload_parametrizado():
    session = MagicMock()
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"success": True, "result": [{"success": True, "results": [{"n": 2}]}]}
    session.post.return_value = response
    client = CloudflareD1RestClient("acc-1", "db-1", "tok-1", session=session)

    rows = client.execute("SELECT COUNT(*) AS n FROM vagas WHERE id > ?", [0])

    assert rows == [{"n": 2}]
    assert session.post.call_count == 1
    with pytest.raises(ValueError, match="Excesso de parametros"):
        client.execute("SELECT 1", list(range(MAX_BIND_PARAMS + 1)))


def test_rest_client_falha_quando_credenciais_estao_vazias():
    with pytest.raises(ValueError, match="obrigatorios"):
        CloudflareD1RestClient("", "db", "tok")
