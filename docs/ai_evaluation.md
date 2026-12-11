# AI Components: Design, Evaluation, and Ethics

This document covers the five AI components of the AI-Based Smart Financial Management System, how each one was checked, and the ELIZA vs LLM case study and ethical analysis required by CLO 5. All figures below can be reproduced with `python -m pytest` and the code paths named in each section.

## CLO 1: Intelligent Financial Monitoring Agent

Code: `ai/monitoring/`. A background worker checks the database every 60 seconds while the app is open.

| PEAS | Description |
| --- | --- |
| Performance | An alert is active only while its condition is true, is refreshed when figures change, and never duplicated |
| Environment | Stored cash, bills, and invoices |
| Actuators | Create, update, and resolve alerts, each with a recommended action; due-soon bill reminders on AI Insights |
| Sensors | Available cash, bill balances and due dates, invoice balances and due dates |

Critical alerts: cash below the minimum, upcoming bills exceeding cash (the proposal's PKR 20,000 vs PKR 30,000 example), bills after the watch window exceeding remaining cash, overdue bills, and invoices overdue past the configured number of days. Bills due within the watch window are also listed as plain reminders.

## CLO 2: Bill Payment Optimisation with Uniform Cost Search

Code: `ai/optimization/`. State `(next bill index, remaining budget)`, actions PAY (only if affordable) or DEFER, path cost = sum of non-negative urgency scores of deferred bills.

**Validation** (`ai/optimization/baselines.py`, `tests/test_ucs_validation.py`): every optimizer run also solves the same problem by exhaustive enumeration of all 2^n PAY/DEFER combinations and by a priority-sorting greedy baseline. The AI Insights page shows all three side by side.

* On 200 random problems of 1 to 8 bills, UCS matched the exhaustive minimum every time.
* Priority sorting is never better and is sometimes worse. Example: budget 120, bills (cost 100, score 100), (60, 70), (60, 70). Greedy pays the score-100 bill and defers both others (score 140). UCS pays the two smaller bills (score 100).
* UCS usually expands far fewer states than the 2^n combinations brute force checks, because it prunes repeated states.

## CLO 3: Financial Risk Detection with Propositional Logic

Code: `ai/risk_detection/rules.py` (knowledge base) and `engine.py` (inference).

**Invoice propositions:** A = customer outstanding > PKR 10,000; B = overdue > 15 days; C = overdue; D = at least 2 earlier late payments; E = overdue > 60 days.

| Rule | Condition | Level |
| --- | --- | --- |
| R1 | A ∧ B (proposal's example rule) | High |
| R2 | E | High |
| R3 | B ∧ D | High |
| R4 | A ∧ C | Medium |
| R5 | B | Medium |
| R6 | C ∧ D | Medium |
| R7 | A ∧ D | Medium |
| none fired | | Low |

**Cash propositions:** F = a bill is overdue; G = open bills > available cash; H = bills overdue or due within 7 days > cash; I = cash below the minimum setting; J = more than half of receivables overdue. Rules: H, F ∧ G, I ∧ J give High; G, F, I, J give Medium.

The engine fires every rule whose condition is true and keeps the highest level (forward chaining over a flat rule set). A customer takes the highest level among their open invoices. The UI shows the truth value of every proposition and the rules that fired, so each classification can be explained. Boundary cases (exactly PKR 10,000, exactly 15 days) are tested.

## CLO 4: Customer Payment Prediction with KNN

Code: `ai/prediction/`.

* **Data:** 170 fictional invoice records from 32 invented customers (68 late, 102 on time), generated with a fixed seed in `dataset.py` and saved to `ai/prediction/data/payment_history.csv`. Customers follow one of three hidden behaviour profiles (reliable, occasional, habitual).
* **Features (known before the outcome):** earlier late payments, average earlier delay, invoice amount, relationship length. The invoice's own delay is never an input.
* **Split:** 80/20 with `GroupShuffleSplit`, so a customer's records are only in one split (132 training records from 25 customers, 38 test records from 7 customers).
* **Scaling:** `StandardScaler` inside a pipeline, fitted on training data only.
* **K selection:** grouped 5-fold cross-validation on the training split over K = 1, 3, ..., 15. K = 5 scored best (68% CV accuracy).

**Test results (unseen customers):**

| Metric | Value |
| --- | --- |
| Accuracy | 63% (majority-class baseline 53%) |
| Precision (late) | 64% |
| Recall (late) | 50% |

| | Predicted on time | Predicted late |
| --- | --- | --- |
| Actually on time | 15 | 5 |
| Actually late | 9 | 9 |

**Interpretation:** the model beats always-guessing "on time" by about 10 points, but misses half of the late payments. The test set is small (38 records), so these numbers would move noticeably with a different seed. A customer's first invoice has no history, which makes it close to a coin toss. The app labels every prediction as an estimate and shows the inputs and the share of neighbours that were late.

When applied to the business's own open invoices, features come only from that customer's invoices that were already settled.

## CLO 5: Basic Financial Assistant

Code: `ai/assistant/`. The question is lowercased and stripped of punctuation. Each of 14 intents has weighted keywords and phrases; the intent with the highest total wins if it scores at least 2. A time period ("this month", "last month", "this year"...) is detected separately. Customer names in the question route to a per-customer balance answer. The reply template is filled only with figures read from the database through the same services the dashboard uses. Unmatched questions get an ELIZA-style fallback that suggests questions it understands.

Supported topics: balance, income, expenses, net cash flow, biggest expense category, pending bills, bills due soon, overdue bills, overdue customer payments, total receivables, a named customer's balance, risk summary, late-payment predictions, greeting, help.

### Case study: ELIZA vs a modern LLM assistant

| | ELIZA (1966) / this assistant | Modern LLM assistant |
| --- | --- | --- |
| Language understanding | Surface keyword and pattern matching, no meaning | Statistical model of language trained on huge text corpora; handles paraphrase, typos, follow-ups |
| How answers are produced | Fixed templates filled with retrieved values | Generated token by token; can combine and explain information freely |
| Capabilities | Only the questions it was programmed for | Open-ended questions, summaries, explanations, multi-step reasoning |
| Failure mode | Says it does not understand | Can produce fluent but wrong answers ("hallucination") |
| Computational cost | Negligible; runs on any laptop | Large GPU servers, or a sizeable local model; usually a paid API |
| Transparency | Every answer can be traced to a keyword and a query | Reasoning is hard to inspect |
| Private financial data | Never leaves the computer | Usually sent to a third-party server unless self-hosted |
| Suitability here | Accurate for a narrow, predictable question set; safe for private data | More flexible, but adds cost, privacy risk, and the risk of invented figures |

For a small business's private ledger, the keyword approach is the safer default: every number it reports comes straight from the database and nothing leaves the machine. Its main weakness is brittleness; a question phrased in an unexpected way falls through to the fallback.

## Ethical considerations

* **Privacy:** all data stays in a local SQLite file. No external AI service, API key, or cloud host is used. Access to the computer and the `data/finance.db` file should be limited to authorised people.
* **Fairness and bias in predictions:** the KNN model is trained on invented data and only on payment behaviour, not on names, location, or any personal attribute. It can still be wrong, and a small dataset can exaggerate patterns. A "likely late" or "High risk" label is a prompt for review, never proof that a customer is unreliable.
* **Misleading responses:** the assistant only reports stored figures and says when it does not understand, instead of guessing. Predictions and risk levels are always labelled as estimates or rule-based flags.
* **Transparency:** the risk page shows the truth value of each proposition and the rules that fired; the prediction page shows the inputs, the neighbour vote, and the model's test metrics; the optimizer shows its work and compares itself with brute force.
* **Human oversight:** the optimizer recommends but never pays; the monitoring agent alerts but never moves money; final financial decisions stay with the business owner.

## Limitations

* Reports are only as accurate as the data entered.
* The UCS plan depends on the urgency-score formula in `penalty.py`; bills do not store real late fees.
* The KNN model uses a small fictional dataset; its accuracy on real customers is unknown.
* The assistant understands only its predefined keywords and cannot hold a multi-turn conversation.
* The application is local only and does not connect to banks.
