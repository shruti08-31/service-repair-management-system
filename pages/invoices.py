from __future__ import annotations

import io
import math
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config.db_connection import fetch_df
from logic.services import generate_invoice_for_job, record_invoice_payment
from utils.helpers import calculate_gst_amount, round_inr, to_decimal
from utils.role_access import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_TECHNICIAN, get_current_user

try:
    from utils.shared_ui import render_sidebar as _shared_render_sidebar
except Exception:
    _shared_render_sidebar = None

try:
    from fpdf import FPDF
    _HAS_FPDF = True
except Exception:
    FPDF = None
    _HAS_FPDF = False

st.set_page_config(
    page_title="RepairDesk | Invoices",
    page_icon="🛠️",
    layout="wide",
)

PLOTLY_CONFIG = {"displayModeBar": False}

BUSINESS: dict[str, str] = {
    "name": "RepairDesk Services Pvt. Ltd.",
    "address": "Plot 42, Civil Lines, Vadodara, Gujarat 390001",
    "state": "Gujarat",
    "gstin": "24AABCR4821K1Z5",
    "phone": "+91 265 248 9100",
    "email": "billing@repairdesk.in",
}

INVOICES_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg-canvas: #0F1117;
    --bg-surface: #1A1D27;
    --bg-doc: #212533;
    --bg-elevated: #222634;
    --border-subtle: #2A2E3B;
    --accent: #4F8CFF;
    --accent-tint: rgba(79, 140, 255, 0.14);
    --green: #22C55E;
    --amber: #F59E0B;
    --red: #EF4444;
    --text-primary: #F8FAFC;
    --text-secondary: #CBD5E1;
    --text-muted: #94A3B8;
}

html, body, [data-testid="stAppViewContainer"], .main {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    background-color: var(--bg-canvas) !important;
    color: var(--text-primary) !important;
}

#MainMenu,
[data-testid="stToolbar"],
[data-testid="stDecoration"],
.stDeployButton,
footer {
    display: none !important;
    visibility: hidden !important;
}

/* Hide heading anchor-link icons */
h1 a, h2 a, h3 a, h4 a,
[data-testid="stHeaderActionElements"] {
    display: none !important;
    visibility: hidden !important;
}

.block-container {
    padding-top: 1.15rem !important;
    padding-bottom: 2.2rem !important;
}

.inv-gap {
    margin-bottom: 24px;
}

.inv-title {
    font-size: 28px;
    font-weight: 600;
    color: var(--text-primary);
    margin: 0;
    letter-spacing: -0.02em;
    line-height: 1.2;
}

.inv-subtitle {
    font-size: 13.5px;
    color: var(--text-muted);
    margin: 4px 0 0 0;
}

.inv-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
}

.inv-doc-card {
    background: var(--bg-doc);
    border: 1px solid #353B4E;
    border-radius: 12px;
    padding: 24px 26px;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.35);
}

.inv-icon-circle {
    width: 36px;
    height: 36px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.35);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    flex-shrink: 0;
}

.inv-kpi-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--text-muted);
}

.inv-kpi-value {
    font-size: 22px;
    font-weight: 700;
    color: var(--text-primary);
    line-height: 1.25;
}

.inv-kpi-caption {
    font-size: 11.5px;
    color: var(--text-muted);
    margin-top: 2px;
}

.inv-tile {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
}

.inv-item-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.26);
    margin-bottom: 10px;
}

.inv-bar-track {
    width: 100%;
    height: 8px;
    border-radius: 999px;
    background: #2A2F3F;
    overflow: hidden;
    margin: 6px 0;
}

.inv-bar-fill {
    height: 100%;
    border-radius: 999px;
    transition: width 0.2s ease;
}

[data-testid="stSidebar"] {
    background-color: #131620 !important;
    border-right: 1px solid var(--border-subtle) !important;
}

[data-testid="stSidebar"] .stButton > button[kind="primary"],
div[data-testid="stButton"] > button[kind="primary"],
div[data-testid="stFormSubmitButton"] > button[kind="primary"] {
    background-color: var(--accent) !important;
    border: 1px solid var(--accent) !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
}

