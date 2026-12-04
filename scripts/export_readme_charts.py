"""Gera os SVGs do README a partir do banco consolidado."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from storage.database import read_connection
from scraper.charts import ChartJob, export_readme_charts


def _parse_iso_date(raw: str | date | None) -> date | None:
    if not raw:
        return None
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def load_chart_jobs(db_path: str | Path | None = None) -> list[ChartJob]:
    """Carrega apenas os campos usados pelos graficos."""
    with read_connection(db_path) as conn:
        vacancy_rows = conn.execute(
            "SELECT id, published_date, area FROM vagas"
        ).fetchall()
        skill_rows = conn.execute(
            """
            SELECT vt.vaga_id, t.nome
            FROM vaga_tecnologia vt
            JOIN tecnologias t ON t.id = vt.tecnologia_id
            """
        ).fetchall()

    skills_by_job: dict[int, list[str]] = defaultdict(list)
    for job_id, skill in skill_rows:
        skills_by_job[job_id].append(skill)

    return [
        ChartJob(
            published_date=_parse_iso_date(published_date),
            area=area,
            skills=tuple(skills_by_job[job_id]),
        )
        for job_id, published_date, area in vacancy_rows
    ]


def export_pages_charts(
    output_dir: Path, db_path: str | Path | None = None, *, dia: date | None = None,
) -> dict[str, Path]:
    """Exporta os tres SVGs estaveis usados pelo README."""
    jobs = load_chart_jobs(db_path)
    dia = dia or datetime.now(timezone(timedelta(hours=-3))).date()
    files = export_readme_charts(jobs, output_dir, reference_date=dia)
    if not files:
        raise ValueError("O banco nao contem vagas para gerar os graficos.")
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera os graficos SVG publicados no README."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Diretorio que recebera os SVGs.",
    )
    parser.add_argument("--db", type=Path, default=None, help="Caminho do SQLite.")
    parser.add_argument(
        "--dia", type=date.fromisoformat, default=None, metavar="AAAA-MM-DD",
        help="Dia limite do grafico, em Brasilia (padrao: hoje).",
    )
    args = parser.parse_args(argv)

    files = export_pages_charts(args.output_dir, args.db, dia=args.dia)
    for path in files.values():
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
