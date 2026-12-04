"""Gera um relatorio consolidado completo da base de dados (SQLite).

Exemplos de uso:
    python scripts/report_db.py                  # exibe resumo no terminal e salva relatorio MD
    python scripts/report_db.py --db data/vagas.db
    python scripts/report_db.py --no-export       # apenas exibe no terminal
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storage.database import database_url, read_connection, url_sem_senha
from scraper.config import DEFAULT_OUTPUT_DIR, PROJECT_ROOT


def _bar(percent: float, width: int = 20) -> str:
    filled = round(percent / 100 * width)
    return "#" * filled + "." * (width - filled)


def _format_iso_date(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return None


def generate_db_report(
    db_path: Path | str | None = None,
    export_md: bool = True,
    *,
    dia: date | None = None,
) -> str:
    lines: list[str] = []
    gerado_em = datetime.now(timezone(timedelta(hours=-3)))
    dia = dia or gerado_em.date()

    with read_connection(db_path) as conn:
        total_vagas = conn.execute("SELECT COUNT(id) FROM vagas").fetchone()[0] or 0
        if total_vagas == 0:
            print("O banco de dados está vazio. Nenhuma vaga cadastrada.")
            return ""

        novas_no_dia = conn.execute(
            "SELECT COUNT(id) FROM vagas WHERE date(created_at, '-3 hours') = ?",
            (dia.isoformat(),),
        ).fetchone()[0] or 0

        min_raw, max_raw = conn.execute(
            "SELECT MIN(published_date), MAX(published_date) FROM vagas"
        ).fetchone()
        min_fmt = _format_iso_date(min_raw)
        max_fmt = _format_iso_date(max_raw)
        periodo_str = (
            f"{min_fmt} até {max_fmt}"
            if min_fmt and max_fmt
            else "Sem data informada"
        )

        area_counts = conn.execute(
            "SELECT area, COUNT(id) AS total FROM vagas GROUP BY area ORDER BY total DESC"
        ).fetchall()

        regiao_counts = conn.execute(
            "SELECT COALESCE(regiao, 'Não informado'), COUNT(id) AS total "
            "FROM vagas GROUP BY regiao ORDER BY total DESC"
        ).fetchall()

        polo_counts = conn.execute(
            "SELECT polo, COUNT(id) AS total FROM vagas "
            "WHERE polo IS NOT NULL AND polo != '' AND polo != 'Não informado' "
            "GROUP BY polo ORDER BY total DESC LIMIT 10"
        ).fetchall()

        modalidade_counts = conn.execute(
            "SELECT COALESCE(workplace_type, 'Não informado'), COUNT(id) AS total "
            "FROM vagas GROUP BY workplace_type ORDER BY total DESC"
        ).fetchall()

        seniority_counts = conn.execute(
            "SELECT COALESCE(seniority, 'Não informado'), COUNT(id) AS total "
            "FROM vagas GROUP BY seniority ORDER BY total DESC"
        ).fetchall()

        source_counts = conn.execute(
            "SELECT source, COUNT(id) AS total FROM vagas GROUP BY source ORDER BY total DESC"
        ).fetchall()

        tech_counts = conn.execute(
            """
            SELECT t.nome, COUNT(vt.vaga_id) AS total
            FROM tecnologias t
            JOIN vaga_tecnologia vt ON t.id = vt.tecnologia_id
            GROUP BY t.nome
            ORDER BY total DESC
            LIMIT 20
            """
        ).fetchall()

        company_counts = conn.execute(
            "SELECT company, COUNT(id) AS total FROM vagas "
            "WHERE company IS NOT NULL AND company != '' "
            "GROUP BY company ORDER BY total DESC LIMIT 10"
        ).fetchall()

    now_str = gerado_em.strftime("%d/%m/%Y %H:%M")
    header = (
        "=" * 68 + "\n"
        f"  RELATÓRIO CONSOLIDADO DO BANCO DE DADOS -- {total_vagas} VAGAS TOTAIS\n"
        f"  Gerado em: {now_str} (Brasília) | Período: {periodo_str}\n"
        f"  Novas no dia ({dia:%d/%m/%Y}, Brasília): {novas_no_dia}\n"
        f"  Banco: {url_sem_senha(database_url(db_path))}\n"
        + "=" * 68
    )
    print(header)

    lines.append(f"# Relatório Consolidado da Base de Vagas ({total_vagas} vagas)")
    lines.append("")
    lines.append(f"- **Data de geração:** {now_str} (Brasília)")
    lines.append(f"- **Período coberto:** {periodo_str}")
    lines.append(f"- **Total de vagas consolidadas:** {total_vagas}")
    lines.append(f"- **Vagas novas no dia ({dia:%d/%m/%Y}, Brasília):** {novas_no_dia}")
    lines.append("")
    lines.append("Os resultados descrevem os anúncios coletados. As menções identificadas não representam toda a demanda do mercado nem o número de contratações.\n")

    print("\n[RANKING DE ÁREAS DE TECNOLOGIA]")
    lines.append("## Ranking de Áreas de Tecnologia\n")
    lines.append("| Posição | Área | Vagas | % | Gráfico |")
    lines.append("|---|---|---|---|---|")
    for pos, (area, count) in enumerate(area_counts, start=1):
        pct = round(100 * count / total_vagas, 1)
        bar = _bar(pct)
        print(f"  {pos:2d}. {area:<20} {count:4d} vagas ({pct:5.1f}%) {bar}")
        lines.append(f"| {pos} | {area} | {count} | {pct}% | {bar} |")

    print("\n[DISTRIBUIÇÃO POR MACRORREGIÃO]")
    lines.append("\n## Distribuição por Macrorregião\n")
    lines.append("| Região | Vagas | % | Gráfico |")
    lines.append("|---|---|---|---|")
    for reg, count in regiao_counts:
        pct = round(100 * count / total_vagas, 1)
        bar = _bar(pct)
        print(f"  - {reg:<20} {count:4d} vagas ({pct:5.1f}%) {bar}")
        lines.append(f"| {reg} | {count} | {pct}% | {bar} |")

    if polo_counts:
        print("\n[TOP 10 POLOS TECNOLÓGICOS REGIONAIS]")
        lines.append("\n## Top 10 Polos Tecnológicos Regionais\n")
        lines.append("| Posição | Polo | Vagas | % | Gráfico |")
        lines.append("|---|---|---|---|---|")
        for pos, (polo, count) in enumerate(polo_counts, start=1):
            pct = round(100 * count / total_vagas, 1)
            bar = _bar(pct)
            print(f"  {pos:2d}. {polo:<20} {count:4d} vagas ({pct:5.1f}%) {bar}")
            lines.append(f"| {pos} | {polo} | {count} | {pct}% | {bar} |")

    print("\n[DISTRIBUIÇÃO POR MODALIDADE DE TRABALHO]")
    lines.append("\n## Distribuição por Modalidade de Trabalho\n")
    lines.append("| Modalidade | Vagas | % | Gráfico |")
    lines.append("|---|---|---|---|")
    for mod, count in modalidade_counts:
        pct = round(100 * count / total_vagas, 1)
        bar = _bar(pct)
        print(f"  - {mod:<20} {count:4d} vagas ({pct:5.1f}%) {bar}")
        lines.append(f"| {mod} | {count} | {pct}% | {bar} |")

    print("\n[DISTRIBUIÇÃO POR NÍVEL DE ENTRADA]")
    lines.append("\n## Distribuição por Nível de Entrada\n")
    lines.append("| Senioridade | Vagas | % |")
    lines.append("|---|---|---|")
    for sen, count in seniority_counts:
        pct = round(100 * count / total_vagas, 1)
        print(f"  - {sen:<20} {count:4d} vagas ({pct:5.1f}%)")
        lines.append(f"| {sen} | {count} | {pct}% |")

    print("\n[DISTRIBUIÇÃO POR PORTAL / FONTE]")
    lines.append("\n## Distribuição por Portal de Origem\n")
    lines.append("| Portal | Vagas | % |")
    lines.append("|---|---|---|")
    for src, count in source_counts:
        pct = round(100 * count / total_vagas, 1)
        print(f"  - {src:<20} {count:4d} vagas ({pct:5.1f}%)")
        lines.append(f"| {src} | {count} | {pct}% |")

    if tech_counts:
        print("\n[TOP 20 TECNOLOGIAS MAIS CITADAS NOS ANÚNCIOS]")
        lines.append("\n## Top 20 Tecnologias Mais Citadas nos Anúncios\n")
        lines.append("| Posição | Tecnologia | Anúncios com menção identificada |")
        lines.append("|---|---|---|")
        for pos, (tech, count) in enumerate(tech_counts, start=1):
            print(f"  {pos:2d}. {tech:<20} {count:4d} citações")
            lines.append(f"| {pos} | {tech} | {count} |")

    if company_counts:
        print("\n[TOP 10 EMPRESAS CONTRATANDO]")
        lines.append("\n## Top 10 Empresas com Mais Vagas\n")
        lines.append("| Empresa | Vagas |")
        lines.append("|---|---|")
        for company, count in company_counts:
            print(f"  - {company:<30} {count:4d} vagas")
            lines.append(f"| {company} | {count} |")

    print("\n" + "=" * 68)

    md_content = "\n".join(lines)
    if export_md:
        output_dir = DEFAULT_OUTPUT_DIR
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = gerado_em.strftime("%Y%m%d_%H%M%S")

        report_path = output_dir / f"relatorio_banco_consolidado_{stamp}.md"
        report_path.write_text(md_content, encoding="utf-8")
        print("\nArquivos gerados:")
        print(f"  - Relatório Markdown: {report_path}")

        docs_reports_dir = PROJECT_ROOT / "docs" / "relatorios"
        docs_reports_dir.mkdir(parents=True, exist_ok=True)
        docs_md_path = docs_reports_dir / "relatorio_banco_consolidado.md"
        docs_md_path.write_text(md_content, encoding="utf-8")
        print(f"  - Snapshot Docs: {docs_md_path}")

    return md_content


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera relatorio estatistico consolidado do banco de dados de vagas."
    )
    parser.add_argument(
        "--db", default=None, help="Caminho do SQLite."
    )
    parser.add_argument(
        "--dia", type=date.fromisoformat, default=None, metavar="AAAA-MM-DD",
        help="Dia para contar as vagas novas, no horario de Brasilia (padrao: hoje).",
    )
    parser.add_argument(
        "--no-export", action="store_true", help="Nao grava o arquivo Markdown em output/."
    )
    args = parser.parse_args(argv)

    generate_db_report(
        db_path=args.db,
        export_md=not args.no_export,
        dia=args.dia,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
