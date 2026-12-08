"""Generate check specs and reference files from the audit program workbook.

    python -m check_spec.generate path/to/V2_NBFCs_..._MasterFile.xlsx

Reads sheets A20 and A21 (procedures), A24 (reports) and A25 (column
dictionary), merges the hand-written annotations in ``annotations.py`` and
writes:

    checks/reference/a25_columns.yaml
    checks/reference/a24_reports.yaml
    checks/a20/<ref>_<title>.yaml   (142)
    checks/a21/<ref>_<title>.yaml   (66)

The workbook is not committed. Re-running overwrites the spec files, so once
specs are reviewed by hand, edit the YAML and stop regenerating (or move the
edit into annotations.py first).
"""
from __future__ import annotations

import re
import sys
import warnings
from pathlib import Path

import yaml

from .annotations import (
    ANNOTATIONS,
    COLUMN_FIXUPS,
    NON_A24_SOURCES,
    PARAMS,
    PERIOD_QUALIFIERS,
    SOURCE_FIXUPS,
)
from .model import CheckSpec

CHECKS_DIR = Path(__file__).resolve().parents[2]


def existing_impl(sheet: str, fname: str, kind: str) -> dict:
    """The impl block: an implementation file already next to the spec wins (so regenerating
    keeps implemented checks), else the annotated kind with status planned."""
    for ext, k in (("sql", "sql"), ("py", "python")):
        if (CHECKS_DIR / sheet / f"{fname}.{ext}").exists():
            return {"kind": k, "file": f"checks/{sheet}/{fname}.{ext}", "status": "implemented"}
    ext = "sql" if kind == "sql" else "py"
    return {"kind": kind, "file": f"checks/{sheet}/{fname}.{ext}", "status": "planned"}


REF_RE = re.compile(r"^[A-Z]{2,3}-\d{2}$")
REF_IN_TEXT = re.compile(r"\b([A-Z]{2,3}-\d{2})\b")

AUTOMATION = {"F": "full", "P": "parameterised", "A": "assisted", "M": "manual_heavy"}
REASONS = {
    "pol": "policy_threshold",
    "mat": "materiality",
    "ext": "external_evidence",
    "doc": "documentary_approval",
    "acc": "accounting_judgment",
    "mod": "model_assumptions",
    "inv": "investigative_review",
    "reg": "regulatory_interpretation",
}
ALL_ASSERTIONS = ["OCC", "COM", "ACC", "COF", "CLS", "EXS", "R&O", "VAL"]
AMOUNT_PREFERENCE = [
    "outstanding_principal",
    "ead_amount",
    "disbursed_amount",
    "write_off_amount",
    "receipt_amount",
    "transaction_amount",
    "sanction_amount",
    "provision_amount",
]


def _clean(v) -> str:
    return " ".join(str(v).split()) if v is not None else ""


def _slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return s[:40].rstrip("_")


def spec_filename(ref: str, title: str) -> str:
    return f"{ref.lower().replace('-', '_')}_{_slug(title)}"


# A21 "Builds On" and A25 "Used In" still use the old DC- prefix for the
# Data Completeness & Integrity group, which A20 now numbers DCI-.
LEGACY_PREFIX = {"DC": "DCI"}


def normalise_ref(ref: str) -> str:
    ref = ref.strip()
    prefix, _, num = ref.partition("-")
    return f"{LEGACY_PREFIX.get(prefix, prefix)}-{num}" if num else ref


def parse_annotations() -> dict[str, dict]:
    out = {}
    for line in ANNOTATIONS.strip().splitlines():
        ref, entity, kind, auto, reasons, note = (p.strip() for p in line.split("|", 5))
        out[ref] = {
            "entity": entity,
            "kind": kind,
            "automation": AUTOMATION[auto],
            "reasons": [REASONS[r] for r in reasons.split(",") if r],
            "note": note or None,
        }
    return out


def read_sheet(wb, name: str) -> list[list]:
    return [list(r) for r in wb[name].iter_rows(values_only=True)]


