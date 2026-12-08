"""Lekhāparīkṣā: local-first loans analytics for NBFC limited reviews.

Foundation packages:

* :mod:`lekha.types`       A25 business types and their physical DuckDB/Arrow types.
* :mod:`lekha.dictionary`  The A24 report list and A25 column dictionary as typed models.
* :mod:`lekha.storage`     Engagement folder, Parquet layers, manifest and DuckDB catalog.
* :mod:`lekha.schemas`     Fixed contracts shared between modules (check results).
* :mod:`lekha.intake`      Load client reports, detect the report, map headers, type to Silver.
"""

__version__ = "0.1.0"
