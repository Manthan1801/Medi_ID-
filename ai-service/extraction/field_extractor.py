from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from capture.quality_check import encode_crop_data_url
from ocr.paddle_engine import OcrTextLine

# Indian medicine packaging date formats (strictly 2-digit or 4-digit 20xx year)
MONTH_PATTERN = (
    r"(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|SEPT|OCT|NOV|DEC)[A-Z]*\.?[\s/\-.]+(?:20\d{2}|\d{2})"
    r"|(?:0?[1-9]|1[0-2])[\s/\-.]+(?:20\d{2}|\d{2})"
)
DATE_RE = re.compile(rf"(?<!\d)({MONTH_PATTERN})(?!\d)", re.IGNORECASE)

# Inline patterns that work even when multiple fields share a single line:
# e.g., "BATCH No.EJD0010 M.R.P. ₹ 336.00", "B.No.N2602537 MFD.AUG.2026", "B.No.26443139"
BATCH_INLINE_RE = re.compile(
    r"(?:BATCH\s*N[O0]\.?|B\.?\s*N[O0]\.?|LOT\s*N[O0]\.?|BATCH)[:\s.\-#]*([A-Z0-9][A-Z0-9\-/]{3,18})",
    re.IGNORECASE,
)
MFG_INLINE_RE = re.compile(
    rf"(?:MFG\.?\s*DATE|MFD\.?\s*DATE|MFG\.?|MFD\.?|MANUF\.?)[:\s.\-]*({MONTH_PATTERN})",
    re.IGNORECASE,
)
EXP_INLINE_RE = re.compile(
    rf"(?:EXPIRY\s*DATE|EXP\.?\s*DATE|EXPIRY|EXP\.?|USE\s*BEFORE)[:\s.\-]*({MONTH_PATTERN})",
    re.IGNORECASE,
)
MRP_INLINE_RE = re.compile(
    r"(?:M\.?\s*R\.?\s*P\.?|MAX\.?\s*RETAIL\s*PRICE|PRICE|RS\.?|₹)\s*(?:RS\.?|₹|INR)?\s*[:.\-]?\s*(\d{1,5}\.\d{2}|\d{2,5})",
    re.IGNORECASE,
)
PACK_RE = re.compile(
    r"(?:FOR|PER|OF|/)?\s*(\d+\s*(?:TABLETS?|TABS?\.?|CAPSULES?|CAPS?\.?|ML|GM|G|SACHETS?|STRIPS?))",
    re.IGNORECASE,
)
BATCH_TOKEN_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-/]{4,18}$")
SCHEDULE_RE = re.compile(r"\b(SCHEDULE\s*H1|SCHEDULE\s*H|SCHEDULE\s*X)\b", re.IGNORECASE)

# Boilerplate lines that should NEVER be picked as the medicine brand name
NON_NAME_RE = re.compile(
    r"(?:BATCH\s*N[O0]|B\.?\s*N[O0]|MFG|MFD|EXP|EXPIRY|M\.?\s*R\.?\s*P|INCL|TAXES|STORE|KEEP\s+OUT|"
    r"SCHEDULE|PRESCRIPTION|CAUTION|MANUFACTURED|MARKETED|DOSAGE|COMPOSITION|"
    r"EXCIPIENTS|COLOURS|COLORS|WARNING|FOR\s+ORAL|TO\s+REPORT|TOLL\s+FREE|"
    r"LIC\.?\s*NO|REGD\.?\s*TRADE|NEW\s+PACK|NOT\s+TO\s+BE\s+SOLD|PHYSICIAN|"
    r"DOCTOR|DIRECTIONS|INDICATIONS|CONTAINS|EQUIVALENT|INDIA|SIKKIM|MUMBAI|"
    r"PUNE|HARIDWAR|BHIWANDI|NUTRACEUTICAL|INGREDIENTS|SERVINGS|WWW\.|HTTP|@|"
    r"TITANIUM\s+DIOXIDE|FERRIC\s+OXIDE|^USP[\-\s]?NF$|"
    r"^\d+\s*(?:FILM[\-\s]?COATED\s+|UNCOATED\s+|ENTERIC[\-\s]?COATED\s+)?(?:TABLETS?|TABS?\.?|CAPSULES?|CAPS?\.?)$)",
    re.IGNORECASE,
)
DOSAGE_BOOST_RE = re.compile(
    r"\b(TABLETS?|CAPSULES?|SYRUP|GEL|CREAM|DROPS|INJECTION|MG|MCG|ML|I\.?P\.?|U\.?S\.?P\.?)\b",
    re.IGNORECASE,
)

