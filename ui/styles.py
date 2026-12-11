"""Light, rounded visual theme for the local workspace."""

import streamlit as st

_CSS = """
:root {
    --sf-bg: #F5F6F8;
    --sf-surface: #FFFFFF;
    --sf-surface-2: #F0F2F5;
    --sf-text: #1B2430;
    --sf-muted: #5B6675;
    --sf-faint: #8590A0;
    --sf-border: #DCE1E8;
    --sf-line: #E8ECF1;
    --sf-accent: #C8743F;
    --sf-accent-ink: #FFFFFF;
    --sf-accent-hover: #B3632F;
}

.stApp {
    background:
        radial-gradient(900px 420px at 8% -10%, rgba(200, 116, 63, 0.14), transparent 55%),
        var(--sf-bg);
    color: var(--sf-text);
    font-family: "Segoe UI", system-ui, sans-serif;
}

header[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stToolbarActions"],
[data-testid="stMainMenu"],
[data-testid="stDecoration"],
[data-testid="stElementToolbar"],
#MainMenu,
footer {
    display: none;
}

[data-testid="stExpandSidebarButton"] {
    background: var(--sf-surface) !important;
    border: 1px solid var(--sf-border) !important;
    border-radius: 999px !important;
    color: var(--sf-accent) !important;
}

[data-testid="stSidebar"] {
    background: #FFFFFF;
    border-right: 1px solid var(--sf-border);
}

[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
    padding: 1.35rem 1rem 1.1rem;
}

[data-testid="stMainBlockContainer"] {
    padding-top: 1.75rem;
    padding-bottom: 3rem;
    max-width: 1180px;
}

.stApp button {
    border-radius: 999px !important;
    font-weight: 650 !important;
    box-shadow: none !important;
}

.stApp [data-testid="stBaseButton-primary"] {
    background: var(--sf-accent) !important;
    border: 1px solid var(--sf-accent) !important;
    color: var(--sf-accent-ink) !important;
}

.stApp [data-testid="stBaseButton-primary"]:hover {
    background: var(--sf-accent-hover) !important;
    border-color: var(--sf-accent-hover) !important;
    color: var(--sf-accent-ink) !important;
}

.stApp [data-testid="stBaseButton-secondary"] {
    background: var(--sf-surface-2) !important;
    border: 1px solid var(--sf-border) !important;
    color: var(--sf-text) !important;
}

.stApp [data-testid="stBaseButton-secondary"]:hover {
    background: #E6EAEF !important;
    border-color: #C5CDD8 !important;
    color: var(--sf-text) !important;
}

[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] {
    background: transparent !important;
    border-color: transparent !important;
}

[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover {
    background: var(--sf-surface-2) !important;
    border-color: var(--sf-border) !important;
}

[data-testid="stSidebar"] .stButton > button {
    justify-content: flex-start;
    text-align: left;
    padding: 0.55rem 0.9rem;
}

[data-testid="stSidebar"] .stButton {
    margin-bottom: 0.2rem;
}

[data-testid="stWidgetLabel"] p,
[data-testid="stWidgetLabel"] label {
    font-size: 0.8rem;
    font-weight: 650;
    color: var(--sf-muted);
}

[data-testid="stTextInputRootElement"],
[data-testid="stNumberInput"] div[data-baseweb="input"],
[data-testid="stDateInput"] div[data-baseweb="input"] {
    box-sizing: border-box !important;
    height: 42px !important;
    min-height: 42px !important;
    padding: 0 !important;
    overflow: hidden;
    background: var(--sf-surface-2) !important;
    border: 1px solid var(--sf-border) !important;
    border-radius: 16px !important;
}

[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stDateInput"] input {
    box-sizing: border-box !important;
    width: 100% !important;
    height: 100% !important;
    min-height: 0 !important;
    margin: 0 !important;
    padding: 0 14px !important;
    background: transparent !important;
    border: none !important;
    border-radius: 0 !important;
    box-shadow: none !important;
    color: var(--sf-text) !important;
    line-height: 40px !important;
}

[data-testid="stTextArea"] textarea {
    border-color: var(--sf-border) !important;
    background: var(--sf-surface-2) !important;
    border-radius: 16px !important;
    color: var(--sf-text) !important;
}

[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
    box-sizing: border-box !important;
    min-height: 42px !important;
    border-color: var(--sf-border) !important;
    background: var(--sf-surface-2) !important;
    border-radius: 16px !important;
    color: var(--sf-text) !important;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--sf-surface);
    border: 1px solid var(--sf-border) !important;
    border-radius: 24px !important;
    box-shadow: 0 10px 28px rgba(16, 24, 40, 0.08);
}

div[class*="st-key-pillbar_"] {
    margin: 0.35rem 0 1.25rem;
}

/* Streamlit pulls each markdown block up by 1rem to hide a paragraph margin.
   Our HTML blocks have no such margin, so that pull made them touch or overlap
   whatever came next. Cancel it for these blocks so the normal gap shows. */
[data-testid="stMarkdownContainer"]:has(> .sf-page-header),
[data-testid="stMarkdownContainer"]:has(> .sf-section-header),
[data-testid="stMarkdownContainer"]:has(> .sf-monitor-status),
[data-testid="stMarkdownContainer"]:has(> .sf-empty),
[data-testid="stMarkdownContainer"]:has(> .sf-empty-grid) {
    margin-bottom: 0 !important;
}

.sf-page-header {
    margin-bottom: 0.75rem;
}

div[class*="st-key-pillbar_"] [data-testid="stHorizontalBlock"] {
    gap: 0.5rem !important;
    flex-wrap: wrap;
}

div[class*="st-key-pillbar_"] [data-testid="stColumn"] {
    width: fit-content !important;
    flex: 0 0 auto !important;
    min-width: 0 !important;
}

div[class*="st-key-pillbar_"] button {
    padding: 0.42rem 1rem !important;
    min-height: 2.4rem;
}

div[class*="st-key-pillbar_"] [data-testid="stBaseButton-secondary"] {
    background: transparent !important;
}

div[class*="st-key-pillbar_"] [data-testid="stBaseButton-primary"] {
    box-shadow: 0 6px 16px rgba(200, 116, 63, 0.22) !important;
}

.sf-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    margin: 0 0 1.15rem;
}

.sf-mark {
    width: 40px;
    height: 40px;
    border-radius: 999px;
    background: var(--sf-accent);
    color: var(--sf-accent-ink);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 750;
    font-size: 0.82rem;
    letter-spacing: 0.03em;
    flex: 0 0 auto;
}

.sf-brand-name {
    font-weight: 700;
    font-size: 1.05rem;
    color: var(--sf-text);
    line-height: 1.15;
}

.sf-brand-sub {
    margin-top: 2px;
    color: var(--sf-faint);
    font-size: 0.76rem;
}

.sf-side-note {
    margin-top: 1.35rem;
    color: var(--sf-faint);
    font-size: 0.75rem;
    line-height: 1.4;
}

.sf-side-footer {
    margin-top: 0.85rem;
    padding-top: 0.85rem;
    border-top: 1px solid var(--sf-border);
    color: var(--sf-faint);
    font-size: 0.78rem;
}

.sf-page-kicker {
    display: flex;
    align-items: center;
    gap: 12px;
}

.sf-page-icon,
.sf-section-icon,
.sf-stat-icon {
    font-family: "Material Symbols Rounded";
    font-weight: normal;
    font-style: normal;
    line-height: 1;
    letter-spacing: normal;
    text-transform: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-variation-settings: "FILL" 1, "wght" 500, "GRAD" 0, "opsz" 24;
}

.sf-page-icon {
    width: 46px;
    height: 46px;
    border-radius: 16px;
    background: rgba(200, 116, 63, 0.16);
    color: var(--sf-accent);
    font-size: 1.45rem;
    flex: 0 0 auto;
}

.sf-page-header h1 {
    margin: 0;
    padding: 0;
    font-size: 1.7rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.2;
    color: var(--sf-text);
}

.sf-page-header p {
    margin: 0.4rem 0 0;
    color: var(--sf-muted);
    font-size: 0.96rem;
    line-height: 1.45;
}

.sf-demo-note,
.sf-notice {
    border-radius: 16px;
    padding: 12px 14px;
    font-size: 0.88rem;
    line-height: 1.45;
    margin: 0.85rem 0 1rem;
}

.sf-demo-note {
    background: var(--sf-surface-2);
    border: 1px solid var(--sf-border);
    color: var(--sf-muted);
}

.sf-notice {
    background: rgba(200, 116, 63, 0.1);
    border: 1px solid rgba(200, 116, 63, 0.35);
    color: var(--sf-text);
}

.sf-stat-grid,
.sf-insight-grid,
.sf-empty-grid {
    display: grid;
    gap: 14px;
}

.sf-stat-grid {
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    margin: 0.85rem 0 1.1rem;
    gap: 16px;
}

.sf-stat,
.sf-insight,
.sf-empty {
    background: var(--sf-surface);
    border: 1px solid var(--sf-border);
    border-radius: 22px;
    box-shadow: 0 10px 24px rgba(16, 24, 40, 0.06);
}

.sf-stat {
    padding: 18px 18px 16px;
}

.sf-stat-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.sf-stat-icon {
    width: 34px;
    height: 34px;
    border-radius: 999px;
    background: rgba(200, 116, 63, 0.16);
    color: var(--sf-accent);
    font-size: 1.1rem;
}

.sf-stat-label {
    color: var(--sf-muted);
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.sf-stat-value {
    margin-top: 12px;
    color: var(--sf-text);
    font-size: 1.45rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
}

.sf-stat-hint {
    margin-top: 8px;
    color: var(--sf-faint);
    font-size: 0.78rem;
    line-height: 1.4;
}

.sf-section-header {
    margin-bottom: 0.35rem;
}

.sf-section-title {
    display: flex;
    align-items: center;
    gap: 10px;
}

.sf-section-icon {
    width: 28px;
    height: 28px;
    border-radius: 999px;
    background: rgba(200, 116, 63, 0.16);
    color: var(--sf-accent);
    font-size: 1rem;
}

.sf-section-header h2 {
    margin: 0;
    font-size: 1.02rem;
    font-weight: 700;
    color: var(--sf-text);
}

.sf-section-header p {
    margin: 0.3rem 0 0;
    color: var(--sf-muted);
    font-size: 0.86rem;
    line-height: 1.4;
}

.sf-detail {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    padding: 12px 0;
    border-bottom: 1px solid var(--sf-line);
}

.sf-detail:last-child {
    border-bottom: none;
    padding-bottom: 0;
}

.sf-detail-label {
    color: var(--sf-muted);
    font-size: 0.9rem;
}

.sf-detail-note {
    display: block;
    margin-top: 3px;
    color: var(--sf-faint);
    font-size: 0.76rem;
    line-height: 1.35;
}

.sf-detail-value {
    color: var(--sf-text);
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}

.sf-grid-meta {
    margin: 0.15rem 0 0.45rem;
    color: var(--sf-faint);
    font-size: 0.78rem;
    font-weight: 650;
    text-align: right;
}

div[class*="st-key-sfgrid_"] {
    border: 1px solid var(--sf-border);
    border-radius: 16px;
    background: var(--sf-surface);
    padding: 0 0 0.15rem;
    overflow: visible;
}

div[class*="st-key-sfhead_"],
div[class*="st-key-gridrow_"] {
    width: 100% !important;
    margin: 0 !important;
    padding-left: 1.35rem !important;
    padding-right: 1.35rem !important;
    box-sizing: border-box;
}

div[class*="st-key-sfhead_"] {
    background: #F7F8FA;
    border-bottom: 1px solid var(--sf-border);
    border-radius: 16px 16px 0 0;
    padding-top: 0.55rem !important;
    padding-bottom: 0.55rem !important;
}

div[class*="st-key-gridrow_"] {
    border-bottom: 1px solid var(--sf-line);
    padding-top: 0.2rem !important;
    padding-bottom: 0.2rem !important;
}

div[class*="st-key-gridrow_"]:last-child {
    border-bottom: none;
}

div[class*="st-key-gridrow_"]:hover {
    background: rgba(200, 116, 63, 0.07);
}

div[class*="st-key-sfhead_"] > [data-testid="stLayoutWrapper"],
div[class*="st-key-gridrow_"] > [data-testid="stLayoutWrapper"] {
    width: 100% !important;
    padding: 0 !important;
    margin: 0 !important;
}

div[class*="st-key-sfhead_"] > div > [data-testid="stHorizontalBlock"],
div[class*="st-key-gridrow_"] > div > [data-testid="stHorizontalBlock"] {
    display: grid !important;
    grid-template-columns: var(--sf-tracks) !important;
    align-items: center !important;
    column-gap: 0.85rem !important;
    row-gap: 0 !important;
    width: 100% !important;
}

div[class*="st-key-sfhead_"] [data-testid="stColumn"],
div[class*="st-key-gridrow_"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    align-items: stretch !important;
    width: 100% !important;
    min-width: 0 !important;
    max-width: none !important;
    min-height: 2.75rem !important;
}

div[class*="st-key-gridrow_"] [data-testid="stColumn"]:has([data-testid="stMarkdown"]) > [data-testid="stVerticalBlock"],
div[class*="st-key-gridrow_"] [data-testid="stColumn"]:has([data-testid="stMarkdown"]) [data-testid="stElementContainer"],
div[class*="st-key-gridrow_"] [data-testid="stMarkdown"],
div[class*="st-key-gridrow_"] [data-testid="stMarkdown"] > div,
div[class*="st-key-gridrow_"] [data-testid="stMarkdownContainer"] {
    display: contents !important;
}

div[class*="st-key-gridrow_"] [data-testid="stColumn"] [data-testid="stHorizontalBlock"] {
    display: flex !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    gap: 0.4rem !important;
    width: auto !important;
    grid-template-columns: none !important;
}

div[class*="st-key-sfhead_"] [data-testid="stElementContainer"],
div[class*="st-key-gridrow_"] [data-testid="stElementContainer"] {
    margin-bottom: 0 !important;
}

div[class*="st-key-sfhead_"] [data-testid="stVerticalBlock"],
div[class*="st-key-gridrow_"] [data-testid="stVerticalBlock"] {
    gap: 0 !important;
    justify-content: center !important;
}

div[class*="st-key-open_"] button,
div[class*="st-key-open_"] [data-testid="stBaseButton-tertiary"] {
    width: 100% !important;
    background: transparent !important;
    border-color: transparent !important;
    color: var(--sf-text) !important;
    justify-content: flex-start !important;
    text-align: left !important;
    padding: 0 !important;
    min-height: 0 !important;
    height: auto !important;
    font-weight: 650 !important;
    box-shadow: none !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
}

div[class*="st-key-open_"] button > div,
div[class*="st-key-open_"] button > div > span {
    display: flex !important;
    width: 100% !important;
    margin: 0 !important;
    justify-content: flex-start !important;
    align-items: center !important;
    text-align: left !important;
}

div[class*="st-key-open_"] button p,
div[class*="st-key-open_"] [data-testid="stMarkdownContainer"],
div[class*="st-key-open_"] [data-testid="stMarkdownContainer"] p {
    width: auto !important;
    max-width: 100% !important;
    margin: 0 !important;
    text-align: left !important;
    justify-content: flex-start !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    white-space: nowrap !important;
}

div[class*="st-key-open_"] button:hover,
div[class*="st-key-open_"] [data-testid="stBaseButton-tertiary"]:hover {
    background: transparent !important;
    border-color: transparent !important;
    color: var(--sf-accent) !important;
}

div[class*="st-key-gridrow_"] [data-testid="stBaseButton-secondary"] {
    padding: 0.28rem 0.72rem !important;
    min-height: 2rem !important;
    white-space: nowrap !important;
    width: auto !important;
}

.sf-table-wrap {
    overflow-x: auto;
    border: 1px solid var(--sf-border);
    border-radius: 16px;
    background: var(--sf-surface);
}

.sf-table {
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
    font-size: 0.92rem;
}

.sf-table th {
    text-align: left;
    font-weight: 700;
    color: var(--sf-muted);
    font-size: 0.72rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    padding: 18px 22px;
    border-bottom: 1px solid var(--sf-border);
    background: #F7F8FA;
}

.sf-table td {
    padding: 14px 22px;
    border-bottom: 1px solid var(--sf-line);
    color: var(--sf-text);
    vertical-align: middle;
    white-space: nowrap;
}

.sf-table td.sf-wrap {
    white-space: normal;
    min-width: 180px;
}

.sf-table tr:last-child td {
    border-bottom: none;
}

.sf-col-head,
.sf-col-text,
.sf-col-amount {
    display: flex;
    align-items: center;
    height: auto;
    min-width: 0;
    max-width: 100%;
    min-height: 0;
    margin: 0;
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    box-sizing: border-box;
}

.sf-col-head {
    min-height: 2.85rem;
    color: var(--sf-muted);
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.sf-col-text,
.sf-col-amount {
    color: var(--sf-text);
    font-size: 0.92rem;
    line-height: 1.25;
}

.sf-col-end,
.sf-col-amount {
    justify-content: flex-end;
    text-align: right;
    width: 100%;
    font-variant-numeric: tabular-nums;
}

.sf-col-amount {
    font-weight: 700;
}

.sf-info-tip {
    position: relative;
    display: inline-flex;
    width: fit-content;
    margin: 0;
    outline: none;
}

.sf-info-icon {
    width: 28px;
    height: 28px;
    border-radius: 999px;
    border: 1px solid rgba(200, 116, 63, 0.45);
    background: rgba(200, 116, 63, 0.16);
    color: var(--sf-accent);
    font-family: Georgia, "Times New Roman", serif;
    font-style: italic;
    font-weight: 700;
    font-size: 0.95rem;
    line-height: 28px;
    text-align: center;
    cursor: help;
}

.sf-info-bubble {
    visibility: hidden;
    opacity: 0;
    position: absolute;
    z-index: 40;
    right: calc(100% + 10px);
    top: 50%;
    transform: translateY(-50%);
    width: max-content;
    max-width: 280px;
    padding: 10px 12px;
    border-radius: 14px;
    background: #E6EAEF;
    border: 1px solid var(--sf-border);
    color: var(--sf-text);
    font-size: 0.8rem;
    line-height: 1.4;
    box-shadow: 0 10px 24px rgba(16, 24, 40, 0.10);
    pointer-events: none;
}

.sf-info-tip:hover .sf-info-bubble,
.sf-info-tip:focus .sf-info-bubble,
.sf-info-tip:focus-within .sf-info-bubble {
    visibility: visible;
    opacity: 1;
}

[data-testid="stVerticalBlockBorderWrapper"]:has(.sf-info-tip),
[data-testid="stVerticalBlockBorderWrapper"]:has(.sf-info-tip) [data-testid="stColumn"],
[data-testid="stVerticalBlockBorderWrapper"]:has(.sf-info-tip) [data-testid="stMarkdown"],
[data-testid="stVerticalBlockBorderWrapper"]:has(.sf-info-tip) [data-testid="stMarkdownContainer"] {
    overflow: visible !important;
}

.sf-table th.sf-num,
.sf-table td.sf-num {
    text-align: right;
    font-variant-numeric: tabular-nums;
}

.sf-table td.sf-num {
    font-weight: 700;
}

.sf-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 700;
    line-height: 1.5;
    white-space: nowrap;
}

.sf-badge-positive { background: rgba(52, 168, 115, 0.18); color: #1E7A52; }
.sf-badge-warning { background: rgba(200, 116, 63, 0.18); color: #9A5520; }
.sf-badge-danger { background: rgba(229, 115, 115, 0.18); color: #B83A3A; }
.sf-badge-neutral { background: rgba(167, 176, 189, 0.14); color: #4B5563; }

.sf-insight-grid,
.sf-empty-grid {
    grid-template-columns: 1fr 1fr;
    margin-top: 0.4rem;
}

.sf-insight {
    padding: 18px 18px 16px;
}

.sf-insight h3,
.sf-empty h3 {
    margin: 0 0 8px;
    font-size: 1.02rem;
    font-weight: 700;
    color: var(--sf-text);
}

.sf-insight p,
.sf-empty p {
    margin: 0;
    color: var(--sf-muted);
    font-size: 0.92rem;
    line-height: 1.5;
}

.sf-insight .sf-badge {
    margin-top: 14px;
}

.sf-empty {
    border-style: dashed;
    padding: 20px 18px;
    min-height: 0;
}

[data-testid="stHorizontalBlock"] .sf-empty {
    background: transparent;
    border: none;
    box-shadow: none;
    padding: 2px 0 0;
}

.sf-report-note {
    margin: 0.15rem 0 0.85rem;
    color: var(--sf-muted);
    font-size: 0.86rem;
    line-height: 1.45;
}

.sf-meta {
    margin: 0 0 0.85rem;
    color: var(--sf-text);
    font-size: 0.92rem;
    line-height: 1.5;
}

.sf-meta span {
    display: block;
    color: var(--sf-faint);
    font-size: 0.76rem;
    font-weight: 700;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    margin-bottom: 2px;
}

.st-key-add_transaction,
.st-key-add_customer,
.st-key-add_bill,
.st-key-toggle_add_invoice,
.st-key-run_agent_now {
    display: flex;
    justify-content: flex-end;
}

[data-testid="stCaptionContainer"] {
    color: var(--sf-faint);
}

.st-key-dash > [data-testid="stVerticalBlock"],
.st-key-dash[data-testid="stVerticalBlock"],
.st-key-report_board > [data-testid="stVerticalBlock"],
.st-key-report_board[data-testid="stVerticalBlock"],
.st-key-monitor > [data-testid="stVerticalBlock"],
.st-key-monitor[data-testid="stVerticalBlock"] {
    gap: 16px !important;
}

.st-key-dash [data-testid="stElementContainer"],
.st-key-report_board [data-testid="stElementContainer"],
.st-key-monitor [data-testid="stElementContainer"] {
    margin-bottom: 0 !important;
}

.st-key-dash [data-testid="stMarkdownContainer"],
.st-key-report_board [data-testid="stMarkdownContainer"],
.st-key-monitor [data-testid="stMarkdownContainer"] {
    margin-bottom: 0 !important;
}

.sf-monitor-status {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 28px;
    width: 100%;
    box-sizing: border-box;
    background: var(--sf-surface);
    border: 1px solid var(--sf-border);
    border-radius: 22px;
    box-shadow: 0 10px 24px rgba(16, 24, 40, 0.06);
    padding: 22px 24px;
}

.sf-monitor-status-lead {
    flex: 0 0 auto;
}

.sf-monitor-status-copy {
    flex: 1 1 auto;
    min-width: 16rem;
}

.sf-monitor-status .sf-dash-formula {
    margin-top: 0;
}

.sf-monitor-status .sf-dash-formula + .sf-dash-formula,
.sf-monitor-problem {
    margin-top: 6px;
}

.sf-monitor-problem {
    margin-bottom: 0;
    line-height: 1.5;
    color: var(--sf-muted);
}

[data-testid="stExpander"] details {
    background: var(--sf-surface) !important;
    border: 1px solid var(--sf-border) !important;
    border-radius: 22px !important;
}

.st-key-report_export {
    align-items: flex-end !important;
}

.st-key-dash_chart {
    background: var(--sf-surface);
    border: 1px solid var(--sf-border);
    border-radius: 22px;
    padding: 16px 18px 8px;
    box-shadow: 0 10px 24px rgba(16, 24, 40, 0.06);
}

.st-key-dash_chart > [data-testid="stVerticalBlock"],
.st-key-dash_chart[data-testid="stVerticalBlock"] {
    gap: 0 !important;
}

.sf-dash-hero,
.sf-dash-metric,
.sf-dash-card {
    background: var(--sf-surface);
    border: 1px solid var(--sf-border);
    border-radius: 22px;
    box-shadow: 0 10px 24px rgba(16, 24, 40, 0.06);
}

.sf-dash-hero {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(260px, 0.85fr);
    gap: 28px;
    align-items: center;
    padding: 22px 24px;
}

.sf-dash-hero-solo {
    grid-template-columns: 1fr;
}

.sf-report-body {
    margin-top: 16px;
}

.sf-report-body .sf-dash-split {
    margin-top: 0;
}

.sf-dash-kicker {
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--sf-muted);
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.sf-dash-icon {
    width: 32px;
    height: 32px;
    border-radius: 999px;
    background: rgba(200, 116, 63, 0.16);
    color: var(--sf-accent);
    font-family: "Material Symbols Rounded";
    font-weight: normal;
    font-style: normal;
    font-size: 1.05rem;
    line-height: 1;
    letter-spacing: normal;
    text-transform: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex: 0 0 auto;
    font-variation-settings: "FILL" 1, "wght" 500, "GRAD" 0, "opsz" 24;
}

.sf-dash-cash-value {
    margin-top: 10px;
    color: var(--sf-text);
    font-size: 2.15rem;
    font-weight: 700;
    letter-spacing: -0.03em;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
}

.sf-dash-formula,
.sf-dash-empty-note,
.sf-dash-metric-hint,
.sf-dash-quiet {
    margin: 0;
    color: var(--sf-muted);
    font-size: 0.86rem;
    line-height: 1.4;
}

.sf-dash-formula {
    margin-top: 8px;
}

.sf-dash-empty-note {
    margin-top: 12px;
    color: var(--sf-faint);
    max-width: 42rem;
}

.sf-dash-parts {
    border-left: 1px solid var(--sf-line);
    padding-left: 24px;
}

.sf-dash-part {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 11px 0;
    border-bottom: 1px solid var(--sf-line);
}

.sf-dash-part:first-child {
    padding-top: 0;
}

.sf-dash-part:last-child {
    border-bottom: none;
    padding-bottom: 0;
}

.sf-dash-part-copy {
    min-width: 0;
}

.sf-dash-part-label {
    display: block;
    color: var(--sf-text);
    font-size: 0.92rem;
    font-weight: 650;
    line-height: 1.3;
}

.sf-dash-part-note {
    display: block;
    margin-top: 2px;
    color: var(--sf-faint);
    font-size: 0.76rem;
    line-height: 1.3;
}

.sf-dash-part-value {
    color: var(--sf-text);
    font-size: 1rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}

.sf-dash-amount-plus {
    color: #1E7A52;
}

.sf-dash-amount-minus {
    color: #B83A3A;
}

.sf-dash-split {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 16px;
    margin-top: 16px;
}

.sf-dash-metric {
    padding: 16px 18px 14px;
    min-width: 0;
}

.sf-dash-metric-top,
.sf-dash-card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
}

.sf-dash-card-head {
    justify-content: flex-start;
    align-items: center;
    margin-bottom: 12px;
}

.sf-dash-metric-label {
    color: var(--sf-muted);
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.sf-dash-metric-value {
    margin-top: 10px;
    color: var(--sf-text);
    font-size: 1.45rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    line-height: 1.15;
    font-variant-numeric: tabular-nums;
}

.sf-dash-metric-hint {
    margin-top: 6px;
    color: var(--sf-faint);
    font-size: 0.8rem;
}

.sf-dash-panels {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
    align-items: start;
}

.sf-dash-card {
    padding: 16px 18px 12px;
    min-width: 0;
}

.sf-dash-card-head h2 {
    margin: 0;
    color: var(--sf-text);
    font-size: 1rem;
    font-weight: 700;
    line-height: 1.3;
}

.sf-dash-card-head p,
.sf-dash-quiet {
    margin: 2px 0 0;
    color: var(--sf-muted);
    font-size: 0.8rem;
    line-height: 1.35;
}

.sf-dash-quiet {
    margin: 0;
    padding-bottom: 4px;
}

.sf-dash-group + .sf-dash-group {
    margin-top: 12px;
}

.sf-dash-group-label {
    color: var(--sf-faint);
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.sf-dash-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 10px 0;
    border-bottom: 1px solid var(--sf-line);
}

.sf-dash-row:last-child {
    border-bottom: none;
    padding-bottom: 2px;
}

.sf-dash-row-main {
    min-width: 0;
    flex: 1 1 auto;
}

.sf-dash-row-title,
.sf-dash-row-meta {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
}

.sf-dash-row-title {
    color: var(--sf-text);
    font-size: 0.92rem;
    font-weight: 650;
    line-height: 1.3;
}

.sf-dash-row-meta {
    margin-top: 2px;
    color: var(--sf-faint);
    font-size: 0.76rem;
    line-height: 1.3;
}

.sf-dash-row-amount {
    flex: 0 0 auto;
    color: var(--sf-text);
    font-size: 0.92rem;
    font-weight: 700;
    line-height: 1.2;
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}

@media (max-width: 980px) {
    .sf-dash-hero,
    .sf-dash-split,
    .sf-dash-panels {
        grid-template-columns: 1fr;
    }

    .sf-dash-parts {
        border-left: none;
        border-top: 1px solid var(--sf-line);
        padding-left: 0;
        padding-top: 16px;
    }
}

@media (max-width: 720px) {
    .sf-stat-grid,
    .sf-insight-grid,
    .sf-empty-grid { grid-template-columns: 1fr; }
}
"""


def apply_theme() -> None:
    """Apply the shared application stylesheet."""
    st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)
