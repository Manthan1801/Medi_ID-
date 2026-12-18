from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Sequence

from app.models.db_models import MedicineBatch


@dataclass
class FefoAllocationSuggestion:
    batch_id: str
    batch_number: str
    exp_date: date
    available_qty: int
    suggested_qty: int


def filter_eligible_batches(
    batches: Sequence[MedicineBatch],
    *,
    as_of_date: date | None = None,
) -> list[MedicineBatch]:
    """Return only active, verified, non-expired batches with available stock, ordered FEFO."""
    today = as_of_date or date.today()
    eligible = [
        b for b in batches
        if b.status == "verified" and b.on_hand_qty > 0 and b.exp_date >= today
    ]
    eligible.sort(key=lambda b: (b.exp_date, b.created_at))
    return eligible


def suggest_fefo_allocations(
    batches: Sequence[MedicineBatch],
    requested_qty: int,
    *,
    as_of_date: date | None = None,
) -> tuple[list[FefoAllocationSuggestion], int]:
    """Allocate requested_qty across eligible batches in FEFO order.

    Returns (allocations, remaining_shortfall).
    """
    eligible = filter_eligible_batches(batches, as_of_date=as_of_date)
    remaining = requested_qty
    suggestions: list[FefoAllocationSuggestion] = []

    for batch in eligible:
        if remaining <= 0:
            break
        take = min(batch.on_hand_qty, remaining)
        suggestions.append(
            FefoAllocationSuggestion(
                batch_id=batch.id,
                batch_number=batch.batch_number,
                exp_date=batch.exp_date,
                available_qty=batch.on_hand_qty,
                suggested_qty=take,
            )
        )
        remaining -= take

    return suggestions, remaining