# Stopwords that must never be captured as a batch number
BAD_BATCH_TOKENS = {"DATE", "MFD", "MFG", "EXP", "MRP", "TABS", "TABLETS", "CAPS", "FOR", "PER", "INCL", "PRICE"}

CRITICAL_CONFIDENCE_GATE = 0.72


def _make_field(
    *,
    raw_text: Optional[str],
    value: Optional[Any],
    confidence: float,
    status: str,
    image_bgr: Optional[np.ndarray] = None,
    box: Optional[List[List[int]]] = None,
    source: str = "ocr",
) -> Dict[str, Any]:
    return {
        "raw_text": raw_text,
        "value": value,
        "confidence": round(float(confidence), 4),
        "source": source,
        "status": status,
        "bounding_box": box,
        "crop_data_url": encode_crop_data_url(image_bgr, box) if (image_bgr is not None and box) else None,
    }


def _find_right_adjacent(
    label_line: OcrTextLine,
    all_lines: List[OcrTextLine],
    used_indices: set[int],
    y_tolerance_factor: float = 1.6,
) -> Optional[Tuple[int, OcrTextLine]]:
    best: Optional[Tuple[float, int, OcrTextLine]] = None
    tol = max(24.0, label_line.height * y_tolerance_factor)

    for idx, cand in enumerate(all_lines):
        if idx in used_indices or cand is label_line:
            continue
        dy = abs(cand.y_center - label_line.y_center)
        if dy <= tol and cand.x_min >= label_line.x_min + 15:
            score = dy * 2.0 + max(0, cand.x_min - label_line.x_max) * 0.25
            if best is None or score < best[0]:
                best = (score, idx, cand)
    if best:
        return best[1], best[2]
    return None


def _score_medicine_name_candidate(line: OcrTextLine, img_height: int) -> float:
    txt = line.text.strip()
    if len(txt) < 3 or len(txt) > 55:
        return -1.0
    if not re.search(r"[A-Za-z]{3,}", txt):
        return -1.0
    if NON_NAME_RE.search(txt):
        return -1.0
    # Exclude pure dates or pure numeric codes
    if DATE_RE.fullmatch(txt) or re.fullmatch(r"[\d\s.\-/₹]+", txt):
        return -1.0
    # Must be predominantly Latin characters (filters out background Devanagari newspaper text)
    latin_chars = sum(1 for c in txt if c.isascii() and c.isalpha())
    if latin_chars < 3:
        return -1.0

    score = line.confidence * 2.0
    # Larger font height is a strong signal for brand/product title
    score += min(3.0, (line.height / max(1.0, img_height)) * 45.0)
    # Pharmaceutical dosage form / strength keywords are huge positive signals
    if DOSAGE_BOOST_RE.search(txt):
        score += 2.5
    if re.search(r"\b\d{1,4}\s*(?:mg|mcg|ml|gm|g)?\b", txt, re.IGNORECASE):
        score += 0.8
    # Prefer lines in the upper 65% of the frame slightly
    if line.y_center < img_height * 0.65:
        score += 0.5
    return score