def build_dictionary(wb) -> dict:
    rows = read_sheet(wb, "A25")
    hdr = next(i for i, r in enumerate(rows) if r[2] == "Standard Column Name")
    cols: dict[str, dict] = {}
    for r in rows[hdr + 1 :]:
        report, name, typ, desc, aliases, req, scope, used = r[1:9]
        if not name or not typ:
            continue
        c = cols.setdefault(
            name,
            {"type": typ, "description": _clean(desc), "aliases": [], "reports": {}, "used_in": [], "type_conflicts": []},
        )
        for u in str(used or "").split(","):
            u = normalise_ref(u) if u.strip() else ""
            if u and u not in c["used_in"]:
                c["used_in"].append(u)
        if typ != c["type"] and typ not in c["type_conflicts"]:
            c["type_conflicts"].append(typ)
        for a in str(aliases or "").split(","):
            a = a.strip()
            if a and a not in c["aliases"]:
                c["aliases"].append(a)
        c["reports"][report] = {"required": req, "scope": scope}
    for c in cols.values():
        if not c["type_conflicts"]:
            del c["type_conflicts"]
    return dict(sorted(cols.items()))


def build_reports(wb) -> dict:
    rows = read_sheet(wb, "A24")
    hdr = next(i for i, r in enumerate(rows) if r[1] == "Report (standard name)")
    reps = {}
    for r in rows[hdr + 1 :]:
        if not r[1]:
            continue
        reps[_clean(r[1])] = {
            "purpose": _clean(r[2]),
            "client_variants": [x.strip() for x in str(r[3] or "").split(",") if x.strip()],
            "in_a24": True,
        }
    for name, note in NON_A24_SOURCES.items():
        reps[name] = {"purpose": note, "client_variants": [], "in_a24": False}
    return reps


def parse_sources(raw: str) -> list[dict]:
    out: list[dict] = []
    for part in re.split(r",(?![^()]*\))", raw):
        part = part.strip()
        if not part:
            continue
        if part in SOURCE_FIXUPS:
            items = SOURCE_FIXUPS[part]
        else:
            m = re.match(r"^(.*?)\s*\((.+)\)$", part)
            if m:
                items = [(m.group(1).strip(), PERIOD_QUALIFIERS[m.group(2).strip()])]
            else:
                items = [(part, None)]
        for name, periods in items:
            entry = {"name": name}
            if periods and periods != ["current"]:
                entry["periods"] = periods
            if not any(e["name"] == name for e in out):
                out.append(entry)
    return out


def parse_columns(raw: str, dictionary: dict) -> tuple[list, list, list, list]:
    cols, derived, new, selectors = [], [], [], []
    for c in raw.split(","):
        c = c.strip()
        if not c:
            continue
        if c in dictionary:
            target, bucket = c, cols
        elif c in COLUMN_FIXUPS:
            target, kind = COLUMN_FIXUPS[c]
            bucket = {"derived": derived, "new": new, "selector": selectors}[kind]
        else:
            raise SystemExit(f"Unknown column {c!r}: add it to COLUMN_FIXUPS")
        if target not in bucket:
            bucket.append(target)
    return cols, derived, new, selectors


def pick_amount(cols: list[str], dictionary: dict) -> str | None:
    for c in AMOUNT_PREFERENCE:
        if c in cols:
            return c
    for c in cols:
        if dictionary.get(c, {}).get("type") == "Amount":
            return c
    return None


