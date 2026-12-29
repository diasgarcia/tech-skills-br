from contextlib import closing

from scripts.prune_non_tech import prune_non_tech
from storage.database import connect_sqlite, init_db


def _seed_db(tmp_path):
    db = tmp_path / "vagas.db"
    init_db(db)
    with closing(connect_sqlite(db)) as conn, conn:
        conn.execute(
            "INSERT INTO vagas (source, external_id, title, area, description) VALUES (?, ?, ?, ?, ?)",
            ("linkedin", "1", "Desenvolvedor Python Júnior", "Backend", "APIs em Python e SQL."),
        )
        conn.execute(
            "INSERT INTO vagas (source, external_id, title, area, description) VALUES (?, ?, ?, ?, ?)",
            ("linkedin", "2", "MSO - Inspetor(a) de Solda N1 LP/PM Escalador - Offshore", "Service Desk / Help Desk", "Caldeiraria e soldagem."),
        )
        conn.execute(
            "INSERT INTO vagas (source, external_id, title, area, description) VALUES (?, ?, ?, ?, ?)",
            ("vagas", "3", "Analista de Desenvolvimento de Embalagem Jr", "Engenharia de Software", "Farmácia e normas ANVISA."),
        )
    return db


def test_prune_non_tech_dry_run_preserva_banco(tmp_path):
    db = _seed_db(tmp_path)

    res = prune_non_tech(db, dry_run=True)

    assert res.vagas_antes == 3
    assert res.removidas == 2
    assert res.vagas_depois == 1
    assert res.dry_run is True
    with closing(connect_sqlite(db, read_only=True)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM vagas").fetchone()[0] == 3


def test_prune_non_tech_remove_vagas_fora_de_ti(tmp_path):
    db = _seed_db(tmp_path)

    res = prune_non_tech(db, dry_run=False)

    assert res.removidas == 2
    assert res.vagas_depois == 1
    assert res.removidas_por_fonte == {"linkedin": 1, "vagas": 1}
    with closing(connect_sqlite(db, read_only=True)) as conn:
        titulos = [r[0] for r in conn.execute("SELECT title FROM vagas").fetchall()]
    assert titulos == ["Desenvolvedor Python Júnior"]
