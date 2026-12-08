"""DCI-02 Blank Fields.

Count blanks in the mandatory fields (A25 required Key or Y, Basic scope) of the core
reports and list the rows. A blank in a field that drives income or classification
(dates, ROI, tenure, EMI, amounts, DPD, stage, NPA flag) is High.
"""

from lekha.dictionary import load_dictionary
from lekha.types import quote_ident

REQUIRES = ["loan_master"]
REPORTS = ("loan_master", "disbursement_report", "ead", "collection_report", "npa_report")
DRIVERS = {"Date", "Rate", "Amount", "Integer", "Flag"}


def run(ctx):
    d = load_dictionary()
    parts = []
    for slug in REPORTS:
        r = d.report(slug)
        cols = [c for c in r.columns if c.required.value in ("Key", "Y") and c.scope != "Advanced"]
        if not cols:
            continue
        key = "receipt_no" if slug == "collection_report" else "lan"
        etype = "receipt" if key == "receipt_no" else "lan"
        blanks = ", ".join(
            f"CASE WHEN {quote_ident(c.name)} IS NULL THEN '{c.name}' END" for c in cols
        )
        drivers = " OR ".join(
            f"{quote_ident(c.name)} IS NULL" for c in cols if c.data_type.value in DRIVERS
        ) or "FALSE"
        lan = "lan" if any(c.name == "lan" for c in r.columns) else "NULL"
        tape = "as_on_date" if any(c.name == "as_on_date" for c in r.columns) else "NULL"
        parts.append(
            f"SELECT {key} AS entity_id, '{etype}' AS entity_type, {lan} AS lan, "
            f"'{slug}' AS source_report, {tape} AS as_on_date, _row_no AS source_row_no, "
            f"_load_id AS source_load_id, concat_ws(', ', {blanks}) AS blank_fields, "
            f"CASE WHEN {drivers} THEN 'High' ELSE 'Medium' END AS severity "
            f"FROM silver_{slug} WHERE concat_ws(', ', {blanks}) <> ''"
        )
    return " UNION ALL ".join(parts)
