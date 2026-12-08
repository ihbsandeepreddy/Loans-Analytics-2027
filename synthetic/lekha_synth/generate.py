"""End-to-end: simulate -> reports -> plant -> render -> truth files."""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import __version__
from .anomalies import coverage, plant
from .config import Config
from .render import header_map, save_profile, slug, write_client_files
from .reports import build_reports, finalize
from .simulate import simulate


def _save_table(df: pd.DataFrame, path_no_ext: Path) -> str:
    try:
        df.to_parquet(path_no_ext.with_suffix(".parquet"), index=False)
        return path_no_ext.with_suffix(".parquet").name
    except (ImportError, ValueError):
        df.to_csv(path_no_ext.with_suffix(".csv"), index=False)
        return path_no_ext.with_suffix(".csv").name


def build(cfg: Config):
    """Return (clean_reports, planted_reports, truth, touched). No files written."""
    if cfg.plant and cfg.n_loans < 1000:
        raise ValueError("Planting anomalies needs at least 1,000 loans so every planter finds a fresh case; "
                         "use more loans or plant=False")
    world = simulate(cfg)
    clean = finalize(build_reports(world), cfg)
    if not cfg.plant:
        return clean, _sorted(clean), pd.DataFrame(columns=["case_id", "check_ref"]), set()
    planted, truth, touched = plant(clean, cfg)
    return clean, _sorted(planted), truth, touched


def _sorted(R):
    """Tape reports in as-on-date order (planting appends rows at the end)."""
    from .render import SPLIT_BY_DATE
    return {k: (v.sort_values("as_on_date", kind="stable").reset_index(drop=True) if k in SPLIT_BY_DATE else v)
            for k, v in R.items()}


def generate(cfg: Config, out_dir: str | Path, keep_clean: bool = False) -> dict:
    out = Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / "truth" / "standard").mkdir(parents=True)
    clean, planted, truth, touched = build(cfg)

    files, prof = write_client_files(planted, out, cfg)
    for rep, df in planted.items():
        _save_table(df, out / "truth" / "standard" / slug(rep))
    if keep_clean:
        (out / "truth" / "clean").mkdir()
        for rep, df in clean.items():
            _save_table(df, out / "truth" / "clean" / slug(rep))
    truth.to_csv(out / "truth" / "anomalies.csv", index=False)
    # Entities a planter changed beyond its recorded case (a customer, a GL product|date):
    # a check may legitimately flag them as a knock-on of a planted case.
    pd.DataFrame({"entity_id": sorted(touched)}).to_csv(out / "truth" / "touched.csv", index=False)
    coverage(truth).to_csv(out / "truth" / "coverage.csv", index=False)
    header_map(prof).to_csv(out / "truth" / "header_map.csv", index=False)
    save_profile(prof, out / "truth" / "render_profile.json")

    for f in files:
        f["sha256"] = hashlib.sha256((out / "client_files" / f["file"]).read_bytes()).hexdigest()
    cov = coverage(truth)
    manifest = {
        "generator": "lekha_synth", "version": __version__,
        "config": {k: str(v) for k, v in asdict(cfg).items()},
        "counts": {rep: len(df) for rep, df in planted.items()},
        "planted_cases": int(len(truth)), "checks_planted": int(truth.check_ref.nunique()) if len(truth) else 0,
        "coverage": cov.groupby(["sheet", "status"]).size().unstack(fill_value=0).to_dict(orient="index"),
        "client_files": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, default=str))
    return manifest
