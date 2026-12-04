from contextlib import closing
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from storage.database import connect_sqlite, init_db
from scripts.export_seed import exportar_seed


def test_exportar_seed_gera_csv_corretamente():
    with TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        db_file = tmp_path / "test.db"
        output_csv = tmp_path / "seed.csv"

        init_db(db_file)
        with closing(connect_sqlite(db_file)) as conn, conn:
            t1_id = conn.execute(
                "INSERT INTO tecnologias (nome, grupo) VALUES (?, ?)",
                ("Python", "linguagens"),
            ).lastrowid
            t2_id = conn.execute(
                "INSERT INTO tecnologias (nome, grupo) VALUES (?, ?)",
                ("Docker", "cloud_devops"),
            ).lastrowid
            v1_id = conn.execute(
                """
                INSERT INTO vagas (
                    source, external_id, title, company, location,
                    workplace_type, workplace_declared, area
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("gupy", "101", "Dev Python Jr", "Empresa X", "São Paulo, SP", "Presencial", 1, "Backend"),
            ).lastrowid
            conn.executemany(
                "INSERT INTO vaga_tecnologia (vaga_id, tecnologia_id) VALUES (?, ?)",
                [(v1_id, t1_id), (v1_id, t2_id)],
            )

        resultado = exportar_seed(db_path=db_file, output_csv=output_csv)

        with open(output_csv, encoding="utf-8-sig") as fh:
            reader = list(csv.DictReader(fh))

        assert resultado["total_vagas"] == 1
        assert output_csv.exists()
        assert len(reader) == 1
        assert reader[0]["source"] == "gupy"
        assert reader[0]["title"] == "Dev Python Jr"
        assert reader[0]["skills"] == "Docker, Python"
        assert reader[0]["workplace_type"] == "Presencial"
        assert reader[0]["workplace_declared"] == "1"
