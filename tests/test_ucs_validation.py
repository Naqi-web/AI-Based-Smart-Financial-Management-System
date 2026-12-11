"""CLO 2 validation: UCS against exhaustive enumeration and priority sorting."""

import random

from ai.optimization.baselines import compare_methods, exhaustive_search, priority_sorting
from ai.optimization.penalty import Penalty
from ai.optimization.ucs import Candidate


def _candidate(bill_id: int, outstanding: int, score: int) -> Candidate:
    penalty = Penalty(score, 0, 0, 0, 0, 0, 1, None, "")
    return Candidate(bill_id, f"B-{bill_id}", "Vendor", "other", outstanding, outstanding,
                     "2026-12-01", "2026-12-20", "Pending", penalty)


def test_priority_sorting_can_miss_the_optimum() -> None:
    bills = [_candidate(1, 100, 100), _candidate(2, 60, 70), _candidate(3, 60, 70)]
    comparison = compare_methods(bills, 120)
    assert comparison.exhaustive.total_penalty == 100
    assert comparison.ucs_matches_exhaustive
    assert comparison.priority.total_penalty == 140
    assert comparison.priority_gap == 40


def test_ucs_equals_brute_force_on_random_cases() -> None:
    rng = random.Random(7)
    for _ in range(200):
        count = rng.randint(1, 8)
        bills = [_candidate(i, rng.randint(1, 50) * 100, rng.randint(0, 2000)) for i in range(1, count + 1)]
        budget = rng.randint(0, sum(b.outstanding for b in bills))
        comparison = compare_methods(bills, budget)
        assert comparison.ucs.total_penalty == comparison.exhaustive.total_penalty
        assert comparison.ucs.spent <= budget
        assert comparison.priority.total_penalty >= comparison.exhaustive.total_penalty
        assert exhaustive_search(bills, budget).combinations_checked == 2 ** count
        assert priority_sorting(bills, budget).spent <= budget
