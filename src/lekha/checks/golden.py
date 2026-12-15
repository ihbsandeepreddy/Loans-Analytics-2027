"""Score a check run against the synthetic generator's truth files.

``truth/anomalies.csv`` lists every planted case (check_ref, entity_id) and
``truth/touched.csv`` the entities planting changed as a knock-on. For each check:

* **found**: planted cases the check flagged. A case counts as found when its entity_id
  is the exception's ``entity_id`` or one of the LAN / customer / receipt fields in its
  details (a receipt-level check finds a LAN-level case through the receipt's LAN).
* **missed**: planted cases not flagged.
* **unexplained**: exceptions that are neither a planted case of the check nor a touched
  entity. On a clean book every exception is unexplained.

``ingest_synthetic`` loads a generator output folder (``client_files/``) into an
engagement, so a synthetic book can be run end to end.

``python -m lekha.checks.golden <engagement> <truth_dir> [--run-id ID]`` prints the table.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq

_LINK_FIELDS = ("lan", "customer_id", "receipt_no", "utr_no", "report_name", "voucher_no")


@dataclass
class CheckScore:
    ref: str
    planted: set[str] = field(default_factory=set)
    found: set[str] = field(default_factory=set)
    flagged: int = 0
    unexplained: set[str] = field(default_factory=set)

    @property
    def missed(self) -> set[str]:
        return self.planted - self.found


def _read_csv(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def score_rows(exceptions: list[dict], truth_dir: Path) -> dict[str, CheckScore]:
    truth_dir = Path(truth_dir)
    planted: dict[str, set[str]] = {}
    for r in _read_csv(truth_dir / "anomalies.csv"):
        planted.setdefault(r["check_ref"], set()).add(r["entity_id"])
    touched = {r["entity_id"] for r in _read_csv(truth_dir / "touched.csv")}
    all_planted = set().union(*planted.values()) if planted else set()
    out: dict[str, CheckScore] = {}
    for ref, ids in planted.items():
        out[ref] = CheckScore(ref, planted=set(ids))
    for x in exceptions:
        ref = x["check_ref"]
        s = out.setdefault(ref, CheckScore(ref))
        s.flagged += 1
        keys = {str(x["entity_id"])}
        if x.get("details"):
            try:
                det = json.loads(x["details"])
            except ValueError:
                det = {}
            keys |= {str(det[k]) for k in _LINK_FIELDS if det.get(k) is not None}
        hit = keys & s.planted
        s.found |= hit
        if not hit and not (keys & touched) and not (keys & all_planted):
            s.unexplained.add(str(x["entity_id"]))
    return out


_FILE = re.compile(r"(.*?)(?:_(\d{8}))?\.\w+$")


def ingest_synthetic(synth_dir: Path, engagement, pii_key: bytes, default_tape: date | None = None):
    """Load every file in ``<synth_dir>/client_files`` into ``engagement``.

    The report comes from ``truth/render_profile.json`` (client report name to A24 name) and
    the tape date from the ``_YYYYMMDD`` file-name suffix, else ``default_tape`` (the
    generator's period end). Returns the load records.
    """
    from lekha.intake import ingest_file

    synth_dir = Path(synth_dir)
    prof = json.loads((synth_dir / "truth" / "render_profile.json").read_text(encoding="utf-8"))
    by_client = {v["client_report_name"]: k for k, v in prof.items()}
    recs = []
    for f in sorted((synth_dir / "client_files").iterdir()):
        m = _FILE.match(f.name)
        if not m:
            continue
        name, d = m.group(1), m.group(2)
        if d:
            tape = date(int(d[:4]), int(d[4:6]), int(d[6:]))
        else:
            tape = default_tape or date(2026, 12, 31)
        recs.append(
            ingest_file(
                engagement, f, tape, report=by_client.get(name), pii_key=pii_key, refresh=False
            )
        )
    from lekha.storage.catalog import refresh_catalog

    refresh_catalog(engagement)
    return recs


def score_run(results_dir: Path, truth_dir: Path) -> dict[str, CheckScore]:
    t = pq.read_table(Path(results_dir) / "exceptions.parquet")
    return score_rows(t.to_pylist(), truth_dir)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m lekha.checks.golden")
    ap.add_argument("engagement")
    ap.add_argument("truth_dir")
    ap.add_argument("--run-id")
    a = ap.parse_args(argv)
    res = Path(a.engagement) / "results"
    if a.run_id:
        run_dir = res / f"run_id={a.run_id}"
    else:
        run_dir = max(res.glob("run_id=*"), key=lambda p: p.stat().st_mtime)
    scores = score_run(run_dir, Path(a.truth_dir))
    runs = {r["check_ref"]: r for r in pq.read_table(run_dir / "check_runs.parquet").to_pylist()}
    print(f"{'ref':8} {'status':28} {'flag':>5} {'plant':>5} {'found':>5} {'unexp':>5}  missed")
    for ref in sorted(set(scores) | set(runs)):
        s = scores.get(ref, CheckScore(ref))
        st = runs.get(ref, {}).get("status", "-")
        miss = ",".join(sorted(s.missed))[:60]
        print(
            f"{ref:8} {st:28} {s.flagged:5} {len(s.planted):5} {len(s.found):5} "
            f"{len(s.unexplained):5}  {miss}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
