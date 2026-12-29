"""Remove do SQLite vagas que falham o recorte atual de tecnologia; --dry-run mostra a diferenca."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scraper.classifier import AreaClassifier, default_classifier  # noqa: E402
from storage.database import connect_sqlite, resolve_sqlite_path  # noqa: E402


@dataclass(frozen=True)
class PruneResult:
    vagas_antes: int
    vagas_depois: int
    removidas: int
    removidas_por_fonte: dict[str, int]
    removidas_por_area: dict[str, int]
    dry_run: bool


def prune_non_tech(
    db_path: Path | str | None = None,
    *,
    dry_run: bool = False,
    clf: AreaClassifier | None = None,
) -> PruneResult:
    classifier = clf or default_classifier()
    with closing(connect_sqlite(db_path)) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT id, source, area, title, description FROM vagas"
            ).fetchall()
            to_delete: list[int] = []
            by_source: Counter[str] = Counter()
            by_area: Counter[str] = Counter()

            for vid, source, area, title, description in rows:
                if not classifier.is_tech(title or "", description or ""):
                    to_delete.append(vid)
                    by_source[source or ""] += 1
                    by_area[area or ""] += 1

            if to_delete:
                conn.executemany(
                    "DELETE FROM vagas WHERE id = ?",
                    [(vid,) for vid in to_delete],
                )

            result = PruneResult(
                vagas_antes=len(rows),
                vagas_depois=len(rows) - len(to_delete),
                removidas=len(to_delete),
                removidas_por_fonte=dict(sorted(by_source.items())),
                removidas_por_area=dict(sorted(by_area.items())),
                dry_run=dry_run,
            )
            if dry_run:
                conn.rollback()
            else:
                conn.commit()
            return result
        except BaseException:
            conn.rollback()
            raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", help="Arquivo ou URL SQLite; respeita DATABASE_URL e VAGAS_DB.")
    parser.add_argument("--dry-run", action="store_true", help="Calcula remocoes e desfaz a transacao.")
    args = parser.parse_args(argv)
    print(f"Banco: {resolve_sqlite_path(args.db)}")
    result = prune_non_tech(args.db, dry_run=args.dry_run)
    print(json.dumps(asdict(result), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