def extract_medicine_fields(
    lines: List[OcrTextLine],
    image_bgr: np.ndarray,
    *,
    date_parser_fn=None,
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """Deterministic Indian-pharma field extraction handling multi-field lines and spatial adjacency."""
    validation_issues: List[str] = []
    used_indices: set[int] = set()
    img_h = image_bgr.shape[0]

    sorted_lines = sorted(lines, key=lambda l: (l.y_center, l.x_min))

    medicine_name_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    batch_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    mfg_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    exp_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    mrp_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    pack_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    schedule_warn_field = _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")

    # 1. Brand / Medicine Name via pharmaceutical scoring
    scored_names = [
        (_score_medicine_name_candidate(l, img_h), idx, l)
        for idx, l in enumerate(sorted_lines)
    ]
    scored_names = [x for x in scored_names if x[0] > 0]
    if scored_names:
        _, best_idx, best_line = max(scored_names, key=lambda x: x[0])
        status = "candidate" if best_line.confidence >= 0.70 else "unresolved"
        medicine_name_field = _make_field(
            raw_text=best_line.text,
            value=best_line.text if status == "candidate" else None,
            confidence=best_line.confidence,
            status=status,
            image_bgr=image_bgr,
            box=best_line.box,
        )

    # 2. Inline multi-field extraction (handles "BATCH No.EJD0010 M.R.P. ₹ 336.00", "MFG.DATE 05/2025 EXPIRY DATE 04/2028", etc.)
    for idx, line in enumerate(sorted_lines):
        txt = line.text.strip()
        upper = txt.upper()

        # Batch Number
        if batch_field["value"] is None:
            m = BATCH_INLINE_RE.search(txt)
            cand_text, cand_conf, cand_box = None, line.confidence, line.box
            if m:
                token = m.group(1).strip().rstrip(".,;:")
                if token.upper() not in BAD_BATCH_TOKENS and any(c.isdigit() for c in token):
                    cand_text = token
            elif re.search(r"\b(BATCH|B\.?\s*NO|LOT)\b", upper):
                adj = _find_right_adjacent(line, sorted_lines, used_indices)
                if adj:
                    a_idx, a_line = adj
                    token = a_line.text.strip().split()[0].rstrip(".,;:")
                    if token.upper() not in BAD_BATCH_TOKENS and any(c.isdigit() for c in token):
                        cand_text, cand_conf, cand_box = token, a_line.confidence, a_line.box
                        used_indices.add(a_idx)
            if cand_text:
                is_clean = bool(BATCH_TOKEN_RE.match(cand_text)) and cand_conf >= CRITICAL_CONFIDENCE_GATE
                batch_field = _make_field(
                    raw_text=cand_text,
                    value=cand_text if is_clean else None,
                    confidence=cand_conf,
                    status="candidate" if is_clean else "unresolved",
                    image_bgr=image_bgr,
                    box=cand_box,
                )

        # MFG Date
        if mfg_field["value"] is None:
            m = MFG_INLINE_RE.search(txt)
            cand_text, cand_conf, cand_box = None, line.confidence, line.box
            if m:
                cand_text = m.group(1).strip()
            elif re.search(r"\b(MFG|MFD|MANUF)\b", upper):
                adj = _find_right_adjacent(line, sorted_lines, used_indices)
                if adj:
                    a_idx, a_line = adj
                    m2 = DATE_RE.search(a_line.text)
                    if m2:
                        cand_text, cand_conf, cand_box = m2.group(1), a_line.confidence, a_line.box
                        used_indices.add(a_idx)
            if cand_text:
                parsed = date_parser_fn(cand_text, is_expiry=False) if date_parser_fn else None
                norm_val = parsed.normalized_str if (parsed and not parsed.ambiguous) else None
                status = "candidate" if (norm_val and cand_conf >= 0.70) else "unresolved"
                mfg_field = _make_field(
                    raw_text=cand_text,
                    value=norm_val if status == "candidate" else None,
                    confidence=cand_conf,
                    status=status,
                    image_bgr=image_bgr,
                    box=cand_box,
                )

        # EXP Date (independent of MFG so both can be extracted from the SAME line!)
        if exp_field["value"] is None:
            m = EXP_INLINE_RE.search(txt)
            cand_text, cand_conf, cand_box = None, line.confidence, line.box
            if m:
                cand_text = m.group(1).strip()
            elif re.search(r"\b(EXP|EXPIRY|USE\s*BEFORE)\b", upper):
                adj = _find_right_adjacent(line, sorted_lines, used_indices)
                if adj:
                    a_idx, a_line = adj
                    m2 = DATE_RE.search(a_line.text)
                    if m2:
                        cand_text, cand_conf, cand_box = m2.group(1), a_line.confidence, a_line.box
                        used_indices.add(a_idx)
            if cand_text:
                parsed = date_parser_fn(cand_text, is_expiry=True) if date_parser_fn else None
                norm_val = parsed.normalized_str if (parsed and not parsed.ambiguous) else None
                status = "candidate" if (norm_val and cand_conf >= CRITICAL_CONFIDENCE_GATE) else "unresolved"
                exp_field = _make_field(
                    raw_text=cand_text,
                    value=norm_val if status == "candidate" else None,
                    confidence=cand_conf,
                    status=status,
                    image_bgr=image_bgr,
                    box=cand_box,
                )

        # MRP
        if mrp_field["value"] is None:
            m = MRP_INLINE_RE.search(txt)
            cand_text, cand_conf, cand_box = None, line.confidence, line.box
            if m:
                cand_text = m.group(1)
            elif re.search(r"\b(MRP|M\.R\.P)\b", upper):
                adj = _find_right_adjacent(line, sorted_lines, used_indices, y_tolerance_factor=2.4)
                if adj:
                    a_idx, a_line = adj
                    m2 = re.search(r"(\d{1,5}\.\d{2})", a_line.text)
                    if m2:
                        cand_text, cand_conf, cand_box = m2.group(1), a_line.confidence, a_line.box
                        used_indices.add(a_idx)
            if cand_text:
                try:
                    num = float(cand_text)
                    if 0.5 <= num <= 50000:
                        mrp_field = _make_field(
                            raw_text=cand_text,
                            value=num,
                            confidence=cand_conf,
                            status="candidate" if cand_conf >= 0.65 else "unresolved",
                            image_bgr=image_bgr,
                            box=cand_box,
                        )
                except ValueError:
                    pass

        # Pack size
        if pack_field["value"] is None:
            pm = PACK_RE.search(txt)
            if pm:
                pack_field = _make_field(
                    raw_text=txt,
                    value=pm.group(1).strip(),
                    confidence=line.confidence,
                    status="candidate",
                    image_bgr=image_bgr,
                    box=line.box,
                )

        # Schedule warning
        if schedule_warn_field["value"] is None:
            sm = SCHEDULE_RE.search(txt)
            if sm:
                schedule_warn_field = _make_field(
                    raw_text=txt,
                    value=sm.group(1).upper(),
                    confidence=line.confidence,
                    status="candidate",
                    image_bgr=image_bgr,
                    box=line.box,
                )

    # 3. Fallback for unlabelled right-column values (e.g., Swimol-650 where tiny left labels blur)
    if batch_field["raw_text"] is None:
        for idx, line in enumerate(sorted_lines):
            token = line.text.strip().replace(" ", "")
            if (
                BATCH_TOKEN_RE.match(token)
                and any(c.isdigit() for c in token)
                and any(c.isalpha() for c in token)
                and not re.match(r"^(?:FOR|PER|TAB|CAP|MG|ML)\d", token, re.IGNORECASE)
                and not re.search(r"(?:MG|MCG|ML|TABS?|CAPS?)$", token, re.IGNORECASE)
                and not DATE_RE.search(line.text)
                and not NON_NAME_RE.search(line.text)
                and line.text.strip() != medicine_name_field["raw_text"]
            ):
                is_clean = line.confidence >= CRITICAL_CONFIDENCE_GATE
                batch_field = _make_field(
                    raw_text=line.text.strip(),
                    value=line.text.strip() if is_clean else None,
                    confidence=line.confidence,
                    status="candidate" if is_clean else "unresolved",
                    image_bgr=image_bgr,
                    box=line.box,
                )
                break

    if mfg_field["raw_text"] is None or exp_field["raw_text"] is None:
        found_dates: List[Tuple[OcrTextLine, str]] = []
        for line in sorted_lines:
            # Skip manufacturing licence numbers like "Mfg. Lic. No.: M/717/2016"
            if re.search(r"\bLIC\.?\s*NO|M/\d+/\d{4}", line.text, re.IGNORECASE):
                continue
            for dm in DATE_RE.finditer(line.text):
                d_str = dm.group(1)
                if d_str not in (mfg_field["raw_text"], exp_field["raw_text"]):
                    found_dates.append((line, d_str))
        if len(found_dates) >= 2:
            # Order chronologically so earlier date -> MFG and later date -> EXP even on upside-down strips
            if date_parser_fn:
                found_dates.sort(
                    key=lambda pair: (
                        date_parser_fn(pair[1], is_expiry=False).resolved_date or date.max
                    )
                )
            if mfg_field["raw_text"] is None:
                l0, d0 = found_dates[0]
                p0 = date_parser_fn(d0, is_expiry=False) if date_parser_fn else None
                mfg_field = _make_field(
                    raw_text=d0,
                    value=p0.normalized_str if (p0 and not p0.ambiguous) else None,
                    confidence=l0.confidence,
                    status="candidate" if (p0 and not p0.ambiguous and l0.confidence >= 0.70) else "unresolved",
                    image_bgr=image_bgr,
                    box=l0.box,
                )
            if exp_field["raw_text"] is None:
                l1, d1 = found_dates[1]
                p1 = date_parser_fn(d1, is_expiry=True) if date_parser_fn else None
                exp_field = _make_field(
                    raw_text=d1,
                    value=p1.normalized_str if (p1 and not p1.ambiguous) else None,
                    confidence=l1.confidence,
                    status="candidate" if (p1 and not p1.ambiguous and l1.confidence >= CRITICAL_CONFIDENCE_GATE) else "unresolved",
                    image_bgr=image_bgr,
                    box=l1.box,
                )
        elif len(found_dates) == 1:
            l0, d0 = found_dates[0]
            p_exp = date_parser_fn(d0, is_expiry=True) if date_parser_fn else None
            p_mfg = date_parser_fn(d0, is_expiry=False) if date_parser_fn else None
            # Future date -> expiry_date; past date -> manufacturing_date
            if p_exp and p_exp.resolved_date and p_exp.resolved_date > date.today() and exp_field["raw_text"] is None:
                exp_field = _make_field(
                    raw_text=d0,
                    value=p_exp.normalized_str if not p_exp.ambiguous else None,
                    confidence=l0.confidence,
                    status="candidate" if (not p_exp.ambiguous and l0.confidence >= CRITICAL_CONFIDENCE_GATE) else "unresolved",
                    image_bgr=image_bgr,
                    box=l0.box,
                )
            elif mfg_field["raw_text"] is None:
                mfg_field = _make_field(
                    raw_text=d0,
                    value=p_mfg.normalized_str if (p_mfg and not p_mfg.ambiguous) else None,
                    confidence=l0.confidence,
                    status="candidate" if (p_mfg and not p_mfg.ambiguous and l0.confidence >= 0.70) else "unresolved",
                    image_bgr=image_bgr,
                    box=l0.box,
                )

    fields = {
        "medicine_name": medicine_name_field,
        "batch_number": batch_field,
        "manufacturing_date": mfg_field,
        "expiry_date": exp_field,
        "mrp": mrp_field,
        "pack_size": pack_field,
        "schedule_warning": schedule_warn_field,
    }
    return fields, compute_validation_issues(fields, date_parser_fn=date_parser_fn)


def compute_validation_issues(
    fields: Dict[str, Dict[str, Any]],
    *,
    date_parser_fn=None,
) -> List[str]:
    issues: List[str] = []
    if (fields.get("medicine_name") or {}).get("status") != "candidate":
        issues.append("medicine_name_unresolved")
    if (fields.get("batch_number") or {}).get("status") != "candidate":
        issues.append("batch_number_unresolved")
    if (fields.get("expiry_date") or {}).get("status") != "candidate":
        issues.append("expiry_date_unresolved")

    exp_raw = (fields.get("expiry_date") or {}).get("raw_text")
    mfg_raw = (fields.get("manufacturing_date") or {}).get("raw_text")
    if date_parser_fn and exp_raw:
        p_exp = date_parser_fn(exp_raw, is_expiry=True)
        p_mfg = date_parser_fn(mfg_raw, is_expiry=False) if mfg_raw else None
        if p_exp.resolved_date and p_exp.resolved_date < date.today():
            issues.append("expiry_date_in_past")
        if p_mfg and p_mfg.resolved_date and p_exp.resolved_date and p_mfg.resolved_date > p_exp.resolved_date:
            issues.append("date_conflict_mfg_after_exp")
    return sorted(set(issues))


def merge_orientation_fields(
    field_sets: List[Dict[str, Dict[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    """Merge extracted fields across 0°, 90°, and 270° passes, keeping the strongest evidence per field."""
    keys = [
        "medicine_name",
        "batch_number",
        "manufacturing_date",
        "expiry_date",
        "mrp",
        "pack_size",
        "schedule_warning",
    ]
    merged: Dict[str, Dict[str, Any]] = {}
    for k in keys:
        best: Optional[Dict[str, Any]] = None
        best_rank = (-1, -1.0)
        for fs in field_sets:
            f = fs.get(k)
            if not f:
                continue
            status_rank = 2 if (f.get("status") == "candidate" and f.get("value") is not None) else (1 if f.get("raw_text") else 0)
            rank = (status_rank, float(f.get("confidence") or 0.0))
            if rank > best_rank:
                best_rank = rank
                best = f
        merged[k] = best or _make_field(raw_text=None, value=None, confidence=0.0, status="unresolved")
    return merged
