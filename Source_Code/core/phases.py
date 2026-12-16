"""The phases of the citation data entry (owner, 2026-12-10): each phase has its own fields, CSV columns, output folder and
CSV file name suffix. Phase 1 and Phase 3 are built. Pure data, no logic."""
from dataclasses import dataclass

import app_config as cfg

# Phase 3 fields, in the order of the owner's Excel file (Phase 3 field-MUMBAI, sheet Fields_wiseDetails), 2026-12-16.
PHASE3_FIELDS = (
    "ViolationCity", "ViolationSt", "StreetType", "ViolationCrossSt", "CrossStreetType", "AppearDate", "AppearInCourtAt",
    "OfficerBadge", "OfficerLastName", "Area", "Division", "Details", "CourtLocation", "ToBeNotified", "Signature",
    "NightCourt", "AppearInCourt", "RespondToCitationBefore", "NameOfTheCourt", "AddressOfTheCourt",
)
PHASE3_COLUMNS = ("BatchNumber", "ImageNumber") + PHASE3_FIELDS


@dataclass(frozen=True)
class Phase:
    name: str          # "Phase 1"
    columns: tuple     # the CSV header
    folder: str        # <output folder>\<date>\<folder>
    suffix: str        # <BatchName><suffix>.csv
    no_date_field: str = ""   # a field that is "999999" when blank ("" = none)


PHASE1 = Phase("Phase 1", cfg.COLUMNS, "Phase 1", "_Phase 1", "DateOfViolation")
PHASE3 = Phase("Phase 3", PHASE3_COLUMNS, "Phase 3", "_Phase 3", "AppearDate")
BY_NAME = {PHASE1.name: PHASE1, PHASE3.name: PHASE3}


def get(name):
    """The Phase of a name such as "Phase 3"; Phase 1 for anything else."""
    return BY_NAME.get(name, PHASE1)