input:focus, textarea:focus, select:focus, button:focus-visible {
    outline: 2px solid var(--accent) !important;
    outline-offset: 1px !important;
}
</style>
"""


# --- Shared Helpers ---

def inject_css() -> None:
    """Injects the dark SaaS stylesheet for the Invoices page."""
    st.markdown(INVOICES_CSS, unsafe_allow_html=True)


def format_inr(amount: Any, decimals: int = 2) -> str:
    """Formats INR values in Indian grouping style (default 2 decimals like ₹2,200.70)."""
    if amount is None or amount == "":
        return "—"
    if isinstance(amount, float) and (math.isnan(amount) or math.isinf(amount)):
        return "—"
    try:
        q_str = "0.01" if decimals == 2 else "1"
        val = Decimal(str(amount)).quantize(Decimal(q_str), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return "—"

    sign = "-" if val < 0 else ""
    abs_val = abs(val)
    if decimals == 2:
        whole, frac = f"{abs_val:.2f}".split(".")
        suffix = f".{frac}"
    else:
        whole = f"{abs_val:.0f}"
        suffix = ""

    if len(whole) <= 3:
        grouped = whole
    else:
        last3 = whole[-3:]
        rest = whole[:-3]
        chunks: list[str] = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        chunks.reverse()
        grouped = ",".join(chunks) + "," + last3

    return f"{sign}₹{grouped}{suffix}"


def format_phone(phone: Any) -> str:
    """Formats 10-digit Indian numbers as '+91 90011 87850', or '—' when empty."""
    if phone is None:
        return "—"
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 10:
        return f"+91 {digits[:5]} {digits[5:]}"
    cleaned = str(phone).strip()
    return cleaned if cleaned else "—"


def format_date_dd_mmm_yyyy(val: Any) -> str:
    """Formats dates as 'DD MMM YYYY' (e.g., '24 Oct 2026'), or '—' when empty."""
    if val is None or val == "" or (isinstance(val, float) and math.isnan(val)):
        return "—"
    if isinstance(val, datetime):
        return val.strftime("%d %b %Y")
    if isinstance(val, date):
        return val.strftime("%d %b %Y")
    parsed = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            parsed = datetime.strptime(str(val)[:19], fmt)
            break
        except ValueError:
            continue
    return parsed.strftime("%d %b %Y") if parsed else str(val)


def clean_technician_display_name(name: Any) -> str:
    """Removes any trailing ' Tech-50' suffix for display only."""
    if name is None:
        return "—"
    s = str(name).strip()
    if not s or s.lower() in ("none", "nan"):
        return "—"
    return re.sub(r"\s+Tech-\d+\s*$", "", s, flags=re.IGNORECASE).strip() or s


def badge(text: str, tone: str = "neutral") -> str:
    """Renders an inline status pill badge with semantic colors."""
    palette = {
        "success": ("rgba(34, 197, 94, 0.16)", "#86EFAC", "rgba(34, 197, 94, 0.4)"),
        "warning": ("rgba(245, 158, 11, 0.16)", "#FCD34D", "rgba(245, 158, 11, 0.4)"),
        "danger": ("rgba(239, 68, 68, 0.16)", "#FCA5A5", "rgba(239, 68, 68, 0.4)"),
        "info": ("rgba(79, 140, 255, 0.16)", "#93C5FD", "rgba(79, 140, 255, 0.4)"),
        "neutral": ("#222634", "#CBD5E1", "#2A2E3B"),
    }
    bg, fg, border = palette.get(tone, palette["neutral"])
    return (
        f'<span style="display:inline-block;padding:2px 9px;border-radius:999px;'
        f'font-size:11.5px;font-weight:600;background:{bg};color:{fg};border:1px solid {border};">'
        f"{text}</span>"
    )


def normalize_payment_status(paid: Any, total: Any, stored_status: Any = None) -> str:
    """Computes or normalizes Paid / Partial / Unpaid status."""
    p_val = to_decimal(paid)
    t_val = to_decimal(total)
    if p_val >= t_val and t_val > Decimal("0.00"):
        return "Paid"
    if Decimal("0.00") < p_val < t_val:
        return "Partial"
    if p_val <= Decimal("0.00"):
        return "Unpaid"
    if stored_status is not None and str(stored_status).strip():
        st_low = str(stored_status).strip().lower()
        if "paid" in st_low and "partial" not in st_low and "un" not in st_low:
            return "Paid"
        if "partial" in st_low:
            return "Partial"
    return "Unpaid"


def payment_color_and_tone(status_label: str) -> tuple[str, str]:
    """Returns hex color and badge tone for Paid (#22C55E), Partial (#F59E0B), or Unpaid (#EF4444)."""
    if status_label == "Paid":
        return "#22C55E", "success"
    if status_label == "Partial":
        return "#F59E0B", "warning"
    return "#EF4444", "danger"


def payment_bar(paid: Any, total: Any, status_label: str | None = None) -> str:
    """Renders a payment progress bar filled to paid/total in the status color."""
    p_dec = to_decimal(paid)
    t_dec = to_decimal(total)
    st_lbl = status_label or normalize_payment_status(p_dec, t_dec)
    bar_hex, _ = payment_color_and_tone(st_lbl)

    if t_dec > Decimal("0.00"):
        pct = float((p_dec / t_dec) * Decimal("100"))
        pct = max(0.0, min(100.0, pct))
    else:
        pct = 0.0

    due_dec = max(Decimal("0.00"), round_inr(t_dec - p_dec))
    caption_txt = "Paid in full" if due_dec <= Decimal("0.00") else f"{format_inr(p_dec, 2)} paid · {format_inr(due_dec, 2)} due"

    return (
        f'<div class="inv-bar-track">'
        f'<div class="inv-bar-fill" style="width:{pct:.1f}%;background:{bar_hex};"></div>'
        f"</div>"
        f'<div style="font-size:12px;color:#94A3B8;">{caption_txt}</div>'
    )


def invoice_age(issued_at: Any, is_settled: bool = False) -> tuple[int, str]:
    """Computes age in days since IssuedAt and a readable label like '48 days old'."""
    if is_settled or issued_at is None or issued_at == "":
        return 0, ""
    parsed = None
    if isinstance(issued_at, datetime):
        parsed = issued_at.date()
    elif isinstance(issued_at, date):
        parsed = issued_at
    else:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed = datetime.strptime(str(issued_at)[:19], fmt).date()
                break
            except ValueError:
                continue
    if parsed is None:
        return 0, ""
    days = max(0, (date.today() - parsed).days)
    return days, f"{days} day old" if days == 1 else f"{days} days old"


def render_sidebar(active_page: str = "Invoices", db_connected: bool = True, checkpoint: str = "S34_Invoice_Management.png") -> None:
    """Renders the navigation sidebar matching the RepairDesk layout."""
    if _shared_render_sidebar is not None:
        _shared_render_sidebar(active_page=active_page, db_connected=db_connected, checkpoint=checkpoint)
        return

    user = get_current_user() or {}
    role = str(user.get("role", ROLE_ADMIN))
    name = str(user.get("display_name", "User"))
    initials = "".join(w[0].upper() for w in name.split() if w)[:2] or "U"

    with st.sidebar:
        st.markdown(
            """
            <div style="padding:2px 0 12px 0;border-bottom:1px solid #2A2E3B;margin-bottom:12px;">
                <div style="font-size:16px;font-weight:700;color:#F8FAFC;">🛠️ RepairDesk</div>
                <div style="font-size:12px;color:#94A3B8;">Service &amp; Repair Management</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for ico, lbl, route in [
            ("📊", "Dashboard", "dashboard"),
            ("👥", "Customers", "customers"),
            ("📦", "Products", "products"),
            ("📝", "Service Requests", "service-requests"),
            ("🧑‍🔧", "Technicians", "technicians"),
            ("🔧", "Repairs", "repairs"),
            ("⚙️", "Spare Parts", "spare-parts"),
            ("🧾", "Invoices", "invoices"),
            ("📈", "Reports", "reports"),
        ]:
            is_act = lbl.lower() == active_page.lower()
            if st.button(f"{ico}  {lbl}", key=f"inv_nav_{route}", type="primary" if is_act else "secondary", use_container_width=True):
                try:
                    st.switch_page(route)
                except Exception:
                    st.rerun()

        if st.query_params.get("dev") == "1":
            st.caption(f"Checkpoint: `{checkpoint}`")

        st.divider()
        dot_hex = "#22C55E" if db_connected else "#EF4444"
        conn_txt = "Database connected" if db_connected else "Disconnected"
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:8px;font-size:12px;color:#CBD5E1;margin-bottom:10px;">'
            f'<span style="width:8px;height:8px;border-radius:50%;background:{dot_hex};display:inline-block;"></span>'
            f"<span>{conn_txt}</span></div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div style="background:#1A1D27;border:1px solid #2A2E3B;border-radius:10px;padding:10px 12px;margin-bottom:8px;">'
            f'<div style="display:flex;align-items:center;gap:10px;">'
            f'<div class="inv-icon-circle" style="font-size:12px;font-weight:700;color:#F8FAFC;">{initials}</div>'
            f'<div><div style="font-size:13px;font-weight:600;color:#F8FAFC;">{name}</div>'
            f'<div style="margin-top:3px;">{badge(role, "info")}</div></div></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("🚪 Sign out", key="inv_signout_btn", use_container_width=True):
            st.session_state["auth_user"] = None
            st.rerun()


def _build_invoice_pdf_bytes(
    inv_row: dict[str, Any],
    cust_row: dict[str, Any],
    job_row: dict[str, Any],
    line_items: list[dict[str, str]],
    role: str,
) -> bytes | None:
    """Generates a clean PDF invoice using 'Rs.' (safe for standard PDF fonts without missing ₹ glyph)."""
    if not _HAS_FPDF or FPDF is None:
        return None

    def _rs(val: Any, dec: int = 2) -> str:
        s = format_inr(val, dec)
        return s.replace("₹", "Rs. ") if s != "—" else "Rs. 0.00"

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 8, BUSINESS["name"], ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, BUSINESS["address"], ln=True)
    pdf.cell(0, 5, f"GSTIN: {BUSINESS['gstin']} | Email: {BUSINESS['email']}", ln=True)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, f"Invoice: {inv_row.get('InvoiceNumber') or '—'}   |   Issued: {format_date_dd_mmm_yyyy(inv_row.get('IssuedAt'))}", ln=True)
    pdf.ln(3)

    c_name = str(cust_row.get("FullName") or "—")
    c_addr = f"{cust_row.get('StreetAddress') or ''}, {cust_row.get('City') or ''}, {cust_row.get('StateName') or ''}".strip(", ")
    c_gstin = str(cust_row.get("GSTIN") or "").strip() or "Individual"
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 5, "Bill To:", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"{c_name} ({c_gstin})", ln=True)
    if c_addr:
        pdf.cell(0, 5, c_addr, ln=True)
    if role == ROLE_ADMIN and cust_row.get("PhoneNumber"):
        pdf.cell(0, 5, f"Phone: {format_phone(cust_row.get('PhoneNumber'))}", ln=True)

    dev_str = f"{job_row.get('BrandName') or ''} {job_row.get('ModelName') or ''}".strip() or "—"
    tech_str = clean_technician_display_name(job_row.get("TechnicianName"))
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 5, "Service Details:", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Device: {dev_str} | Serial: {job_row.get('SerialNumber') or '—'} | Job #{job_row.get('JobID') or '—'} | Tech: {tech_str}", ln=True)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(76, 6, "Description", border=1)
    pdf.cell(16, 6, "Qty", border=1, align="R")
    pdf.cell(30, 6, "Rate", border=1, align="R")
    pdf.cell(20, 6, "GST %", border=1, align="R")
    pdf.cell(38, 6, "Amount", border=1, align="R", ln=True)

    pdf.set_font("Helvetica", "", 9)
    for item in line_items:
        desc = str(item.get("Description", ""))[:42]
        qty_s = str(item.get("Qty", "1"))
        rate_s = _rs(item.get("RateNum", 0), 2)
        gst_s = str(item.get("GSTPct", "18%"))
        amt_s = _rs(item.get("AmountNum", 0), 2)
        pdf.cell(76, 6, desc, border=1)
        pdf.cell(16, 6, qty_s, border=1, align="R")
        pdf.cell(30, 6, rate_s, border=1, align="R")
        pdf.cell(20, 6, gst_s, border=1, align="R")
        pdf.cell(38, 6, amt_s, border=1, align="R", ln=True)

    pdf.ln(4)
    sub_v = to_decimal(inv_row.get("SubtotalINR"))
    gst_v = to_decimal(inv_row.get("GSTAmountINR"))
    tot_v = to_decimal(inv_row.get("TotalAmountINR"))
    paid_v = to_decimal(inv_row.get("PaidAmountINR"))
    due_v = max(Decimal("0.00"), round_inr(tot_v - paid_v))

    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(0, 5.5, f"Subtotal: {_rs(sub_v, 2)}", ln=True, align="R")
    pdf.cell(0, 5.5, f"GST: {_rs(gst_v, 2)}", ln=True, align="R")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, f"Grand Total: {_rs(tot_v, 2)}", ln=True, align="R")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.cell(0, 5.5, f"Paid: {_rs(paid_v, 2)}   |   Balance Due: {_rs(due_v, 2)}", ln=True, align="R")
    pdf.ln(6)

    status_stamp = "PAID" if due_v <= Decimal("0.00") else "UNPAID"
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, f"Thank you for choosing RepairDesk   [{status_stamp}]", ln=True)

    out = pdf.output(dest="S")
    if isinstance(out, (bytes, bytearray)):
        return bytes(out)
    return str(out).encode("latin-1", errors="replace")


# --- Role-Scoped Queries (Parameterized SQL) ---

def _role_scope_sql(role: str, technician_id: int | None, customer_id: int | None) -> tuple[str, list[Any]]:
    if role == ROLE_TECHNICIAN and technician_id is not None:
        return " AND rj.[TechnicianID] = ?", [int(technician_id)]
    if role == ROLE_CUSTOMER and customer_id is not None:
        return " AND c.[CustomerID] = ?", [int(customer_id)]
    return "", []


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_billing_summary_and_tiles(role: str, technician_id: int | None, customer_id: int | None) -> dict[str, Any]:
    scope_sql, scope_params = _role_scope_sql(role, technician_id, customer_id)

    kpi_df = fetch_df(
        f"""
        SELECT
            COUNT(*) AS InvoiceCount,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS TotalBilledINR,
            ISNULL(SUM(inv.[PaidAmountINR]), 0) AS TotalCollectedINR,
            ISNULL(SUM(inv.[TotalAmountINR] - inv.[PaidAmountINR]), 0) AS TotalOutstandingINR,
            ISNULL(SUM(inv.[GSTAmountINR]), 0) AS TotalGSTINR,
            ISNULL(MIN(inv.[TotalAmountINR]), 0) AS MinAmountINR,
            ISNULL(MAX(inv.[TotalAmountINR]), 0) AS MaxAmountINR
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1 {scope_sql}
        """,
        scope_params,
    )

    rows_df = fetch_df(
        f"""
        SELECT
            inv.[InvoiceID],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            inv.[PaymentStatus],
            inv.[IssuedAt],
            p.[DeviceCategory]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1 {scope_sql}
        """,
        scope_params,
    )

    paid_cnt = partial_cnt = unpaid_cnt = 0
    paid_amt = partial_due = unpaid_due = Decimal("0.00")
    age_buckets = {"0–30 days": Decimal("0.00"), "31–60 days": Decimal("0.00"), "60+ days": Decimal("0.00")}

    if not rows_df.empty:
        for _, r in rows_df.iterrows():
            tot_d = to_decimal(r.get("TotalAmountINR"))
            paid_d = to_decimal(r.get("PaidAmountINR"))
            due_d = max(Decimal("0.00"), round_inr(tot_d - paid_d))
            st_lbl = normalize_payment_status(paid_d, tot_d, r.get("PaymentStatus"))
            if st_lbl == "Paid":
                paid_cnt += 1
                paid_amt = round_inr(paid_amt + tot_d)
            elif st_lbl == "Partial":
                partial_cnt += 1
                partial_due = round_inr(partial_due + due_d)
            else:
                unpaid_cnt += 1
                unpaid_due = round_inr(unpaid_due + due_d)

            if due_d > Decimal("0.00"):
                d_age, _ = invoice_age(r.get("IssuedAt"), is_settled=False)
                if d_age <= 30:
                    age_buckets["0–30 days"] = round_inr(age_buckets["0–30 days"] + due_d)
                elif d_age <= 60:
                    age_buckets["31–60 days"] = round_inr(age_buckets["31–60 days"] + due_d)
                else:
                    age_buckets["60+ days"] = round_inr(age_buckets["60+ days"] + due_d)

    base = kpi_df.iloc[0].to_dict() if not kpi_df.empty else {}
    base.update(
        {
            "PaidCount": paid_cnt,
            "PartialCount": partial_cnt,
            "UnpaidCount": unpaid_cnt,
            "PaidTotalINR": float(paid_amt),
            "PartialDueINR": float(partial_due),
            "UnpaidDueINR": float(unpaid_due),
            "AgeBuckets": age_buckets,
        }
    )
    return base


@st.cache_data(ttl=60, show_spinner=False)
def _get_device_categories_list() -> list[str]:
    df = fetch_df(
        """
        SELECT DISTINCT ISNULL(NULLIF(LTRIM(RTRIM([DeviceCategory])), N''), N'Other') AS CatName
        FROM [dbo].[Products]
        ORDER BY CatName ASC
        """
    )
    return df["CatName"].dropna().astype(str).tolist() if not df.empty else []


@st.cache_data(ttl=60, show_spinner=False)
def _get_needs_followup_invoices(role: str, technician_id: int | None, customer_id: int | None, limit: int = 5) -> pd.DataFrame:
    scope_sql, scope_params = _role_scope_sql(role, technician_id, customer_id)
    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[IssuedAt],
            inv.[SubtotalINR],
            inv.[GSTAmountINR],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS DueINR,
            inv.[PaymentStatus],
            c.[FullName] AS CustomerName
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE (inv.[TotalAmountINR] - inv.[PaidAmountINR]) > 0 {scope_sql}
        ORDER BY (inv.[TotalAmountINR] - inv.[PaidAmountINR]) DESC, inv.[IssuedAt] ASC
        """,
        scope_params,
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_billing_charts_data(role: str, technician_id: int | None, customer_id: int | None) -> dict[str, pd.DataFrame]:
    scope_sql, scope_params = _role_scope_sql(role, technician_id, customer_id)

    monthly_df = fetch_df(
        f"""
        SELECT
            DATEFROMPARTS(YEAR(inv.[IssuedAt]), MONTH(inv.[IssuedAt]), 1) AS BillingMonth,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS BilledINR,
            ISNULL(SUM(inv.[PaidAmountINR]), 0) AS CollectedINR
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1 {scope_sql}
        GROUP BY DATEFROMPARTS(YEAR(inv.[IssuedAt]), MONTH(inv.[IssuedAt]), 1)
        ORDER BY BillingMonth ASC
        """,
        scope_params,
    )

    gst_rate_df = fetch_df(
        f"""
        SELECT
            CAST(rp.[GSTRatePercent] AS INT) AS GSTRate,
            ISNULL(SUM(CAST(ROUND(rp.[QuantityUsed] * rp.[UnitPriceINR] * rp.[GSTRatePercent] / 100.0, 2) AS DECIMAL(14,2))), 0) AS GSTAmountINR
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[Invoices] inv ON rp.[JobID] = inv.[JobID]
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1 {scope_sql}
        GROUP BY CAST(rp.[GSTRatePercent] AS INT)
        ORDER BY GSTRate ASC
        """,
        scope_params,
    )

    cat_rev_df = fetch_df(
        f"""
        SELECT
            ISNULL(NULLIF(LTRIM(RTRIM(p.[DeviceCategory])), N''), N'Other') AS DeviceCategory,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS RevenueINR
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1 {scope_sql}
        GROUP BY ISNULL(NULLIF(LTRIM(RTRIM(p.[DeviceCategory])), N''), N'Other')
        ORDER BY RevenueINR DESC
        """,
        scope_params,
    )

    return {
        "monthly": monthly_df,
        "gst_rate": gst_rate_df,
        "category_revenue": cat_rev_df,
    }


@st.cache_data(ttl=60, show_spinner=False)
def _search_invoices_paginated(
    role: str,
    technician_id: int | None,
    customer_id: int | None,
    search_q: str,
    status_filter: str,
    category_filter: str,
    date_from: date | None,
    date_to: date | None,
    min_amt: float,
    max_amt: float,
    sort_by: str,
    page: int,
    page_size: int,
) -> tuple[pd.DataFrame, int, pd.DataFrame]:
    scope_sql, params = _role_scope_sql(role, technician_id, customer_id)
    where_clauses = ["1=1", "inv.[TotalAmountINR] BETWEEN ? AND ?"]
    params.extend([float(min_amt), float(max_amt)])

    if search_q.strip():
        pat = f"%{search_q.strip()}%"
        where_clauses.append(
            "(inv.[InvoiceNumber] LIKE ? OR c.[FullName] LIKE ? OR p.[SerialNumber] LIKE ? OR CAST(inv.[JobID] AS NVARCHAR(20)) LIKE ?)"
        )
        params.extend([pat, pat, pat, pat])

    if status_filter == "Paid":
        where_clauses.append("inv.[PaidAmountINR] >= inv.[TotalAmountINR] AND inv.[TotalAmountINR] > 0")
    elif status_filter == "Partial":
        where_clauses.append("inv.[PaidAmountINR] > 0 AND inv.[PaidAmountINR] < inv.[TotalAmountINR]")
    elif status_filter == "Unpaid":
        where_clauses.append("inv.[PaidAmountINR] <= 0")

    if category_filter != "All":
        where_clauses.append("p.[DeviceCategory] = ?")
        params.append(category_filter)

    if date_from is not None and date_to is not None:
        where_clauses.append("CAST(inv.[IssuedAt] AS DATE) BETWEEN ? AND ?")
        params.extend([date_from, date_to])

    where_sql = " AND ".join(where_clauses) + scope_sql

    order_map = {
        "Newest first": "inv.[IssuedAt] DESC, inv.[InvoiceID] DESC",
        "Oldest first": "inv.[IssuedAt] ASC, inv.[InvoiceID] ASC",
        "Highest amount": "inv.[TotalAmountINR] DESC, inv.[InvoiceID] DESC",
        "Highest balance due": "(inv.[TotalAmountINR] - inv.[PaidAmountINR]) DESC, inv.[InvoiceID] DESC",
        "Oldest unpaid": "CASE WHEN (inv.[TotalAmountINR] - inv.[PaidAmountINR]) > 0 THEN 0 ELSE 1 END ASC, inv.[IssuedAt] ASC",
    }
    order_sql = order_map.get(sort_by, "inv.[IssuedAt] DESC, inv.[InvoiceID] DESC")

    base_from = """
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
    """

    cnt_df = fetch_df(f"SELECT COUNT(*) AS TotalFiltered {base_from} WHERE {where_sql};", params)
    total_filtered = int(cnt_df.iloc[0]["TotalFiltered"]) if not cnt_df.empty else 0

    all_filtered_df = fetch_df(
        f"""
        SELECT
            inv.[InvoiceID], inv.[InvoiceNumber], inv.[JobID],
            c.[CustomerID], c.[FullName] AS CustomerName, c.[PhoneNumber] AS CustomerPhone, c.[City] AS CustomerCity,
            p.[ProductID], p.[DeviceCategory], p.[BrandName], p.[ModelName], p.[SerialNumber],
            t.[FullName] AS TechnicianName,
            inv.[IssuedAt], inv.[SubtotalINR], inv.[GSTAmountINR], inv.[TotalAmountINR], inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS BalanceDueINR,
            inv.[PaymentStatus]
        {base_from}
        WHERE {where_sql}
        ORDER BY {order_sql};
        """,
        params,
    )

    safe_page = max(1, int(page))
    offset_rows = (safe_page - 1) * int(page_size)
    page_df = fetch_df(
        f"""
        SELECT
            inv.[InvoiceID], inv.[InvoiceNumber], inv.[JobID],
            c.[CustomerID], c.[FullName] AS CustomerName, c.[PhoneNumber] AS CustomerPhone, c.[City] AS CustomerCity,
            p.[ProductID], p.[DeviceCategory], p.[BrandName], p.[ModelName], p.[SerialNumber],
            t.[FullName] AS TechnicianName,
            inv.[IssuedAt], inv.[SubtotalINR], inv.[GSTAmountINR], inv.[TotalAmountINR], inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS BalanceDueINR,
            inv.[PaymentStatus]
        {base_from}
        WHERE {where_sql}
        ORDER BY {order_sql}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """,
        [*params, offset_rows, int(page_size)],
    )
    return page_df, total_filtered, all_filtered_df


@st.cache_data(ttl=60, show_spinner=False)
def _get_unbilled_completed_jobs() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            rj.[JobID],
            rj.[LabourChargeINR],
            rj.[CompletedAt],
            c.[FullName] AS CustomerName,
            p.[BrandName],
            p.[ModelName]
        FROM [dbo].[RepairJobs] rj
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE rj.[JobStatus] = N'Completed'
          AND inv.[InvoiceID] IS NULL
        ORDER BY rj.[JobID] DESC
        """
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_next_invoice_number() -> str:
    yr = datetime.now().year
    df = fetch_df("SELECT [InvoiceNumber] FROM [dbo].[Invoices];")
    max_seq = 150
    if not df.empty:
        for val in df["InvoiceNumber"].dropna().tolist():
            m = re.search(r"(\d+)$", str(val).strip())
            if m:
                max_seq = max(max_seq, int(m.group(1)))
    return f"INV-{yr}-{max_seq + 1:04d}"


@st.cache_data(ttl=60, show_spinner=False)
def _get_invoice_detail_bundle(invoice_id: int) -> dict[str, Any]:
    inv_df = fetch_df(
        """
        SELECT
            inv.[InvoiceID], inv.[InvoiceNumber], inv.[JobID], inv.[IssuedAt],
            inv.[SubtotalINR], inv.[GSTAmountINR], inv.[TotalAmountINR], inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS BalanceDueINR,
            inv.[PaymentStatus],
            rj.[JobStatus], rj.[LabourChargeINR], rj.[DiagnosisNotes], rj.[RepairNotes], rj.[CompletedAt],
            p.[ProductID], p.[DeviceCategory], p.[BrandName], p.[ModelName], p.[SerialNumber],
            t.[TechnicianID], t.[FullName] AS TechnicianName, t.[PhoneNumber] AS TechnicianPhone, t.[Specialization],
            c.[CustomerID], c.[FullName] AS CustomerName, c.[PhoneNumber] AS CustomerPhone,
            c.[Email] AS CustomerEmail, c.[City] AS CustomerCity, c.[StateName] AS CustomerState,
            c.[StreetAddress] AS CustomerAddress, c.[GSTIN] AS CustomerGSTIN
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE inv.[InvoiceID] = ?
        """,
        (int(invoice_id),),
    )
    parts_df = fetch_df(
        """
        SELECT
            sp.[PartCode],
            sp.[PartName],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            rp.[GSTRatePercent],
            CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2)) AS LineSubtotalINR
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE rp.[JobID] = (SELECT [JobID] FROM [dbo].[Invoices] WHERE [InvoiceID] = ?)
        """,
        (int(invoice_id),),
    )
    return {
        "row": inv_df.iloc[0].to_dict() if not inv_df.empty else None,
        "parts": parts_df,
    }


# --- Dialogs: Generate Invoice & Record Payment ---

@st.dialog("Generate invoice")
def _open_generate_invoice_dialog() -> None:
    jobs_df = _get_unbilled_completed_jobs()
    if jobs_df.empty:
        st.info("No completed unbilled repair jobs are available to generate an invoice.")
        return

    labels: list[str] = []
    job_meta: dict[str, dict[str, Any]] = {}
    for _, r in jobs_df.iterrows():
        jid = int(r["JobID"])
        cname = clean_technician_display_name(r.get("CustomerName"))
        dev = f"{r.get('BrandName') or ''} {r.get('ModelName') or ''}".strip()
        lbl = f"Job #{jid} · {cname} · {dev}"
        labels.append(lbl)
        job_meta[lbl] = r.to_dict()

    selected_lbl = st.selectbox("Job", options=labels)
    chosen_job = job_meta[selected_lbl]
    jid = int(chosen_job["JobID"])
    next_inv_no = _get_next_invoice_number()

    labour_amt = to_decimal(chosen_job.get("LabourChargeINR"))
    labour_gst = calculate_gst_amount(labour_amt, Decimal("18.00"))

    parts_df = fetch_df(
        """
        SELECT sp.[PartName], rp.[QuantityUsed], rp.[UnitPriceINR], rp.[GSTRatePercent]
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE rp.[JobID] = ?
        """,
        (jid,),
    )

    parts_sub = Decimal("0.00")
    parts_gst = Decimal("0.00")
    part_lines_txt: list[str] = []
    if not parts_df.empty:
        for _, pr in parts_df.iterrows():
            qty_d = to_decimal(pr.get("QuantityUsed"), "0")
            rate_d = to_decimal(pr.get("UnitPriceINR"))
            gst_r = to_decimal(pr.get("GSTRatePercent"))
            sub_d = round_inr(qty_d * rate_d)
            gst_d = calculate_gst_amount(sub_d, gst_r)
            parts_sub = round_inr(parts_sub + sub_d)
            parts_gst = round_inr(parts_gst + gst_d)
            part_lines_txt.append(
                f"{pr.get('PartName')} × {int(qty_d)} × {format_inr(rate_d, 2)} ({gst_r:.0f}% GST)"
            )

    subtotal_d = round_inr(labour_amt + parts_sub)
    total_gst_d = round_inr(labour_gst + parts_gst)
    grand_total_d = round_inr(subtotal_d + total_gst_d)

    with st.container(border=True):
        st.markdown("**Invoice Preview**")
        st.write(f"Labour charge: **{format_inr(labour_amt, 2)}**")
        if part_lines_txt:
            for pl in part_lines_txt:
                st.write(f"Part: {pl}")
        else:
            st.caption("No spare parts recorded on this job.")
        st.write(f"Subtotal: **{format_inr(subtotal_d, 2)}** · GST: **{format_inr(total_gst_d, 2)}**")
        st.write(f"Grand total: **{format_inr(grand_total_d, 2)}**")

    with st.form("inv_gen_dialog_form", clear_on_submit=False):
        st.text_input("Invoice number", value=next_inv_no, disabled=True)
        gen_btn = st.form_submit_button("Generate invoice", type="primary", use_container_width=True)
        can_btn = st.form_submit_button("Cancel", use_container_width=True)

    if can_btn:
        st.rerun()

    if gen_btn:
        # Guard against uncompleted or already-invoiced jobs
        chk = fetch_df(
            """
            SELECT rj.[JobStatus], inv.[InvoiceID]
            FROM [dbo].[RepairJobs] rj
            LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
            WHERE rj.[JobID] = ?
            """,
            (jid,),
        )
        if chk.empty or str(chk.iloc[0].get("JobStatus")) != "Completed":
            st.error("Invoice can only be generated for a Completed repair job.")
            return
        if pd.notna(chk.iloc[0].get("InvoiceID")):
            st.error("An invoice has already been generated for this repair job.")
            return

        try:
            new_inv_id = generate_invoice_for_job(jid, next_inv_no, 0.0)
            st.cache_data.clear()
            st.session_state["selected_invoice_id"] = int(new_inv_id)
            st.toast(f"Invoice {next_inv_no} generated")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not generate invoice: {exc}")


@st.dialog("Record payment")
def _open_record_payment_dialog(preselected_invoice_id: int | None = None) -> None:
    unsettled_df = fetch_df(
        """
        SELECT
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS DueINR,
            c.[FullName] AS CustomerName
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE (inv.[TotalAmountINR] - inv.[PaidAmountINR]) > 0
        ORDER BY inv.[InvoiceID] DESC
        """
    )
    if unsettled_df.empty:
        st.info("No Partial or Unpaid invoices require payment.")
        return

    labels: list[str] = []
    inv_map: dict[str, dict[str, Any]] = {}
    default_idx = 0
    for _, r in unsettled_df.iterrows():
        iid = int(r["InvoiceID"])
        due_str = format_inr(r.get("DueINR"), 2)
        lbl = f"{r.get('InvoiceNumber')} · {clean_technician_display_name(r.get('CustomerName'))} · {due_str} due"
        labels.append(lbl)
        inv_map[lbl] = r.to_dict()
        if preselected_invoice_id is not None and iid == int(preselected_invoice_id):
            default_idx = len(labels) - 1

    chosen_lbl = st.selectbox("Invoice", options=labels, index=default_idx)
    inv_rec = inv_map[chosen_lbl]
    iid = int(inv_rec["InvoiceID"])
    cur_paid = to_decimal(inv_rec.get("PaidAmountINR"))
    cur_total = to_decimal(inv_rec.get("TotalAmountINR"))
    cur_due = max(Decimal("0.00"), round_inr(cur_total - cur_paid))

    with st.form("inv_pay_dialog_form", clear_on_submit=False):
        amt_input = st.number_input(
            "Amount*",
            min_value=0.01,
            value=float(cur_due) if cur_due > 0 else 100.0,
            step=50.0,
            format="%.2f",
        )
        pay_dec = to_decimal(amt_input)
        new_due = max(Decimal("0.00"), round_inr(cur_due - pay_dec))
        new_st = normalize_payment_status(cur_paid + pay_dec, cur_total)
        _, new_tone = payment_color_and_tone(new_st)

        st.markdown(
            f"New balance: **{format_inr(cur_due, 2)} → {format_inr(new_due, 2)}** &nbsp; {badge(new_st, new_tone)}",
            unsafe_allow_html=True,
        )

        b1, b2 = st.columns(2)
        confirm_btn = b1.form_submit_button("Confirm payment", type="primary", use_container_width=True)
        cancel_btn = b2.form_submit_button("Cancel", use_container_width=True)

    if cancel_btn:
        st.rerun()

    if confirm_btn:
        if pay_dec <= Decimal("0.00"):
            st.error("Payment amount must be greater than ₹0.00.")
            return
        if pay_dec > cur_due:
            st.error(f"Amount exceeds balance due ({format_inr(cur_due, 2)}). Overpayment is not allowed.")
            return
        try:
            record_invoice_payment(iid, float(pay_dec))
            st.cache_data.clear()
            st.toast("Payment recorded")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not record payment: {exc}")


# --- Invoice Detail View ---

def _render_invoice_detail(invoice_id: int, role: str, technician_id: int | None, customer_id: int | None) -> None:
    with st.spinner("Loading invoice details..."):
        try:
            bundle = _get_invoice_detail_bundle(int(invoice_id))
        except Exception as exc:
            st.error(f"Could not load invoice details: {exc}")
            return

    row = bundle.get("row")
    if not row:
        st.session_state.pop("selected_invoice_id", None)
        st.warning("Invoice not found.")
        return

    # Role guard on specific invoice
    if role == ROLE_CUSTOMER and customer_id is not None and int(row.get("CustomerID") or 0) != int(customer_id):
        st.error("You do not have access to this invoice.")
        return
    if role == ROLE_TECHNICIAN and technician_id is not None and int(row.get("TechnicianID") or 0) != int(technician_id):
        st.error("You do not have access to this invoice.")
        return

    inv_num = str(row.get("InvoiceNumber") or "—")
    issued_str = format_date_dd_mmm_yyyy(row.get("IssuedAt"))
    sub_d = to_decimal(row.get("SubtotalINR"))
    gst_d = to_decimal(row.get("GSTAmountINR"))
    tot_d = to_decimal(row.get("TotalAmountINR"))
    paid_d = to_decimal(row.get("PaidAmountINR"))
    due_d = max(Decimal("0.00"), round_inr(tot_d - paid_d))
    st_lbl = normalize_payment_status(paid_d, tot_d, row.get("PaymentStatus"))
    st_hex, st_tone = payment_color_and_tone(st_lbl)

    top_l, top_r = st.columns([3, 1.5], vertical_alignment="center")
    with top_l:
        if st.button("← Back to results", key="inv_det_back"):
            st.session_state.pop("selected_invoice_id", None)
            st.rerun()
        st.caption(f"Invoices / {inv_num}")

    parts_df = bundle.get("parts") if isinstance(bundle.get("parts"), pd.DataFrame) else pd.DataFrame()
    labour_d = to_decimal(row.get("LabourChargeINR"))
    line_rows: list[dict[str, Any]] = [
        {
            "Description": "Labour charges",
            "Qty": "1",
            "Rate": format_inr(labour_d, 2),
            "GST %": "18%",
            "Amount": format_inr(labour_d, 2),
            "RateNum": labour_d,
            "GSTPct": "18%",
            "AmountNum": labour_d,
        }
    ]
    parts_total_d = Decimal("0.00")
    if not parts_df.empty:
        for _, pr in parts_df.iterrows():
            q_val = int(pr.get("QuantityUsed") or 1)
            r_val = to_decimal(pr.get("UnitPriceINR"))
            g_val = to_decimal(pr.get("GSTRatePercent"))
            a_val = round_inr(Decimal(q_val) * r_val)
            parts_total_d = round_inr(parts_total_d + a_val)
            line_rows.append(
                {
                    "Description": str(pr.get("PartName") or "Spare part"),
                    "Qty": str(q_val),
                    "Rate": format_inr(r_val, 2),
                    "GST %": f"{g_val:.0f}%",
                    "Amount": format_inr(a_val, 2),
                    "RateNum": r_val,
                    "GSTPct": f"{g_val:.0f}%",
                    "AmountNum": a_val,
                }
            )

    with top_r:
        act_cols = st.columns(2)
        if role == ROLE_ADMIN and due_d > Decimal("0.00"):
            if act_cols[0].button("Record payment", key=f"det_rec_pay_{invoice_id}", type="primary", use_container_width=True):
                _open_record_payment_dialog(preselected_invoice_id=int(invoice_id))
        pdf_bytes = _build_invoice_pdf_bytes(row, row, row, line_rows, role)
        if pdf_bytes:
            act_cols[1].download_button(
                "Download PDF",
                data=pdf_bytes,
                file_name=f"{inv_num}.pdf",
                mime="application/pdf",
                use_container_width=True,
                key=f"det_pdf_{invoice_id}",
            )
        else:
            act_cols[1].caption("Install fpdf2 for PDF")

    # Header bar
    st.markdown(
        f"""
        <div class="inv-card inv-gap">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
                <div>
                    <span style="font-size:21px;font-weight:700;color:#F8FAFC;">{inv_num}</span>
                    <span style="margin-left:10px;">{badge(st_lbl, st_tone)}</span>
                </div>
                <div style="font-size:13px;color:#94A3B8;">Issued {issued_str}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Payment progress bar
    paid_pct = float((paid_d / tot_d) * Decimal("100")) if tot_d > Decimal("0.00") else 0.0
    paid_pct = max(0.0, min(100.0, paid_pct))
    st.markdown(
        f"""
        <div class="inv-card inv-gap">
            <div style="display:flex;justify-content:space-between;font-size:13px;font-weight:600;color:#E2E8F0;">
                <span>{format_inr(paid_d, 2)} paid of {format_inr(tot_d, 2)}</span>
                <span style="color:{st_hex};">{format_inr(due_d, 2)} due</span>
            </div>
            <div class="inv-bar-track" style="height:10px;margin-top:8px;">
                <div class="inv-bar-fill" style="width:{paid_pct:.1f}%;background:{st_hex};"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Invoice Document Card
    cust_name = str(row.get("CustomerName") or "—")
    cust_city = str(row.get("CustomerCity") or "—")
    cust_state = str(row.get("CustomerState") or "—")
    cust_addr = str(row.get("CustomerAddress") or "—")
    cust_gstin = str(row.get("CustomerGSTIN") or "").strip() or "Individual"
    cust_phone_line = (
        f"<br/>Phone: {format_phone(row.get('CustomerPhone'))}"
        if role in (ROLE_ADMIN, ROLE_CUSTOMER)
        else ""
    )

    dev_name = f"{row.get('BrandName') or ''} {row.get('ModelName') or ''}".strip() or "—"
    serial_no = str(row.get("SerialNumber") or "—")
    job_no = f"#{int(row['JobID'])}" if pd.notna(row.get("JobID")) else "—"
    tech_clean = clean_technician_display_name(row.get("TechnicianName"))

    same_state = cust_state.strip().lower() == BUSINESS["state"].strip().lower()
    half_gst = round_inr(gst_d / Decimal("2"))
    if same_state:
        gst_lines_html = (
            f"<div>CGST: <strong>{format_inr(half_gst, 2)}</strong></div>"
            f"<div>SGST: <strong>{format_inr(round_inr(gst_d - half_gst), 2)}</strong></div>"
        )
    else:
        gst_lines_html = f"<div>IGST: <strong>{format_inr(gst_d, 2)}</strong></div>"

    stamp_txt = "PAID" if due_d <= Decimal("0.00") else "UNPAID"
    stamp_color = "#22C55E" if due_d <= Decimal("0.00") else "#EF4444"

    st.markdown(
        f"""
        <div class="inv-doc-card inv-gap">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:16px;border-bottom:1px solid #353B4E;padding-bottom:16px;margin-bottom:18px;">
                <div>
                    <div style="font-size:18px;font-weight:700;color:#F8FAFC;">🛠️ RepairDesk · {BUSINESS['name']}</div>
                    <div style="font-size:12.5px;color:#CBD5E1;margin-top:4px;">{BUSINESS['address']}</div>
                    <div style="font-size:12px;color:#94A3B8;margin-top:2px;">GSTIN: {BUSINESS['gstin']}</div>
                </div>
                <div style="text-align:right;">
                    <div style="font-size:15px;font-weight:700;color:#F8FAFC;">{inv_num}</div>
                    <div style="font-size:12.5px;color:#94A3B8;">Date: {issued_str}</div>
                </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;margin-bottom:18px;">
                <div>
                    <div style="font-size:12px;font-weight:700;text-transform:uppercase;color:#94A3B8;margin-bottom:4px;">Bill to</div>
                    <div style="font-size:13.5px;color:#F8FAFC;font-weight:600;">{cust_name}</div>
                    <div style="font-size:12.5px;color:#CBD5E1;line-height:1.55;">
                        {cust_city}, {cust_state}<br/>
                        {cust_addr}<br/>
                        Type / GSTIN: {cust_gstin}
                        {cust_phone_line}
                    </div>
                </div>
                <div>
                    <div style="font-size:12px;font-weight:700;text-transform:uppercase;color:#94A3B8;margin-bottom:4px;">Service</div>
                    <div style="font-size:13.5px;color:#F8FAFC;font-weight:600;">{dev_name}</div>
                    <div style="font-size:12.5px;color:#CBD5E1;line-height:1.55;">
                        Serial Number: {serial_no}<br/>
                        Job Number: {job_no}<br/>
                        Technician: {tech_clean}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Description": x["Description"],
                    "Qty": x["Qty"],
                    "Rate (₹)": x["Rate"],
                    "GST %": x["GST %"],
                    "Amount (₹)": x["Amount"],
                }
                for x in line_rows
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

    st.markdown(
        f"""
        <div class="inv-doc-card inv-gap" style="margin-top:12px;">
            <div style="text-align:right;font-size:13.5px;color:#E2E8F0;line-height:1.8;">
                <div>Subtotal: <strong>{format_inr(sub_d, 2)}</strong></div>
                {gst_lines_html}
                <div style="font-size:16px;color:#F8FAFC;margin-top:4px;">Grand total: <strong>{format_inr(tot_d, 2)}</strong></div>
                <div>Paid: <strong>{format_inr(paid_d, 2)}</strong></div>
                <div>Balance due: <strong>{format_inr(due_d, 2)}</strong></div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid #353B4E;padding-top:14px;margin-top:16px;">
                <span style="font-size:13px;color:#CBD5E1;">Thank you for choosing RepairDesk</span>
                <span style="font-size:12px;font-weight:700;padding:3px 10px;border-radius:6px;border:1px solid {stamp_color};color:{stamp_color};">{stamp_txt}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 3 mini visuals under the document
    v1, v2, v3 = st.columns(3, gap="medium")

    with v1:
        with st.container(border=True):
            st.markdown("**Labour vs Parts**")
            l_share = float((labour_d / max(labour_d + parts_total_d, Decimal("1"))) * Decimal("100"))
            p_share = max(0.0, 100.0 - l_share)
            st.markdown(
                f'<div class="inv-bar-track" style="height:12px;display:flex;">'
                f'<div style="width:{l_share:.1f}%;background:#4F8CFF;"></div>'
                f'<div style="width:{p_share:.1f}%;background:#14B8A6;"></div>'
                f"</div>"
                f'<div style="font-size:12.5px;color:#CBD5E1;margin-top:6px;">'
                f"Labour: <strong>{format_inr(labour_d, 2)}</strong> · Parts: <strong>{format_inr(parts_total_d, 2)}</strong></div>",
                unsafe_allow_html=True,
            )

    with v2:
        with st.container(border=True):
            st.markdown("**Payment timeline**")
            st.markdown(
                f'<div style="font-size:12.5px;color:#CBD5E1;line-height:1.7;">'
                f"• Invoice issued: <strong>{issued_str}</strong><br/>"
                f"• Last payment status: <strong>{st_lbl}</strong> ({format_inr(paid_d, 2)} paid)</div>",
                unsafe_allow_html=True,
            )

    with v3:
        with st.container(border=True):
            st.markdown("**Linked records**")
            c_phone_txt = f"<br/>Phone: {format_phone(row.get('CustomerPhone'))}" if role == ROLE_ADMIN else ""
            st.markdown(
                f'<div style="font-size:12.5px;color:#CBD5E1;line-height:1.6;">'
                f"<strong>Customer:</strong> {cust_name}{c_phone_txt}<br/>"
                f"<strong>Job:</strong> {job_no} ({row.get('JobStatus') or '—'})<br/>"
                f"<strong>Product:</strong> {dev_name}</div>",
                unsafe_allow_html=True,
            )
            if st.button("View", key=f"det_view_linked_{invoice_id}", use_container_width=True):
                try:
                    st.switch_page("repairs")
                except Exception:
                    st.rerun()


# --- Main Invoices Page ---

def render() -> None:
    inject_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Invoices", db_connected=db_ok, checkpoint="S34_Invoice_Management.png")

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please verify your SQL Server connection.")
        return

    user = get_current_user() or {}
    role = str(user.get("role", ROLE_ADMIN))
    tech_id = int(user["technician_id"]) if user.get("technician_id") is not None else None
    cust_id = int(user["customer_id"]) if user.get("customer_id") is not None else None

    st.session_state.setdefault("invoice_search_active", False)
    st.session_state.setdefault("inv_filter_q", "")
    st.session_state.setdefault("inv_filter_status", "All")
    st.session_state.setdefault("inv_filter_cat", "All")
    st.session_state.setdefault("inv_sort_by", "Newest first")
    st.session_state.setdefault("inv_page", 1)
    st.session_state.setdefault("inv_view_mode", "Cards")

    selected_inv_id = st.session_state.get("selected_invoice_id")
    if selected_inv_id is not None:
        _render_invoice_detail(int(selected_inv_id), role=role, technician_id=tech_id, customer_id=cust_id)
        return

    with st.spinner("Loading billing metrics..."):
        try:
            summary = _get_billing_summary_and_tiles(role, tech_id, cust_id)
            charts_data = _get_billing_charts_data(role, tech_id, cust_id)
            cat_options = ["All"] + _get_device_categories_list()
        except Exception as exc:
            st.error(f"Could not load billing metrics: {exc}")
            return

    min_amt_bound = float(summary.get("MinAmountINR") or 0.0)
    max_amt_bound = float(summary.get("MaxAmountINR") or 10000.0)
    if max_amt_bound <= min_amt_bound:
        max_amt_bound = min_amt_bound + 1000.0

    st.session_state.setdefault("inv_amt_range", (min_amt_bound, max_amt_bound))
    r_min, r_max = st.session_state["inv_amt_range"]
    r_min = max(min_amt_bound, min(float(r_min), max_amt_bound))
    r_max = max(r_min, min(float(r_max), max_amt_bound))

    default_d_from = date(date.today().year, 1, 1)
    default_d_to = date.today()
    st.session_state.setdefault("inv_date_range", (default_d_from, default_d_to))
    dr_val = st.session_state["inv_date_range"]
    d_from = dr_val[0] if isinstance(dr_val, (tuple, list)) and len(dr_val) >= 1 else default_d_from
    d_to = dr_val[1] if isinstance(dr_val, (tuple, list)) and len(dr_val) >= 2 else d_from

    search_active = bool(st.session_state.get("invoice_search_active", False))
    page_df = pd.DataFrame()
    total_matching = 0
    all_filtered_df = pd.DataFrame()

    if search_active:
        v_mode = str(st.session_state.get("inv_view_mode", "Cards"))
        p_size = int(st.session_state.get("inv_page_size", 12 if v_mode == "Cards" else 15))
        c_page = int(st.session_state.get("inv_page", 1))
        with st.spinner("Searching invoices..."):
            try:
                page_df, total_matching, all_filtered_df = _search_invoices_paginated(
                    role=role,
                    technician_id=tech_id,
                    customer_id=cust_id,
                    search_q=str(st.session_state.get("inv_filter_q", "")),
                    status_filter=str(st.session_state.get("inv_filter_status", "All")),
                    category_filter=str(st.session_state.get("inv_filter_cat", "All")),
                    date_from=d_from,
                    date_to=d_to,
                    min_amt=r_min,
                    max_amt=r_max,
                    sort_by=str(st.session_state.get("inv_sort_by", "Newest first")),
                    page=c_page,
                    page_size=p_size,
                )
            except Exception as exc:
                st.error(f"Could not search invoices: {exc}")
                return

        typed_inv_no = str(st.session_state.get("inv_filter_q", "")).strip().upper()
        if total_matching == 1 and not all_filtered_df.empty:
            only_inv = all_filtered_df.iloc[0]
            if typed_inv_no and str(only_inv.get("InvoiceNumber") or "").strip().upper() == typed_inv_no:
                st.session_state["selected_invoice_id"] = int(only_inv["InvoiceID"])
                st.rerun()

    # 1. Page Header
    h_left, h_right = st.columns([2.2, 1.3], vertical_alignment="center")
    with h_left:
        st.markdown(
            '<h1 class="inv-title">Invoices</h1>'
            '<p class="inv-subtitle">Billing, GST and payments for every repair</p>',
            unsafe_allow_html=True,
        )
    with h_right:
        if role == ROLE_ADMIN:
            b1, b2 = st.columns(2)
            if b1.button("+ Generate Invoice", type="primary", use_container_width=True, key="inv_hdr_gen"):
                _open_generate_invoice_dialog()
            csv_bytes = all_filtered_df.to_csv(index=False).encode("utf-8") if search_active else b""
            b2.download_button(
                "Export CSV",
                data=csv_bytes,
                file_name="invoices_filtered.csv",
                mime="text/csv",
                disabled=not search_active,
                use_container_width=True,
                key="inv_hdr_export_admin",
            )
        elif role in (ROLE_CUSTOMER, ROLE_TECHNICIAN):
            csv_bytes = all_filtered_df.to_csv(index=False).encode("utf-8") if search_active else b""
            st.download_button(
                "Export CSV",
                data=csv_bytes,
                file_name="invoices_filtered.csv",
                mime="text/csv",
                disabled=not search_active,
                use_container_width=True,
                key="inv_hdr_export_role",
            )

    st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

    # 2. Summary Cards (4 equal cards, one row)
    inv_cnt = int(summary.get("InvoiceCount") or 0)
    tot_billed_f = float(summary.get("TotalBilledINR") or 0.0)
    collected_f = float(summary.get("TotalCollectedINR") or 0.0)
    out_f = float(summary.get("TotalOutstandingINR") or 0.0)
    gst_f = float(summary.get("TotalGSTINR") or 0.0)
    coll_rate = (collected_f / tot_billed_f * 100.0) if tot_billed_f > 0 else 0.0

    s1, s2, s3, s4 = st.columns(4)
    s1.markdown(
        f'<div class="inv-card"><div style="display:flex;align-items:center;gap:12px;"><div class="inv-icon-circle">🧾</div>'
        f'<div><div class="inv-kpi-label">Total Billed</div><div class="inv-kpi-value">{format_inr(tot_billed_f, 2)}</div>'
        f'<div class="inv-kpi-caption">{inv_cnt:,} invoices</div></div></div></div>',
        unsafe_allow_html=True,
    )
    s2.markdown(
        f'<div class="inv-card"><div style="display:flex;align-items:center;gap:12px;"><div class="inv-icon-circle">✅</div>'
        f'<div><div class="inv-kpi-label">Collected</div><div class="inv-kpi-value" style="color:#22C55E;">{format_inr(collected_f, 2)}</div>'
        f'<div class="inv-kpi-caption">{coll_rate:.1f}% collection rate</div></div></div></div>',
        unsafe_allow_html=True,
    )
    s3.markdown(
        f'<div class="inv-card"><div style="display:flex;align-items:center;gap:12px;"><div class="inv-icon-circle">⏳</div>'
        f'<div><div class="inv-kpi-label">Outstanding</div><div class="inv-kpi-value" style="color:#EF4444;">{format_inr(out_f, 2)}</div>'
        f'<div class="inv-kpi-caption">Balance pending</div></div></div></div>',
        unsafe_allow_html=True,
    )
    s4.markdown(
        f'<div class="inv-card"><div style="display:flex;align-items:center;gap:12px;"><div class="inv-icon-circle">🏛️</div>'
        f'<div><div class="inv-kpi-label">GST Collected</div><div class="inv-kpi-value">{format_inr(gst_f, 2)}</div>'
        f'<div class="inv-kpi-caption">Tax component</div></div></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

    # 3. Payment Strip (35% Donut + 65% Three Clickable Tiles)
    paid_c = int(summary.get("PaidCount") or 0)
    part_c = int(summary.get("PartialCount") or 0)
    unp_c = int(summary.get("UnpaidCount") or 0)

    p_left, p_right = st.columns([0.35, 0.65], gap="medium")
    with p_left:
        with st.container(border=True):
            st.markdown('<div style="font-size:15px;font-weight:600;color:#F8FAFC;">Payment Status</div>', unsafe_allow_html=True)
            if inv_cnt > 0:
                donut_df = pd.DataFrame(
                    [
                        {"Status": "Paid", "Count": paid_c, "Color": "#22C55E"},
                        {"Status": "Partial", "Count": part_c, "Color": "#F59E0B"},
                        {"Status": "Unpaid", "Count": unp_c, "Color": "#EF4444"},
                    ]
                )
                fig_d = px.pie(
                    donut_df,
                    names="Status",
                    values="Count",
                    hole=0.66,
                    color="Status",
                    color_discrete_map={"Paid": "#22C55E", "Partial": "#F59E0B", "Unpaid": "#EF4444"},
                )
                fig_d.update_traces(textinfo="none", marker=dict(line=dict(color="#1A1D27", width=2)))
                fig_d.update_layout(
                    height=180,
                    margin=dict(t=8, b=8, l=8, r=8),
                    showlegend=False,
                    paper_bgcolor="rgba(0,0,0,0)",
                    annotations=[
                        dict(
                            text=f"<b>{inv_cnt:,}</b><br><span style='font-size:11px;color:#94A3B8;'>Total</span>",
                            x=0.5,
                            y=0.5,
                            font=dict(size=18, color="#F8FAFC"),
                            showarrow=False,
                        )
                    ],
                )
                st.plotly_chart(fig_d, use_container_width=True, config=PLOTLY_CONFIG)
                leg_items = []
                for _, dr in donut_df.iterrows():
                    pct_s = (int(dr["Count"]) / inv_cnt * 100.0) if inv_cnt > 0 else 0.0
                    leg_items.append(f"<span style='color:{dr['Color']};font-weight:600;'>{dr['Status']}</span>: {int(dr['Count']):,} ({pct_s:.0f}%)")
                st.markdown(
                    f"<div style='font-size:11.5px;color:#CBD5E1;text-align:center;'>{' · '.join(leg_items)}</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.info("No invoices available.")

    with p_right:
        t1, t2, t3 = st.columns(3, gap="medium")
        tile_specs = [
            (t1, "Paid", paid_c, format_inr(summary.get("PaidTotalINR") or 0, 2), "#22C55E", "tile_pay_paid"),
            (t2, "Partial", part_c, f"{format_inr(summary.get('PartialDueINR') or 0, 2)} due", "#F59E0B", "tile_pay_partial"),
            (t3, "Unpaid", unp_c, f"{format_inr(summary.get('UnpaidDueINR') or 0, 2)} due", "#EF4444", "tile_pay_unpaid"),
        ]
        for col, t_name, t_cnt, t_amt, t_col, t_key in tile_specs:
            with col:
                st.markdown(
                    f'<div class="inv-tile" style="border-top:3px solid {t_col};margin-bottom:8px;">'
                    f'<div style="font-size:13px;font-weight:600;color:#CBD5E1;">{t_name}</div>'
                    f'<div style="font-size:22px;font-weight:700;color:#F8FAFC;margin-top:4px;">{t_cnt:,}</div>'
                    f'<div style="font-size:12px;color:#94A3B8;margin-top:2px;">{t_amt}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
                if st.button(f"Filter {t_name}", key=t_key, use_container_width=True):
                    st.session_state["inv_filter_status"] = t_name
                    st.session_state["invoice_search_active"] = True
                    st.session_state["inv_page"] = 1
                    st.rerun()

    st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

    # 4. Search Panel (st.form)
    with st.container(border=True):
        with st.form("inv_search_form", clear_on_submit=False):
            q_val = st.text_input(
                "Search invoices",
                value=str(st.session_state.get("inv_filter_q", "")),
                placeholder="🔍 Search by invoice number, customer, serial number or job ID",
                help="Search across invoice number, customer name, product serial number, or job ID.",
            )
            st.caption("Tip: type an invoice number like INV-2026-0150 to open it directly.")

            f1, f2, f3, f4 = st.columns([1.0, 1.1, 1.3, 1.5])
            st_opts = ["All", "Paid", "Partial", "Unpaid"]
            cur_st_f = str(st.session_state.get("inv_filter_status", "All"))
            f_status = f1.selectbox("Payment status", options=st_opts, index=st_opts.index(cur_st_f) if cur_st_f in st_opts else 0, help="Filter by payment status.")

            cur_cat_f = str(st.session_state.get("inv_filter_cat", "All"))
            f_cat = f2.selectbox("Device category", options=cat_options, index=cat_options.index(cur_cat_f) if cur_cat_f in cat_options else 0, help="Filter by device category.")

            f_dates = f3.date_input("Date range", value=(d_from, d_to), help="Filter by invoice issue date range.")
            f_amt = f4.slider(
                "Amount range (₹)",
                min_value=float(min_amt_bound),
                max_value=float(max_amt_bound),
                value=(r_min, r_max),
                step=100.0,
                help="Filter invoices by total amount in INR.",
            )

            a1, a2, a3, a4 = st.columns([1.2, 1.4, 1.3, 1.0])
            do_search = a1.form_submit_button("Search", type="primary", use_container_width=True)
            do_show_all = a2.form_submit_button("Show all invoices", use_container_width=True)
            do_unpaid_only = a3.form_submit_button("Unpaid only", use_container_width=True)
            do_clear = a4.form_submit_button("Clear", use_container_width=True)

        if do_search:
            has_any = bool(
                q_val.strip()
                or f_status != "All"
                or f_cat != "All"
                or float(f_amt[0]) > float(min_amt_bound)
                or float(f_amt[1]) < float(max_amt_bound)
            )
            st.session_state["inv_filter_q"] = q_val.strip()
            st.session_state["inv_filter_status"] = f_status
            st.session_state["inv_filter_cat"] = f_cat
            if isinstance(f_dates, (tuple, list)) and len(f_dates) >= 2:
                st.session_state["inv_date_range"] = (f_dates[0], f_dates[1])
            st.session_state["inv_amt_range"] = (float(f_amt[0]), float(f_amt[1]))
            st.session_state["inv_page"] = 1
            st.session_state["invoice_search_active"] = has_any
            st.rerun()

        if do_show_all:
            st.session_state["inv_filter_q"] = q_val.strip()
            st.session_state["inv_filter_status"] = "All"
            st.session_state["inv_filter_cat"] = "All"
            st.session_state["inv_amt_range"] = (float(min_amt_bound), float(max_amt_bound))
            st.session_state["inv_page"] = 1
            st.session_state["invoice_search_active"] = True
            st.rerun()

        if do_unpaid_only:
            st.session_state["inv_filter_status"] = "Unpaid"
            st.session_state["inv_page"] = 1
            st.session_state["invoice_search_active"] = True
            st.rerun()

        if do_clear:
            st.session_state["inv_filter_q"] = ""
            st.session_state["inv_filter_status"] = "All"
            st.session_state["inv_filter_cat"] = "All"
            st.session_state["inv_amt_range"] = (float(min_amt_bound), float(max_amt_bound))
            st.session_state["inv_page"] = 1
            st.session_state["invoice_search_active"] = False
            st.rerun()

    st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

    # 5. Overview (shown ONLY while no search is active) OR Results (shown ONLY after a search)
    if not search_active:
        # Needs follow-up (top 5 balance due)
        st.subheader("Needs follow-up")
        try:
            fu_df = _get_needs_followup_invoices(role, tech_id, cust_id, limit=5)
            if fu_df.empty:
                st.success("All invoices are settled")
            elif role != ROLE_ADMIN:
                st.info(f"{len(fu_df)} invoice(s) have an outstanding balance pending settlement.")
            else:
                for _, fr in fu_df.iterrows():
                    f_id = int(fr["InvoiceID"])
                    f_num = str(fr.get("InvoiceNumber") or "—")
                    f_cust = clean_technician_display_name(fr.get("CustomerName"))
                    f_due = to_decimal(fr.get("DueINR"))
                    f_paid = to_decimal(fr.get("PaidAmountINR"))
                    f_tot = to_decimal(fr.get("TotalAmountINR"))
                    _, f_age_txt = invoice_age(fr.get("IssuedAt"), is_settled=False)
                    with st.container(border=True):
                        fc1, fc2 = st.columns([3.8, 1.1], vertical_alignment="center")
                        with fc1:
                            st.markdown(
                                f"**{f_num}** · {f_cust}<br/>"
                                f"<span style='font-size:12.5px;color:#F87171;font-weight:600;'>{format_inr(f_due, 2)} due</span>"
                                f"<span style='font-size:12px;color:#94A3B8;'> · {f_age_txt}</span>",
                                unsafe_allow_html=True,
                            )
                            st.markdown(payment_bar(f_paid, f_tot), unsafe_allow_html=True)
                        with fc2:
                            if st.button("Record payment", key=f"fu_pay_{f_id}", use_container_width=True):
                                _open_record_payment_dialog(preselected_invoice_id=f_id)
        except Exception as exc:
            st.error(f"Could not load follow-up invoices: {exc}")

        st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

        # Chart Row 1: Billed vs Collected (60%) + Outstanding by Age (40%)
        ch1_l, ch1_r = st.columns([0.60, 0.40], gap="medium")
        with ch1_l:
            with st.container(border=True):
                st.markdown("**Billed vs Collected**")
                st.caption("Monthly billed total vs collected payments")
                m_df = charts_data.get("monthly", pd.DataFrame())
                if not m_df.empty:
                    m_df = m_df.copy()
                    m_df["MonthDt"] = pd.to_datetime(m_df["BillingMonth"])
                    m_df = m_df.sort_values("MonthDt")
                    m_df["MonthLabel"] = m_df["MonthDt"].dt.strftime("%b %Y")
                    m_df["BilledINR"] = pd.to_numeric(m_df["BilledINR"], errors="coerce").fillna(0.0)
                    m_df["CollectedINR"] = pd.to_numeric(m_df["CollectedINR"], errors="coerce").fillna(0.0)

                    fig_bc = go.Figure()
                    fig_bc.add_trace(
                        go.Bar(
                            x=m_df["MonthLabel"],
                            y=m_df["BilledINR"],
                            name="Billed",
                            marker_color="#4F8CFF",
                            customdata=[format_inr(v, 2) for v in m_df["BilledINR"]],
                            hovertemplate="<b>%{x}</b><br>Billed: %{customdata}<extra></extra>",
                        )
                    )
                    fig_bc.add_trace(
                        go.Bar(
                            x=m_df["MonthLabel"],
                            y=m_df["CollectedINR"],
                            name="Collected",
                            marker_color="#22C55E",
                            customdata=[format_inr(v, 2) for v in m_df["CollectedINR"]],
                            hovertemplate="<b>%{x}</b><br>Collected: %{customdata}<extra></extra>",
                        )
                    )
                    max_m = max(m_df["BilledINR"].max(), m_df["CollectedINR"].max(), 100000.0)
                    step_m = max(100000, int(round((max_m / 4) / 100000) * 100000))
                    t_vals = list(range(0, int(max_m + step_m), step_m))
                    t_lbls = ["0" if v == 0 else f"{v // 100000}L" for v in t_vals]
                    fig_bc.update_layout(
                        barmode="group",
                        height=270,
                        margin=dict(t=10, b=25, l=10, r=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        yaxis=dict(tickvals=t_vals, ticktext=t_lbls, gridcolor="rgba(42,46,59,0.5)"),
                        xaxis=dict(title=None),
                    )
                    st.plotly_chart(fig_bc, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No monthly billing records yet.")

        with ch1_r:
            with st.container(border=True):
                st.markdown("**Outstanding by Age**")
                st.caption("Unsettled balances grouped by invoice age")
                age_map: dict[str, Decimal] = summary.get("AgeBuckets") or {}
                age_df = pd.DataFrame(
                    [
                        {
                            "Bucket": b_lbl,
                            "DueFloat": float(age_map.get(b_lbl, Decimal("0.00"))),
                            "DueFmt": format_inr(age_map.get(b_lbl, Decimal("0.00")), 2),
                            "Color": b_col,
                        }
                        for b_lbl, b_col in [("0–30 days", "#22C55E"), ("31–60 days", "#F59E0B"), ("60+ days", "#EF4444")]
                    ]
                )
                fig_age = go.Figure(
                    go.Bar(
                        x=age_df["Bucket"],
                        y=age_df["DueFloat"],
                        marker_color=age_df["Color"],
                        text=age_df["DueFmt"],
                        textposition="outside",
                        customdata=age_df["DueFmt"],
                        hovertemplate="<b>%{x}</b><br>Outstanding: %{customdata}<extra></extra>",
                    )
                )
                fig_age.update_layout(
                    height=270,
                    margin=dict(t=20, b=25, l=10, r=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    yaxis=dict(tickformat=",.0f", gridcolor="rgba(42,46,59,0.5)"),
                    xaxis=dict(title=None),
                )
                st.plotly_chart(fig_age, use_container_width=True, config=PLOTLY_CONFIG)

        st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

        # Chart Row 2: GST Collected by Rate (50%) + Revenue by Device Category (50%)
        ch2_l, ch2_r = st.columns(2, gap="medium")
        with ch2_l:
            with st.container(border=True):
                st.markdown("**GST Collected by Rate**")
                st.caption("Spare-part GST amounts grouped by GST rate slab")
                gst_df = charts_data.get("gst_rate", pd.DataFrame())
                if not gst_df.empty:
                    gst_df = gst_df.copy()
                    gst_df["RateLabel"] = gst_df["GSTRate"].apply(lambda x: f"{int(x)}%")
                    gst_df["GSTAmountINR"] = pd.to_numeric(gst_df["GSTAmountINR"], errors="coerce").fillna(0.0)
                    gst_df["GSTFmt"] = gst_df["GSTAmountINR"].apply(lambda v: format_inr(v, 2))
                    fig_g = px.bar(
                        gst_df,
                        x="RateLabel",
                        y="GSTAmountINR",
                        text="GSTFmt",
                        custom_data=["GSTFmt"],
                    )
                    fig_g.update_traces(
                        marker_color="#4F8CFF",
                        textposition="outside",
                        hovertemplate="<b>GST %{x}</b><br>Amount: %{customdata[0]}<extra></extra>",
                    )
                    fig_g.update_layout(
                        height=260,
                        margin=dict(t=20, b=25, l=10, r=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        yaxis=dict(tickformat=",.0f", gridcolor="rgba(42,46,59,0.5)"),
                        xaxis=dict(title=None),
                    )
                    st.plotly_chart(fig_g, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No GST slab breakdown available.")

        with ch2_r:
            with st.container(border=True):
                st.markdown("**Revenue by Device Category**")
                st.caption("Total billed invoice amount by device category")
                cr_df = charts_data.get("category_revenue", pd.DataFrame())
                if not cr_df.empty:
                    cr_df = cr_df.copy()
                    cr_df["RevenueINR"] = pd.to_numeric(cr_df["RevenueINR"], errors="coerce").fillna(0.0)
                    cr_df["RevFmt"] = cr_df["RevenueINR"].apply(lambda v: format_inr(v, 2))
                    cr_sorted = cr_df.sort_values("RevenueINR", ascending=True)
                    fig_cr = px.bar(
                        cr_sorted,
                        x="RevenueINR",
                        y="DeviceCategory",
                        orientation="h",
                        custom_data=["RevFmt"],
                    )
                    fig_cr.update_traces(
                        marker_color="#14B8A6",
                        hovertemplate="<b>%{y}</b><br>Revenue: %{customdata[0]}<extra></extra>",
                    )
                    fig_cr.update_layout(
                        height=260,
                        margin=dict(t=10, b=25, l=10, r=15),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis=dict(tickformat=",.0f", gridcolor="rgba(42,46,59,0.5)"),
                        yaxis=dict(title=None),
                    )
                    st.plotly_chart(fig_cr, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No category revenue data available.")

        st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)
        st.info("Search above or pick a payment status to see invoices.")
        return

    # 6. Results (shown ONLY after a search)
    cur_q = str(st.session_state.get("inv_filter_q", ""))
    cur_st = str(st.session_state.get("inv_filter_status", "All"))
    cur_cat = str(st.session_state.get("inv_filter_cat", "All"))
    cur_sort = str(st.session_state.get("inv_sort_by", "Newest first"))
    cur_page = int(st.session_state.get("inv_page", 1))
    v_mode = str(st.session_state.get("inv_view_mode", "Cards"))
    p_size = int(st.session_state.get("inv_page_size", 12 if v_mode == "Cards" else 15))

    res_l, res_r = st.columns([3.2, 1.0], vertical_alignment="center")
    with res_l:
        if total_matching > 0 and not page_df.empty:
            s_i = (cur_page - 1) * p_size + 1
            e_i = min(s_i + len(page_df) - 1, total_matching)
            st.markdown(f"**Showing {s_i}–{e_i} of {total_matching:,} invoices**")
        else:
            st.markdown("**0 invoices matching**")

        if cur_q:
            if st.button(f"Search: {cur_q} ✕", key="ichip_q"):
                st.session_state["inv_filter_q"] = ""
                st.session_state["inv_page"] = 1
                st.rerun()
        if cur_st != "All":
            if st.button(f"Status: {cur_st} ✕", key="ichip_st"):
                st.session_state["inv_filter_status"] = "All"
                st.session_state["inv_page"] = 1
                st.rerun()
        if cur_cat != "All":
            if st.button(f"Category: {cur_cat} ✕", key="ichip_cat"):
                st.session_state["inv_filter_cat"] = "All"
                st.session_state["inv_page"] = 1
                st.rerun()

    with res_r:
        if st.button("← Back to overview", key="inv_back_overview", use_container_width=True):
            st.session_state["invoice_search_active"] = False
            st.session_state["inv_page"] = 1
            st.rerun()

    if total_matching == 0 or page_df.empty:
        st.info("No invoices match your search")
        if st.button("Clear filters", key="inv_empty_clear"):
            st.session_state["inv_filter_q"] = ""
            st.session_state["inv_filter_status"] = "All"
            st.session_state["inv_filter_cat"] = "All"
            st.session_state["inv_amt_range"] = (float(min_amt_bound), float(max_amt_bound))
            st.session_state["inv_page"] = 1
            st.session_state["invoice_search_active"] = False
            st.rerun()
        return

    ctl_l, ctl_r = st.columns([1.4, 1.4], vertical_alignment="center")
    with ctl_l:
        picked_mode = st.segmented_control(
            "View",
            options=["Cards", "Table"],
            default=v_mode if v_mode in ("Cards", "Table") else "Cards",
            label_visibility="collapsed",
        )
        if picked_mode and picked_mode != v_mode:
            st.session_state["inv_view_mode"] = picked_mode
            st.session_state["inv_page_size"] = 12 if picked_mode == "Cards" else 15
            st.session_state["inv_page"] = 1
            st.rerun()

    with ctl_r:
        sort_choices = ["Newest first", "Oldest first", "Highest amount", "Highest balance due", "Oldest unpaid"]
        new_sort = st.selectbox(
            "Sort by",
            options=sort_choices,
            index=sort_choices.index(cur_sort) if cur_sort in sort_choices else 0,
            key="inv_sort_select",
            help="Sort matching invoices.",
        )
        if new_sort != cur_sort:
            st.session_state["inv_sort_by"] = new_sort
            st.session_state["inv_page"] = 1
            st.rerun()

    st.markdown('<div class="inv-gap"></div>', unsafe_allow_html=True)

    active_mode = st.session_state.get("inv_view_mode", "Cards")
    if active_mode == "Cards":
        i_rows = page_df.to_dict("records")
        for r_start in range(0, len(i_rows), 3):
            g_cols = st.columns(3, gap="medium")
            for idx, g_col in enumerate(g_cols):
                if r_start + idx >= len(i_rows):
                    continue
                ir = i_rows[r_start + idx]
                iid = int(ir["InvoiceID"])
                i_num = str(ir.get("InvoiceNumber") or "—")
                i_cust = clean_technician_display_name(ir.get("CustomerName"))
                i_dt = format_date_dd_mmm_yyyy(ir.get("IssuedAt"))
                i_dev = f"{ir.get('BrandName') or ''} {ir.get('ModelName') or ''}".strip() or "—"
                i_paid = to_decimal(ir.get("PaidAmountINR"))
                i_tot = to_decimal(ir.get("TotalAmountINR"))
                i_due = max(Decimal("0.00"), round_inr(i_tot - i_paid))
                i_st = normalize_payment_status(i_paid, i_tot, ir.get("PaymentStatus"))
                i_col_hex, i_tone = payment_color_and_tone(i_st)
                _, i_age_txt = invoice_age(ir.get("IssuedAt"), is_settled=(i_due <= Decimal("0.00")))
                age_html = (
                    f'<div style="font-size:12px;color:{i_col_hex};font-weight:600;margin-top:4px;">{i_age_txt}</div>'
                    if i_age_txt
                    else ""
                )

                with g_col:
                    with st.container(border=True):
                        st.markdown(
                            f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                            f'<span style="font-size:15px;font-weight:700;color:#F8FAFC;">{i_num}</span>'
                            f"{badge(i_st, i_tone)}</div>"
                            f'<div style="font-size:12.5px;color:#CBD5E1;margin-top:6px;">{i_cust} · Issued {i_dt}</div>'
                            f'<div style="font-size:12.5px;color:#94A3B8;margin-top:2px;">{i_dev}</div>'
                            f'<div style="font-size:20px;font-weight:700;color:#F8FAFC;margin-top:10px;">{format_inr(i_tot, 2)}</div>'
                            f'<div style="margin-top:6px;">{payment_bar(i_paid, i_tot, i_st)}</div>'
                            f"{age_html}",
                            unsafe_allow_html=True,
                        )
                        if st.button("View", key=f"inv_card_view_{iid}", use_container_width=True):
                            st.session_state["selected_invoice_id"] = iid
                            st.rerun()
    else:
        tbl_rows = []
        for _, ir in page_df.iterrows():
            i_paid = to_decimal(ir.get("PaidAmountINR"))
            i_tot = to_decimal(ir.get("TotalAmountINR"))
            i_due = max(Decimal("0.00"), round_inr(i_tot - i_paid))
            i_st = normalize_payment_status(i_paid, i_tot, ir.get("PaymentStatus"))
            st_dot = "🟢" if i_st == "Paid" else ("🟠" if i_st == "Partial" else "🔴")
            tbl_rows.append(
                {
                    "Invoice": str(ir.get("InvoiceNumber") or "—"),
                    "Date": format_date_dd_mmm_yyyy(ir.get("IssuedAt")),
                    "Customer": clean_technician_display_name(ir.get("CustomerName")),
                    "Device": f"{ir.get('BrandName') or ''} {ir.get('ModelName') or ''}".strip() or "—",
                    "Subtotal": format_inr(ir.get("SubtotalINR"), 2),
                    "GST": format_inr(ir.get("GSTAmountINR"), 2),
                    "Total": format_inr(i_tot, 2),
                    "Paid": format_inr(i_paid, 2),
                    "Balance": format_inr(i_due, 2),
                    "Status": f"{st_dot} {i_st}",
                }
            )
        t_df = pd.DataFrame(tbl_rows)
        ev = st.dataframe(
            t_df,
            use_container_width=True,
            hide_index=True,
            height=len(t_df) * 38 + 42,
            on_select="rerun",
            selection_mode="single-row",
            key=f"inv_table_grid_p{cur_page}",
        )
        sel_r = ev.selection.rows if ev and ev.selection else []
        if sel_r:
            st.session_state["selected_invoice_id"] = int(page_df.iloc[sel_r[0]]["InvoiceID"])
            st.rerun()

    # Pagination controls
    total_pages = max(1, math.ceil(total_matching / p_size))
    pg1, pg2, pg3, pg4 = st.columns([1, 2, 1, 1.3], vertical_alignment="center")
    if pg1.button("Previous", disabled=(cur_page <= 1), key="inv_prev_btn", use_container_width=True):
        st.session_state["inv_page"] = cur_page - 1
        st.rerun()
    pg2.markdown(
        f"<div style='text-align:center;font-size:13px;color:#CBD5E1;'>Page <strong>{cur_page}</strong> of <strong>{total_pages}</strong></div>",
        unsafe_allow_html=True,
    )
    if pg3.button("Next", disabled=(cur_page >= total_pages), key="inv_next_btn", use_container_width=True):
        st.session_state["inv_page"] = cur_page + 1
        st.rerun()

    sz_opts = [12, 24, 48] if active_mode == "Cards" else [10, 15, 25]
    cur_sz_idx = sz_opts.index(p_size) if p_size in sz_opts else 0
    picked_sz = pg4.selectbox(
        "Rows per page",
        options=sz_opts,
        index=cur_sz_idx,
        label_visibility="collapsed",
        key="inv_page_size_sel",
    )
    if int(picked_sz) != p_size:
        st.session_state["inv_page_size"] = int(picked_sz)
        st.session_state["inv_page"] = 1
        st.rerun()


if __name__ == "__main__":
    render()