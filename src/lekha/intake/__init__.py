"""Intake: load client reports, detect the A24 report, map headers to A25, type to Silver.

Main entry points: :func:`ingest_file` and :func:`restandardise`.
"""

from lekha.intake.detect import Detection, DetectionError, detect_report
from lekha.intake.mapping import map_headers
from lekha.intake.pipeline import ingest_file, pii_key_from_env, restandardise
from lekha.intake.readers import RawTable, UnsupportedFileError, read_file
from lekha.intake.standardise import PiiKeyMissing, make_token

__all__ = [
    "Detection",
    "DetectionError",
    "PiiKeyMissing",
    "RawTable",
    "UnsupportedFileError",
    "detect_report",
    "ingest_file",
    "make_token",
    "map_headers",
    "pii_key_from_env",
    "read_file",
    "restandardise",
]
