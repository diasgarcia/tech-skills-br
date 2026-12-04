"""Benchmark A/B somente leitura para validar grupos OR do LinkedIn.

Compara a uniao dos termos individuais de um grupo em `coletores.yml` com a
consulta booleana `OR` correspondente, medindo cobertura de `external_id` e
economia de requisicoes sem alterar o banco ou gerar CSVs.

Exemplos:
    python scripts/benchmark_linkedin_or.py --list
    python scripts/benchmark_linkedin_or.py --group 1 --max-pages 15 --delay 2.0
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scraper.config import Settings, load_linkedin_or_groups  # noqa: E402
from scraper.http_client import PoliteSession  # noqa: E402
from scraper.sources.linkedin import LinkedInSource  # noqa: E402


@dataclass(frozen=True)
class GroupComparison:
    consulta: str
    termos: tuple[str, ...]
    singles_ids: frozenset[str]
    combo_ids: frozenset[str]
    singles_requests: int
    combo_requests: int
    rate_limited: bool

    @property
    def covered(self) -> int:
        return len(self.singles_ids & self.combo_ids)

    @property
    def missing(self) -> int:
        return len(self.singles_ids - self.combo_ids)

    @property
    def extra(self) -> int:
        return len(self.combo_ids - self.singles_ids)

    @property
    def coverage_pct(self) -> float:
        if not self.singles_ids:
            return 100.0
        return 100.0 * self.covered / len(self.singles_ids)


def compare_group(
    consulta: str,
    termos: list[str],
    *,
    max_pages: int = 15,
    delay_seconds: float = 2.0,
) -> GroupComparison:
    settings = Settings(
        sources=["linkedin"],
        max_pages_per_term=max_pages,
        delay_seconds=delay_seconds,
        source_delays={"linkedin": delay_seconds},
    )
    singles_ids: set[str] = set()
    singles_requests = 0
    rate_limited = False

    with PoliteSession(
        user_agent=settings.user_agent,
        delay_seconds=delay_seconds,
        timeout_seconds=settings.timeout_seconds,
        max_retries=settings.max_retries,
        backoff_factor=settings.backoff_factor,
    ) as session:
        source = LinkedInSource(session, settings)
        for termo in termos:
            if session.rate_limited:
                rate_limited = True
                break
            jobs = source.fetch_term(termo)
            singles_ids.update(job.external_id for job in jobs)
        singles_requests = session.request_count
        rate_limited = rate_limited or session.rate_limited

    combo_ids: set[str] = set()
    combo_requests = 0
    with PoliteSession(
        user_agent=settings.user_agent,
        delay_seconds=delay_seconds,
        timeout_seconds=settings.timeout_seconds,
        max_retries=settings.max_retries,
        backoff_factor=settings.backoff_factor,
    ) as session:
        source = LinkedInSource(session, settings)
        jobs = source.fetch_term(consulta)
        combo_ids.update(job.external_id for job in jobs)
        combo_requests = session.request_count
        rate_limited = rate_limited or session.rate_limited

    return GroupComparison(
        consulta=consulta,
        termos=tuple(termos),
        singles_ids=frozenset(singles_ids),
        combo_ids=frozenset(combo_ids),
        singles_requests=singles_requests,
        combo_requests=combo_requests,
        rate_limited=rate_limited,
    )


def main(argv: list[str] | None = None) -> int:
    groups = load_linkedin_or_groups()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="Lista os grupos configurados e sai.")
    parser.add_argument(
        "--group", type=int, action="append", default=None,
        help="Indice (1..N) do grupo para testar; repita para varios.",
    )
    parser.add_argument("--max-pages", type=int, default=15)
    parser.add_argument("--delay", type=float, default=2.0)
    args = parser.parse_args(argv)

    if args.list or not args.group:
        for idx, group in enumerate(groups, 1):
            print(f"{idx:>2}. {group['consulta']}")
            print(f"    termos: {', '.join(group['termos'])}")
        return 0

    for idx in args.group:
        if idx < 1 or idx > len(groups):
            parser.error(f"Indice de grupo fora do intervalo 1..{len(groups)}: {idx}")
        group = groups[idx - 1]
        result = compare_group(
            str(group["consulta"]),
            [str(t) for t in group["termos"]],
            max_pages=args.max_pages,
            delay_seconds=args.delay,
        )
        aviso = " [429]" if result.rate_limited else ""
        print(
            f"[{idx}] {result.consulta}{aviso}\n"
            f"    individuais: {len(result.singles_ids)} vagas ({result.singles_requests} reqs)\n"
            f"    combinada:   {len(result.combo_ids)} vagas ({result.combo_requests} reqs)\n"
            f"    cobertura:   {result.covered}/{len(result.singles_ids)} ({result.coverage_pct:.1f}%) "
            f"| faltando={result.missing} | extras={result.extra}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
