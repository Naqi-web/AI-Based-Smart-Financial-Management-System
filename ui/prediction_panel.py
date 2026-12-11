"""Customer Payment Prediction tab (CLO 4)."""

import streamlit as st

from ai.prediction.dataset import FEATURES, generate_records
from ai.prediction.model import default_model
from ai.prediction.predictor import predict_open_invoices
from ui.components import data_table, section_header, stat_cards
from ui.feedback import save
from ui.formatting import money


def render_prediction_panel() -> None:
    section_header(
        "Customer Payment Prediction (KNN)",
        "A K-Nearest Neighbors model trained on fictional history estimates whether each open invoice will be paid late.",
        icon="query_stats",
    )
    model, error = save(default_model)
    if error:
        st.error(error)
        return
    ev = model.evaluation
    stat_cards(
        [
            {"label": "Test accuracy", "value": f"{ev.accuracy:.0%}", "hint": f"Majority-class baseline {ev.baseline_accuracy:.0%}", "icon": "target"},
            {"label": "Precision (late)", "value": f"{ev.precision:.0%}", "hint": "Of predicted late, share truly late", "icon": "filter_center_focus"},
            {"label": "Recall (late)", "value": f"{ev.recall:.0%}", "hint": "Of truly late, share caught", "icon": "radar"},
            {"label": "Chosen K", "value": str(ev.k), "hint": "Best grouped 5-fold CV accuracy", "icon": "hub"},
        ]
    )

    predictions, error = save(predict_open_invoices)
    if error:
        st.error(error)
        return
    section_header("Open invoices", "Inputs come only from the customer's earlier settled invoices.", icon="receipt_long")
    data_table(
        [
            {
                "invoice": p.invoice_number,
                "customer": p.customer_name,
                "prediction": "Likely late" if p.likely_late else "Likely on time",
                "share": f"{p.late_share:.0%}",
                "outstanding": money(p.outstanding),
                "due": p.due_date,
                "inputs": (
                    f"{p.features['prior_late_count']} late before, avg delay {p.features['avg_prior_delay']} days, "
                    f"{p.features['relationship_days']} days as a customer"
                ),
                "history": "No settled history yet" if p.history_count == 0 else f"{p.history_count} settled invoices",
            }
            for p in predictions or []
        ],
        [
            {"key": "invoice", "label": "Invoice"},
            {"key": "customer", "label": "Customer"},
            {"key": "prediction", "label": "Prediction", "kind": "badge"},
            {"key": "share", "label": "Late neighbours"},
            {"key": "outstanding", "label": "Outstanding", "kind": "amount"},
            {"key": "due", "label": "Due"},
            {"key": "inputs", "label": "Inputs", "wrap": "true"},
            {"key": "history", "label": "Evidence", "wrap": "true"},
        ],
        empty_title="No open invoices",
        empty_message="Every invoice is paid, so there is nothing to predict.",
    )

    with st.expander("How the model was trained and evaluated"):
        records = generate_records()
        st.markdown(
            f"- **Data:** {len(records)} fictional invoice records from 32 invented customers "
            f"({sum(r['late'] for r in records)} late). No real customer is used for training.\n"
            f"- **Features:** {', '.join(FEATURES)}. The invoice's own delay is never an input.\n"
            f"- **Split:** {ev.train_size} training records ({ev.train_customers} customers) and "
            f"{ev.test_size} test records ({ev.test_customers} customers). A customer appears in only one split.\n"
            "- **Scaling:** StandardScaler fitted on the training split only, inside the pipeline.\n"
            f"- **K selection:** grouped 5-fold cross-validation on the training split. "
            + ", ".join(f"K={k}: {v:.0%}" for k, v in ev.cv_scores.items())
        )
        (tn, fp), (fn, tp) = ev.confusion
        st.markdown("**Confusion matrix on the test split**")
        data_table(
            [
                {"actual": "Actually on time", "pred_on": str(tn), "pred_late": str(fp)},
                {"actual": "Actually late", "pred_on": str(fn), "pred_late": str(tp)},
            ],
            [
                {"key": "actual", "label": ""},
                {"key": "pred_on", "label": "Predicted on time"},
                {"key": "pred_late", "label": "Predicted late"},
            ],
        )
    st.caption(
        "Predictions are estimates from a small fictional dataset and may not reflect real behaviour. "
        "Do not treat a customer as unreliable on this basis alone."
    )