def build_specs(wb, dictionary: dict) -> list[dict]:
    ann = parse_annotations()
    specs = []
    for sheet in ("A20", "A21"):
        rows = read_sheet(wb, sheet)
        hdr_idx = next(i for i, r in enumerate(rows) if r[2] == "Ref")
        hdr = [_clean(h) for h in rows[hdr_idx]]
        ix = {h: i for i, h in enumerate(hdr)}
        for rowno, r in enumerate(rows, start=1):
            if rowno <= hdr_idx + 1 or not (isinstance(r[2], str) and REF_RE.match(r[2])):
                continue
            ref = r[ix["Ref"]]
            a = ann.pop(ref)
            group = _clean(r[ix["Header"]])
            title = _clean(r[ix["Sub Header"]])
            proc = _clean(r[ix["Analytic Procedure (how to analyse)"]])
            cols, derived, new, selectors = parse_columns(
                str(r[ix["Columns Used (standard names)"]]), dictionary
            )
            raw_src = _clean(r[ix["Data Source"]])
            asserts = [x.strip() for x in str(r[ix["Assertions"]]).split(",")]
            if asserts == ["All"]:
                asserts = list(ALL_ASSERTIONS)
            builds = []
            if sheet == "A21":
                b = _clean(r[ix["Builds On (Basic Ref)"]])
                builds = ["ALL"] if b == "All" else [normalise_ref(x) for x in b.split(",") if x.strip()]
            supporting = sorted(
                n for n, c in dictionary.items() if ref in c["used_in"] and n not in cols
            )
            related = [x for x in dict.fromkeys(REF_IN_TEXT.findall(proc)) if x != ref and x not in builds]
            kind = a["kind"]
            fname = spec_filename(ref, title)
            params = {
                k: {"default": d, "unit": u, "source": s, **({"note": n} if n else {})}
                for k, (d, u, s, n) in PARAMS.get(ref, {}).items()
            }
            spec = {
                "ref": ref,
                "source_sheet": sheet,
                "source_row": rowno,
                "group": group,
                "group_code": ref.split("-")[0],
                "title": title,
                "procedure": proc,
                "priority": r[ix["Priority"]],
                "frequency": r[ix["Frequency"]],
                "assertions": asserts,
                "reports": parse_sources(raw_src),
                "data_source_raw": raw_src,
                "columns": cols,
                "supporting_columns": supporting,
                "derived_columns": derived,
                "new_columns": new,
                "column_selectors": selectors,
                "builds_on": builds,
                "related": related,
                "params": params,
                "severity": {},
                "impl": existing_impl(sheet.lower(), fname, kind),
                "entity": a["entity"],
                "amount_at_risk": pick_amount(cols, dictionary),
                "judgment": {
                    "required": a["automation"] in ("assisted", "manual_heavy"),
                    "automation": a["automation"],
                    "reasons": a["reasons"],
                    **({"note": a["note"]} if a["note"] else {}),
                },
                "spec_status": "draft",
            }
            for k in ("supporting_columns", "derived_columns", "new_columns", "column_selectors", "related"):
                if not spec[k]:
                    del spec[k]
            CheckSpec.model_validate(spec)  # fail fast
            specs.append(spec)
    if ann:
        raise SystemExit(f"Annotations for refs not in the workbook: {sorted(ann)}")
    return specs


class _Dumper(yaml.SafeDumper):
    pass


def _str_rep(dumper, data):
    if len(data) > 90:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=">")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_rep)


def dump(obj) -> str:
    return yaml.dump(obj, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=88)


HEADER = "# Generated from the audit program workbook by check_spec.generate; reviewed edits welcome.\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    import openpyxl

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(argv[0], data_only=True, read_only=True)
    dictionary = build_dictionary(wb)
    reports = build_reports(wb)
    ref_dir = CHECKS_DIR / "reference"
    ref_dir.mkdir(exist_ok=True)
    (ref_dir / "a25_columns.yaml").write_text(
        "# Snapshot of sheet A25 (Column Dictionary): one entry per standard column name.\n" + dump(dictionary)
    )
    (ref_dir / "a24_reports.yaml").write_text(
        "# Snapshot of sheet A24 (Loans Reports) plus sources A20/A21 cite that are not A24 reports.\n"
        + dump(reports)
    )
    specs = build_specs(wb, dictionary)
    for sheet in ("a20", "a21"):
        d = CHECKS_DIR / sheet
        d.mkdir(exist_ok=True)
        for old in d.glob("*.yaml"):
            old.unlink()
    for s in specs:
        path = CHECKS_DIR / s["source_sheet"].lower() / (spec_filename(s["ref"], s["title"]) + ".yaml")
        path.write_text(HEADER + dump(s))
    print(f"wrote {len(specs)} specs, {len(dictionary)} columns, {len(reports)} reports")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
