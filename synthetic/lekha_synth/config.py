"""Run parameters for one synthetic engagement."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Config:
    seed: int = 2027
    n_loans: int = 3000
    book_start: date = date(2023, 1, 1)
    # Review window: transaction reports cover this window and one EAD/NPA tape
    # is produced per month-end inside it (Q3 FY2026-27 plus the prior quarter,
    # so tape-to-tape checks have history).
    period_start: date = date(2026, 7, 1)
    period_end: date = date(2026, 12, 31)
    client_name: str = "Synthetic NBFC Ltd"
    # Planting
    plant: bool = True
    # Rendering
    profile: str = "client_a"
    formats: tuple[str, ...] = ("csv", "xlsx")
    n_branches: int = 40
    n_dealers: int = 60
    n_employees: int = 120
    extra: dict = field(default_factory=dict)

    @property
    def as_on_date(self) -> date:
        return self.period_end
