"""DCI-01 Control Totals.

For each report in the Data Extraction Log, agree the record count and the control total
(the sum of the report's key amount column: its first required Amount column in A25, else
its first Amount column) to the rows loaded in Silver.
"""

from lekha.dictionary import load_dictionary
from lekha.types import quote_ident

REQUIRES = ["data_extraction_log"]
PARAMS = {"tolerance_abs": 1.0}


def control_column(report):
    amounts = [c for c in report.columns if c.data_type.value == "Amount"]
    req = [c for c in amounts if c.required.value in ("Key", "Y")]
    pick = req or amounts
    return pick[0].name if pick else None


def run(ctx):
    parts = []
    for r in load_dictionary().reports:
        cc = control_column(r)
        total = f"sum({quote_ident(cc)})" if cc else "NULL"
        name = r.name.replace("'", "''")
        parts.append(
            f"SELECT '{name}' AS report_name, '{r.slug}' AS slug, count(*) AS rows_loaded, "
            f"CAST({total} AS DECIMAL(18,2)) AS total_loaded, "
            f"{repr(cc) if cc else 'NULL'} AS control_column FROM silver_{r.slug}"
        )
    actual = " UNION ALL ".join(parts)
    return f"""
    WITH a AS ({actual}),
    log AS (SELECT * FROM silver_data_extraction_log)
    SELECT log.report_name AS entity_id,
           log.record_count AS expected_count, a.rows_loaded AS actual_count,
           log.control_total_amount AS expected, a.total_loaded AS actual,
           a.total_loaded - log.control_total_amount AS difference,
           a.control_column,
           abs(coalesce(a.total_loaded, 0) - coalesce(log.control_total_amount, 0))
             AS amount_at_risk,
           log._row_no AS source_row_no, log._load_id AS source_load_id,
           CASE WHEN log.record_count IS DISTINCT FROM a.rows_loaded
                THEN 'record count differs' ELSE 'control total differs' END AS reason
    FROM log JOIN a ON a.report_name = log.report_name
    WHERE a.rows_loaded > 0
      AND (log.record_count IS DISTINCT FROM a.rows_loaded
           OR (a.control_column IS NOT NULL AND
               abs(coalesce(a.total_loaded, 0) - coalesce(log.control_total_amount, 0))
               > {{{{tolerance_abs}}}}))
    """
