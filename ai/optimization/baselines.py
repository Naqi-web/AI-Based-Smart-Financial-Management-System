"""Validation baselines for the UCS bill optimizer (CLO 2).

The proposal asks for UCS to be compared with:

1. Exhaustive enumeration of every feasible PAY/DEFER combination. With at most
   eight bills that is at most 2^8 = 256 combinations, so brute force is cheap
   and gives the true minimum to check UCS against.
2. A simple priority-sorting baseline: sort bills by urgency score (highest
   first) and pay each one that still fits in the remaining budget. This is the
   greedy rule a person might use by hand. It is fast but can miss a better
   combination of smaller bills.

Neither baseline writes to the database or pays anything.
"""

from dataclasses import dataclass
from itertools import product

from ai.optimization.ucs import DEFER, PAY, Candidate, uniform_cost_search


@dataclass(frozen=True)
class BaselineResult:
    """One method's chosen bills and its total deferral score."""

    method: str
    paid_ids: tuple[int, ...]
    spent: int
    total_penalty: int
    combinations_checked: int


@dataclass(frozen=True)
class Comparison:
    ucs: BaselineResult
    exhaustive: BaselineResult
    priority: BaselineResult

    @property
    def ucs_matches_exhaustive(self) -> bool:
        return self.ucs.total_penalty == self.exhaustive.total_penalty

    @property
    def priority_gap(self) -> int:
        """How much worse priority sorting is than the optimum (0 when it ties)."""
        return self.priority.total_penalty - self.exhaustive.total_penalty


def exhaustive_search(candidates: list[Candidate], budget: int) -> BaselineResult:
    """Try every PAY/DEFER combination and keep the lowest feasible score."""
    ordered = sorted(candidates, key=lambda item: (item.bill_id, item.bill_number))
    best: tuple[int, int, tuple[int, ...]] | None = None
    checked = 0
    for choice in product((PAY, DEFER), repeat=len(ordered)):
        checked += 1
        spent = sum(c.outstanding for c, action in zip(ordered, choice) if action == PAY)
        if spent > budget:
            continue
        score = sum(c.penalty.score for c, action in zip(ordered, choice) if action == DEFER)
        paid = tuple(c.bill_id for c, action in zip(ordered, choice) if action == PAY)
        key = (score, -spent, paid)
        if best is None or key < best:
            best = key
    if best is None:  # pragma: no cover - deferring everything is always feasible
        raise ValueError("No feasible plan.")
    score, neg_spent, paid = best
    return BaselineResult("Exhaustive enumeration", paid, -neg_spent, score, checked)


def priority_sorting(candidates: list[Candidate], budget: int) -> BaselineResult:
    """Pay the most urgent bills first while they fit. Greedy, not guaranteed optimal."""
    ordered = sorted(candidates, key=lambda item: (-item.penalty.score, item.bill_id))
    remaining = budget
    paid: list[int] = []
    deferred_score = 0
    for candidate in ordered:
        if candidate.outstanding <= remaining:
            remaining -= candidate.outstanding
            paid.append(candidate.bill_id)
        else:
            deferred_score += candidate.penalty.score
    return BaselineResult("Priority sorting", tuple(sorted(paid)), budget - remaining, deferred_score, 1)


def compare_methods(candidates: list[Candidate], budget: int) -> Comparison:
    """Run UCS and both baselines on the same bills and budget."""
    plan = uniform_cost_search(candidates, budget)
    ucs = BaselineResult(
        "Uniform Cost Search",
        tuple(sorted(item.candidate.bill_id for item in plan.pay)),
        plan.spent,
        plan.total_penalty,
        plan.stats.explored,
    )
    return Comparison(
        ucs=ucs,
        exhaustive=exhaustive_search(candidates, budget),
        priority=priority_sorting(candidates, budget),
    )
