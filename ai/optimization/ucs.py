"""Uniform Cost Search for a bill-payment plan.

Problem
-------

Several bills are outstanding and the selected budget cannot cover all of them.
Each deferred bill adds a non-negative urgency score. Paying a bill adds nothing
to that score and spends its outstanding balance. The task is to choose a set
of full payments whose total does not exceed the budget and whose deferred
scores sum to the smallest total.

This is not a sort. At every bill the search branches into PAY and DEFER, and
the priority queue always expands the cheapest partial plan first.

State
-----

``(next_bill_index, remaining_budget)``

Bills are ordered by id before the search, so an index means the same bill on
every path. The remaining budget is an integer number of paisa.

Initial state
-------------

``(0, selected_budget)``

Actions and successor function
------------------------------

For the bill at ``next_bill_index``:

PAY
    Legal only when ``remaining_budget >= outstanding``.
    Successor: ``(index + 1, remaining_budget - outstanding)``.
    Added path cost: 0.

DEFER
    Always legal.
    Successor: ``(index + 1, remaining_budget)``.
    Added path cost: that bill's urgency score.

PAY is generated before DEFER. Combined with a rising sequence number on the
priority queue, two paths with the same cost always finish in the same order.

Goal test
---------

``next_bill_index == number of selected bills``.

Every bill has been given PAY or DEFER.

Path cost
---------

The sum of the urgency scores of the deferred bills. Paid bills contribute 0.
Costs are never negative, which is why the first goal removed from the queue
is optimal.

Priority queue
--------------

``heapq`` stores ``(path_cost, sequence, index, remaining_budget, actions)``.
A best-cost map records the cheapest cost seen for each state. A state is
expanded once, when it is popped. A later copy of that state is discarded.
That is safe because every added cost is at least 0, so the first time a
state is popped no cheaper path to it remains in the queue.

Optimality
----------

UCS is Dijkstra's algorithm on an unweighted-step graph with non-negative edge
weights. The first time the goal is dequeued, every unexplored path costs at
least as much. A greedy ranking by score, or by score per rupee, can pay one
large urgent bill and miss two smaller bills whose combined score is higher.
The search checks those combinations.

Tie breaking
------------

When two complete plans have the same total score, the plan expanded first is
kept. Because PAY is enqueued before DEFER, a tie prefers paying the earlier
bill id when that payment does not raise the cost.

Complexity
----------

A selected set has ``n`` bills and ``n <= 8`` in the application. Each bill has
at most two successors, so the tree has fewer than ``2^(n+1)`` nodes before
pruning. With the best-cost map the number of expansions is at most the number
of distinct ``(index, remaining_budget)`` pairs. Time is
``O(N log N)`` for the heap, and space is ``O(N)``, where ``N`` is that number
of states. For eight bills ``N`` stays in the hundreds, not the millions.

Worked example
--------------

Budget 100. Three bills, already in id order:

* Bill 1, outstanding 100, score 50.
* Bill 2, outstanding 60, score 40.
* Bill 3, outstanding 40, score 40.

Paying bill 1 first is the greedy choice and leaves a path cost of 80.
Paying bills 2 and 3 spends 100 and leaves a path cost of 50.
The queue expands cost 0 (pay bill 1, or pay bill 2) before cost 40.
It then reaches the goal "defer 1, pay 2, pay 3" at cost 50, before the goal
"pay 1, defer 2, defer 3" at cost 80. The returned plan pays bills 2 and 3.
"""

from dataclasses import dataclass
import heapq

from database.errors import ValidationError
from database.money import format_pkr
from database.validation import require_minor_amount

from ai.optimization.penalty import Penalty

PAY = "PAY"
DEFER = "DEFER"


@dataclass(frozen=True)
class Candidate:
    """One outstanding bill prepared for the search."""

    bill_id: int
    bill_number: str
    vendor_name: str
    category: str
    total_amount: int
    outstanding: int
    issue_date: str
    due_date: str
    status: str
    penalty: Penalty


@dataclass(frozen=True)
class Successor:
    """One legal action and the state it produces."""

    action: str
    added_cost: int
    next_index: int
    remaining_budget: int


@dataclass(frozen=True)
class Decision:
    """The action chosen for one bill, with the reason shown in the plan."""

    action: str
    candidate: Candidate
    reason: str


@dataclass(frozen=True)
class SearchStats:
    """How much of the graph the search touched."""

    explored: int
    generated: int
    pruned: int


@dataclass(frozen=True)
class PaymentPlan:
    """The minimum-score plan for one selected set and one budget."""

    budget: int
    spent: int
    remaining: int
    total_penalty: int
    decisions: tuple[Decision, ...]
    stats: SearchStats

    @property
    def pay(self) -> tuple[Decision, ...]:
        return tuple(item for item in self.decisions if item.action == PAY)

    @property
    def defer(self) -> tuple[Decision, ...]:
        return tuple(item for item in self.decisions if item.action == DEFER)


