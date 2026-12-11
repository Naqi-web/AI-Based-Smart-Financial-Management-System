"""K-Nearest Neighbors late-payment model (CLO 4).

Method, as described in the proposal:

1. Load the fictional labelled records from ``dataset.py``.
2. Split 80% / 20% with ``GroupShuffleSplit`` so every customer's records sit in
   only one split. This stops the model from memorising a customer it is tested on.
3. Scale the four numeric features with a ``StandardScaler`` fitted on the
   training split only (it lives inside the pipeline, so cross-validation and the
   test split never leak into it).
4. Choose K from the odd values 1-15 with grouped 5-fold cross-validation on the
   training split only.
5. Fit on the whole training split and report accuracy, precision, recall, and
   the confusion matrix on the unseen test split.

Predictions are estimates, not facts about a customer. The model never sees a
real customer during training.
"""

from dataclasses import dataclass
from functools import lru_cache

from sklearn.metrics import accuracy_score, confusion_matrix, precision_score, recall_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, cross_val_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ai.prediction.dataset import FEATURES, SEED, TARGET, generate_records

K_CANDIDATES = tuple(range(1, 16, 2))
TEST_SIZE = 0.2


@dataclass(frozen=True)
class Evaluation:
    k: int
    cv_scores: dict[int, float]
    train_size: int
    test_size: int
    train_customers: int
    test_customers: int
    accuracy: float
    precision: float
    recall: float
    confusion: tuple[tuple[int, int], tuple[int, int]]  # rows: actual on time, actual late
    baseline_accuracy: float  # always predicting the training majority class


@dataclass(frozen=True)
class TrainedModel:
    pipeline: Pipeline
    evaluation: Evaluation


def _matrix(records: list[dict]) -> tuple[list[list[float]], list[int], list[str]]:
    x = [[float(r[name]) for name in FEATURES] for r in records]
    y = [int(r[TARGET]) for r in records]
    groups = [r["customer"] for r in records]
    return x, y, groups


def _pipeline(k: int) -> Pipeline:
    return Pipeline([("scale", StandardScaler()), ("knn", KNeighborsClassifier(n_neighbors=k))])


def train(records: list[dict] | None = None, *, seed: int = SEED) -> TrainedModel:
    """Train and evaluate the model on the fictional dataset."""
    data = records if records is not None else generate_records(seed)
    x, y, groups = _matrix(data)
    splitter = GroupShuffleSplit(n_splits=1, test_size=TEST_SIZE, random_state=seed)
    train_idx, test_idx = next(splitter.split(x, y, groups))
    x_train = [x[i] for i in train_idx]
    y_train = [y[i] for i in train_idx]
    g_train = [groups[i] for i in train_idx]
    x_test = [x[i] for i in test_idx]
    y_test = [y[i] for i in test_idx]

    folds = GroupKFold(n_splits=5)
    cv_scores: dict[int, float] = {}
    for k in K_CANDIDATES:
        scores = cross_val_score(_pipeline(k), x_train, y_train, groups=g_train, cv=folds, scoring="accuracy")
        cv_scores[k] = round(float(scores.mean()), 4)
    best_k = max(K_CANDIDATES, key=lambda k: (cv_scores[k], -k))

    pipeline = _pipeline(best_k).fit(x_train, y_train)
    predicted = pipeline.predict(x_test)
    matrix = confusion_matrix(y_test, predicted, labels=[0, 1])
    majority = 1 if sum(y_train) * 2 > len(y_train) else 0
    evaluation = Evaluation(
        k=best_k,
        cv_scores=cv_scores,
        train_size=len(train_idx),
        test_size=len(test_idx),
        train_customers=len(set(g_train)),
        test_customers=len({groups[i] for i in test_idx}),
        accuracy=round(float(accuracy_score(y_test, predicted)), 4),
        precision=round(float(precision_score(y_test, predicted, zero_division=0)), 4),
        recall=round(float(recall_score(y_test, predicted, zero_division=0)), 4),
        confusion=((int(matrix[0][0]), int(matrix[0][1])), (int(matrix[1][0]), int(matrix[1][1]))),
        baseline_accuracy=round(sum(1 for v in y_test if v == majority) / len(y_test), 4),
    )
    return TrainedModel(pipeline=pipeline, evaluation=evaluation)


@lru_cache(maxsize=1)
def default_model() -> TrainedModel:
    """Train once per process. The dataset is fixed, so the result never changes."""
    return train()


def predict_late(features: dict, model: TrainedModel | None = None) -> tuple[bool, float]:
    """Return (likely late, share of the K neighbours that were late)."""
    trained = model or default_model()
    row = [[float(features[name]) for name in FEATURES]]
    probability = float(trained.pipeline.predict_proba(row)[0][1])
    return probability >= 0.5, probability
