"""DCI-00 Data Reliability.

Every report must be traceable to a recorded extraction: the Data Extraction Log row
needs the query / parameters, run date, as-on date, record count and control total, and
every report received needs a log row. The auditor still witnesses the extraction and
agrees counts to system screens (SA 500); this check lists the gaps in the evidence.
"""

from lekha.dictionary import load_dictionary

REQUIRES = ["data_extraction_log"]


def run(ctx):
    names = ", ".join(
        "(" + ", ".join(f"'{x}'" for x in (r.slug, r.name.replace("'", "''"))) + ")"
        for r in load_dictionary().reports
    )
    return f"""
    WITH names(slug, name) AS (VALUES {names}),
    log AS (SELECT * FROM silver_data_extraction_log),
    received AS (
      SELECT DISTINCT n.name FROM loads l JOIN names n ON n.slug = l.report
      WHERE l.is_current AND l.status = 'silver' AND l.report <> 'data_extraction_log')
    SELECT report_name AS entity_id,
           concat_ws('; ',
             CASE WHEN query_parameters IS NULL THEN 'query / parameters not recorded' END,
             CASE WHEN run_date IS NULL THEN 'run date not recorded' END,
             CASE WHEN as_on_date IS NULL THEN 'as-on date not recorded' END,
             CASE WHEN record_count IS NULL THEN 'record count not recorded' END,
             CASE WHEN extracted_by IS NULL THEN 'extracted by not recorded' END) AS reason,
           control_total_amount AS amount_at_risk, _row_no AS source_row_no,
           _load_id AS source_load_id
    FROM log
    WHERE query_parameters IS NULL OR run_date IS NULL OR as_on_date IS NULL
       OR record_count IS NULL OR extracted_by IS NULL
    UNION ALL
    SELECT r.name, 'report received with no extraction log entry', NULL, NULL, NULL
    FROM received r WHERE r.name NOT IN (SELECT report_name FROM log WHERE report_name IS NOT NULL)
    """