def initial_state(budget: int) -> tuple[int, int]:
    """Return the state before any bill has been considered."""
    return (0, require_minor_amount(budget, allow_zero=True))


def goal_test(index: int, bill_count: int) -> bool:
    """Return True when every selected bill has an action."""
    return index == bill_count


def path_cost(deferred_scores: list[int]) -> int:
    """Return the accumulated deferral score. Paid bills are not included."""
    if any((not isinstance(score, int) or isinstance(score, bool) or score < 0) for score in deferred_scores):
        raise ValidationError("Every deferral score must be a non-negative integer.")
    return sum(deferred_scores)


def successors(candidate: Candidate, index: int, remaining_budget: int) -> tuple[Successor, ...]:
    """Return PAY, when the budget covers the outstanding balance, then DEFER."""
    if candidate.outstanding <= 0:
        raise ValidationError("A candidate bill must have an outstanding balance.")
    if candidate.penalty.score < 0:
        raise ValidationError("A deferral score cannot be negative.")
    actions = []
    if remaining_budget >= candidate.outstanding:
        actions.append(
            Successor(
                action=PAY,
                added_cost=0,
                next_index=index + 1,
                remaining_budget=remaining_budget - candidate.outstanding,
            )
        )
    actions.append(
        Successor(
            action=DEFER,
            added_cost=candidate.penalty.score,
            next_index=index + 1,
            remaining_budget=remaining_budget,
        )
    )
    return tuple(actions)


def uniform_cost_search(candidates: list[Candidate], budget: int) -> PaymentPlan:
    """Find the payment plan with the smallest accumulated deferral score."""
    remaining_budget = require_minor_amount(budget, allow_zero=True)
    ordered = tuple(sorted(candidates, key=lambda item: (item.bill_id, item.bill_number)))
    seen_ids = [item.bill_id for item in ordered]
    if len(seen_ids) != len(set(seen_ids)):
        raise ValidationError("Each bill can be selected once.")

    sequence = 0
    queue: list[tuple] = [(0, sequence, 0, remaining_budget, ())]
    best_cost = {(0, remaining_budget): 0}
    expanded: set[tuple[int, int]] = set()
    generated = 1
    pruned = 0

    while queue:
        cost, _, index, remaining, actions = heapq.heappop(queue)
        state = (index, remaining)
        if state in expanded or cost > best_cost.get(state, cost):
            pruned += 1
            continue
        expanded.add(state)
        if goal_test(index, len(ordered)):
            return _plan(ordered, remaining_budget, remaining, cost, actions, SearchStats(len(expanded), generated, pruned))
        candidate = ordered[index]
        for successor in successors(candidate, index, remaining):
            next_cost = cost + successor.added_cost
            next_state = (successor.next_index, successor.remaining_budget)
            if next_cost >= best_cost.get(next_state, next_cost + 1):
                pruned += 1
                continue
            best_cost[next_state] = next_cost
            sequence += 1
            generated += 1
            heapq.heappush(
                queue,
                (next_cost, sequence, successor.next_index, successor.remaining_budget, actions + ((successor.action, candidate.bill_id),)),
            )

    raise ValidationError("The search did not find a plan.")


def _plan(
    ordered: tuple[Candidate, ...],
    budget: int,
    remaining: int,
    cost: int,
    actions: tuple[tuple[str, int], ...],
    stats: SearchStats,
) -> PaymentPlan:
    by_id = {item.bill_id: item for item in ordered}
    decisions = []
    for action, bill_id in actions:
        candidate = by_id[bill_id]
        decisions.append(Decision(action=action, candidate=candidate, reason=_reason(action, candidate, budget)))
    spent = budget - remaining
    if path_cost([item.candidate.penalty.score for item in decisions if item.action == DEFER]) != cost:
        raise ValidationError("The path cost does not match the deferred bills.")
    return PaymentPlan(
        budget=budget,
        spent=spent,
        remaining=remaining,
        total_penalty=cost,
        decisions=tuple(decisions),
        stats=stats,
    )


def _reason(action: str, candidate: Candidate, budget: int) -> str:
    detail = candidate.penalty.summary()
    outstanding = format_pkr(candidate.outstanding)
    if action == PAY:
        return (
            f"Pay the outstanding {outstanding}. Paying adds nothing to the path cost. {detail} "
            "This payment belongs to the minimum-score plan."
        )
    if candidate.outstanding > budget:
        return (
            f"Defer this bill. Its outstanding {outstanding} is above the optimization budget, "
            f"so it cannot be paid in this search. Deferring adds {candidate.penalty.score:,} "
            f"to the path cost. {detail}"
        )
    return (
        f"Defer this bill and add {candidate.penalty.score:,} to the path cost. {detail} "
        "Paying it is not part of the minimum-score plan for this budget."
    )
