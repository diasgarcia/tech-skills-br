"""Monta os arquivos locais do Pages a partir do build Angular; o workflow decide quando gerar os graficos."""

import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
DIST_DIR = ROOT / "site" / "dist" / "tech-skills-br" / "browser"
API_FILES = ("resumo.json", "areas.json", "tecnologias.json", "vagas.json", "vagas-recentes.json")
API_SUBDIRS = ("fontes", "areas", "modalidades", "senioridades")


def build_pages(output: Path, *, dist_dir: Path = DIST_DIR) -> None:
    api_dir = dist_dir / "api"
    inputs = [dist_dir / "index.html", *(api_dir / name for name in API_FILES)]
    missing = [str(path) for path in inputs if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Arquivos do site ausentes: {', '.join(missing)}")
    output.mkdir(parents=True, exist_ok=True)
    (output / "assets").mkdir(exist_ok=True)
    for stale in output.iterdir():
        if stale.is_file():
            stale.unlink()
    for item in dist_dir.iterdir():
        if item.is_file():
            shutil.copyfile(item, output / item.name)
        elif item.is_dir():
            dst_dir = output / item.name
            if item.name == "api":
                for subdir in API_SUBDIRS:
                    dst_sub = dst_dir / subdir
                    if dst_sub.is_dir():
                        for stale in dst_sub.glob("*.json"):
                            stale.unlink()
            shutil.copytree(item, dst_dir, dirs_exist_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    parser.add_argument("--dist", type=Path, default=DIST_DIR)
    args = parser.parse_args(argv)
    build_pages(args.output, dist_dir=args.dist)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
