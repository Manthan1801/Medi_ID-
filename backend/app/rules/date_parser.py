from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

MONTH_MAP = {
    "JAN": 1, "JANUARY": 1,
    "FEB": 2, "FEBRUARY": 2,
    "MAR": 3, "MARCH": 3,
    "APR": 4, "APRIL": 4,
    "MAY": 5,
    "JUN": 6, "JUNE": 6,
    "JUL": 7, "JULY": 7,
    "AUG": 8, "AUGUST": 8,
    "SEP": 9, "SEPT": 9, "SEPTEMBER": 9,
    "OCT": 10, "OCTOBER": 10,
    "NOV": 11, "NOVEMBER": 11,
    "DEC": 12, "DECEMBER": 12,
}


@dataclass
class ParsedPackDate:
    raw: str
    normalized_str: Optional[str]       # e.g., "2024-01" or "2024-01-31"
    resolved_date: Optional[date]       # Last day of month for MM/YYYY expiry; first day for MFG
    is_month_only: bool = False
    ambiguous: bool = False


def parse_pack_date(raw_text: str, *, is_expiry: bool = True) -> ParsedPackDate:
    """Parse common Indian medicine packaging date formats deterministically.

    Supported:
      - FEB/2022, JAN 2024, SEP-2026
      - 02/2026, 08-2028, 08/28
      - 2026-08-15, 15/08/2026, 2026-08
    Never silently invents a date when ambiguous or unparseable.
    """
    cleaned = raw_text.strip().upper()
    if not cleaned:
        return ParsedPackDate(raw=raw_text, normalized_str=None, resolved_date=None, ambiguous=True)

    # 1. ISO YYYY-MM-DD
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", cleaned)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]:
            dt = date(y, mo, d)
            return ParsedPackDate(raw=raw_text, normalized_str=dt.isoformat(), resolved_date=dt)
        return ParsedPackDate(raw=raw_text, normalized_str=None, resolved_date=None, ambiguous=True)

    # 2. ISO YYYY-MM
    m = re.match(r"^(\d{4})[-/](\d{1,2})$", cleaned)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            day = calendar.monthrange(y, mo)[1] if is_expiry else 1
            return ParsedPackDate(
                raw=raw_text,
                normalized_str=f"{y:04d}-{mo:02d}",
                resolved_date=date(y, mo, day),
                is_month_only=True,
            )

    # 3. MON/YYYY, MON./YYYY, MON.YYYY, MON YYYY, or MON-YY (strictly 2-digit or 4-digit 20xx year)
    m = re.match(r"^([A-Z]{3,9})[\s/\-.]+(\d{2}|20\d{2})$", cleaned)
    if m:
        mon_key, yr_str = m.group(1), m.group(2)
        if mon_key in MONTH_MAP:
            mo = MONTH_MAP[mon_key]
            y = int(yr_str)
            if y < 100:
                y += 2000
            if 2000 <= y <= 2050:
                day = calendar.monthrange(y, mo)[1] if is_expiry else 1
                return ParsedPackDate(
                    raw=raw_text,
                    normalized_str=f"{y:04d}-{mo:02d}",
                    resolved_date=date(y, mo, day),
                    is_month_only=True,
                )

    # 4. MM/YYYY or MM/YY (strictly 2-digit or 4-digit 20xx year)
    m = re.match(r"^(\d{1,2})[\s/\-.]+(\d{2}|20\d{2})$", cleaned)
    if m:
        mo, yr_str = int(m.group(1)), m.group(2)
        if 1 <= mo <= 12:
            y = int(yr_str)
            if y < 100:
                y += 2000
            if 2000 <= y <= 2050:
                day = calendar.monthrange(y, mo)[1] if is_expiry else 1
                return ParsedPackDate(
                    raw=raw_text,
                    normalized_str=f"{y:04d}-{mo:02d}",
                    resolved_date=date(y, mo, day),
                    is_month_only=True,
                )

    # 5. DD/MM/YYYY
    m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$", cleaned)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]:
            dt = date(y, mo, d)
            return ParsedPackDate(raw=raw_text, normalized_str=dt.isoformat(), resolved_date=dt)

    return ParsedPackDate(raw=raw_text, normalized_str=None, resolved_date=None, ambiguous=True)


def check_date_validation(
    mfg_date: Optional[date],
    exp_date: Optional[date],
    *,
    reference_date: Optional[date] = None,
) -> list[str]:
    """Return explicit validation issue codes for manufacturing/expiry dates."""
    issues: list[str] = []
    today = reference_date or date.today()

    if exp_date is None:
        issues.append("expiry_date_unresolved")
    else:
        if exp_date < today:
            issues.append("expiry_date_in_past")
        elif (exp_date - today).days <= 90:
            issues.append("near_expiry_within_90_days")

    if mfg_date is not None and exp_date is not None:
        if mfg_date > exp_date:
            issues.append("date_conflict_mfg_after_exp")
        if mfg_date > today:
            issues.append("date_conflict_mfg_in_future")

    return issues
