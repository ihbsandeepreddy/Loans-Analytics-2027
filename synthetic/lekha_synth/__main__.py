"""CLI: python -m lekha_synth --loans 3000 --seed 7 --out out/synthetic"""
from __future__ import annotations

import argparse
from datetime import date

from .config import Config
from .generate import generate


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lekha_synth", description=__doc__)
    ap.add_argument("--loans", type=int, default=3000, help="number of loans to simulate (default 3000)")
    ap.add_argument("--seed", type=int, default=2027)
    ap.add_argument("--out", default="out/synthetic", help="output folder (replaced if it exists)")
    ap.add_argument("--period-start", type=date.fromisoformat, default=date(2026, 7, 1))
    ap.add_argument("--period-end", type=date.fromisoformat, default=date(2026, 12, 31))
    ap.add_argument("--profile", default="client_a", help="client style profile name; changes aliases and formats")
    ap.add_argument("--no-anomalies", action="store_true", help="write the clean book only")
    ap.add_argument("--keep-clean", action="store_true", help="also save the clean standard tables in truth/clean")
    a = ap.parse_args(argv)
    cfg = Config(seed=a.seed, n_loans=a.loans, period_start=a.period_start, period_end=a.period_end,
                 profile=a.profile, plant=not a.no_anomalies)
    m = generate(cfg, a.out, keep_clean=a.keep_clean)
    print(f"Wrote {len(m['client_files'])} client files, {m['planted_cases']} planted cases "
          f"covering {m['checks_planted']} checks to {a.out}")


if __name__ == "__main__":
    main()
