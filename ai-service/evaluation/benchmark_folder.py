from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-service"))
sys.path.insert(0, str(ROOT / "backend"))

from app.rules.date_parser import parse_pack_date
from pipeline import run_medicine_ocr_pipeline


def main() -> None:
    folder = ROOT / "drive-download-20261216T184037Z-1-001"
    files = sorted(folder.glob("*.jpg"))
    print(f"Benchmarking {len(files)} images in {folder.name}...\n")

    extracted_counts = {
        "medicine_name": 0,
        "batch_number": 0,
        "manufacturing_date": 0,
        "expiry_date": 0,
        "mrp": 0,
    }

    for p in files:
        res = run_medicine_ocr_pipeline(p.read_bytes(), date_parser_fn=parse_pack_date)
        q = res.get("quality", {})
        fields = res.get("fields", {})
        summary = {}
        for k in extracted_counts:
            f = fields.get(k) or {}
            if f.get("value") is not None or f.get("raw_text"):
                summary[k] = f"{f.get('value')} (raw={f.get('raw_text')}, {f.get('status')})"
                if f.get("value") is not None:
                    extracted_counts[k] += 1
        print(
            f"{p.name} | {q.get('width')}x{q.get('height')} | {res.get('processing_ms')}ms | "
            f"lines={len(res.get('raw_lines', []))} | barcodes={len(res.get('barcodes', []))}"
        )
        print(f"   EXTRACTED: {summary}")
        if not summary:
            print(f"   SAMPLE RAW: {[l['text'] for l in res.get('raw_lines', [])[:8]]}")

    print("\n=== SUMMARY (non-null value extracted) ===")
    for k, v in extracted_counts.items():
        print(f"  {k:20s}: {v}/{len(files)}")


if __name__ == "__main__":
    main()
