"""Reporting (blueprint module M9): run results for screens and the audit file."""

from lekha.reporting.closure import closure_checklist
from lekha.reporting.results import RunData, check_table, list_runs, load_run
from lekha.reporting.workbook import write_working_papers

__all__ = [
    "RunData",
    "check_table",
    "closure_checklist",
    "list_runs",
    "load_run",
    "write_summary_pdf",
    "write_working_papers",
]


def write_summary_pdf(*args, **kwargs):
    """See :func:`lekha.reporting.pdf.write_summary_pdf` (needs the ``pdf`` extra)."""
    from lekha.reporting.pdf import write_summary_pdf as _write

    return _write(*args, **kwargs)
