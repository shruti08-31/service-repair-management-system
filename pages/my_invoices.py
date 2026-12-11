from __future__ import annotations

from decimal import Decimal
from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import fetch_df
from data.queries import get_customer_invoices_and_parts
from utils.helpers import round_inr, to_decimal
from utils.role_access import ROLE_CUSTOMER, get_current_user
from utils.shared_ui import (
    badge,
    format_date_dd_mmm_yyyy,
    format_inr,
    inject_css,
    render_sidebar,
)


def _clean_val(val: Any) -> str:
    if val is None:
        return "—"
    s = str(val).strip()
    return "—" if not s or s.lower() in ("none", "nan", "nat") else s


def _payment_badge(paid: Any, total: Any, stored_status: Any = None) -> str:
    p_dec = to_decimal(paid)
    t_dec = to_decimal(total)
    if p_dec >= t_dec and t_dec > Decimal("0.00"):
        return badge("Paid", "success")
    if Decimal("0.00") < p_dec < t_dec:
        return badge("Partial", "warning")
    if stored_status and "paid" in str(stored_status).lower() and "un" not in str(stored_status).lower() and "partial" not in str(stored_status).lower():
        return badge("Paid", "success")
    return badge("Unpaid", "danger")


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_my_invoice_kpis(customer_id: int) -> dict[str, Any]:
    df = fetch_df(
        """
        SELECT
            COUNT(*) AS InvoiceCount,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS TotalBilledINR,
            ISNULL(SUM(inv.[PaidAmountINR]), 0) AS TotalCollectedINR,
            ISNULL(SUM(inv.[TotalAmountINR] - inv.[PaidAmountINR]), 0) AS TotalOutstandingINR,
            ISNULL(SUM(inv.[GSTAmountINR]), 0) AS TotalGSTINR
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        WHERE p.[CustomerID] = ?;
        """,
        (int(customer_id),),
    )
    if df.empty:
        return {
            "InvoiceCount": 0,
            "TotalBilledINR": 0.0,
            "TotalCollectedINR": 0.0,
            "TotalOutstandingINR": 0.0,
            "TotalGSTINR": 0.0,
        }
    return df.iloc[0].to_dict()


def render() -> None:
    st.set_page_config(
        page_title="RepairDesk | My Invoices",
        page_icon="🛠️",
        layout="wide",
    )
    inject_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Invoices", db_connected=db_ok, checkpoint="S34_Invoice_Management.png")

    user = get_current_user() or {}
    role = str(user.get("role", ""))
    cust_id = user.get("customer_id")

    if role != ROLE_CUSTOMER or cust_id is None:
        st.warning("This view is only available for signed-in Customer accounts.")
        return

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please verify your SQL Server connection.")
        return

    cid = int(cust_id)

    st.markdown(
        '<h1 class="rd-page-title">My Invoices</h1>'
        '<p class="rd-page-subtitle">Read-only summary of your repair invoices, GST and spare parts</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    with st.spinner("Loading your invoices..."):
        try:
            kpis = _get_my_invoice_kpis(cid)
            inv_df = get_customer_invoices_and_parts(cid)
        except Exception as exc:
            st.error(f"Could not load your invoices: {exc}")
            return

    inv_cnt = int(kpis.get("InvoiceCount") or 0)
    billed_f = float(kpis.get("TotalBilledINR") or 0.0)
    collected_f = float(kpis.get("TotalCollectedINR") or 0.0)
    due_f = float(kpis.get("TotalOutstandingINR") or 0.0)
    gst_f = float(kpis.get("TotalGSTINR") or 0.0)
    rate_pct = (collected_f / billed_f * 100.0) if billed_f > 0 else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🧾</div><div><div class="rd-stat-label">Total Billed</div><div class="rd-stat-value">{format_inr(billed_f, 2)}</div><div style="font-size:11.5px;color:#94A3B8;">{inv_cnt:,} invoices</div></div></div>',
        unsafe_allow_html=True,
    )
    c2.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">✅</div><div><div class="rd-stat-label">Paid</div><div class="rd-stat-value" style="color:#22C55E;">{format_inr(collected_f, 2)}</div><div style="font-size:11.5px;color:#94A3B8;">{rate_pct:.1f}% settled</div></div></div>',
        unsafe_allow_html=True,
    )
    c3.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">⏳</div><div><div class="rd-stat-label">Balance Due</div><div class="rd-stat-value" style="color:#EF4444;">{format_inr(due_f, 2)}</div><div style="font-size:11.5px;color:#94A3B8;">Pending amount</div></div></div>',
        unsafe_allow_html=True,
    )
    c4.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🏛️</div><div><div class="rd-stat-label">GST</div><div class="rd-stat-value">{format_inr(gst_f, 2)}</div><div style="font-size:11.5px;color:#94A3B8;">Included tax</div></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    if inv_df.empty:
        st.info("No invoices have been issued for your account yet.")
        return

    f1, f2 = st.columns([1.2, 2.0])
    status_sel = f1.selectbox("Payment status", ["All", "Paid", "Partial", "Unpaid"], key="my_inv_status_sel")
    q_str = f2.text_input(
        "Search my invoices",
        placeholder="🔍 Search by invoice number, product or part",
        key="my_inv_search_q",
    ).strip().lower()

    rows_list: list[dict[str, Any]] = []
    for _, r in inv_df.iterrows():
        p_dec = to_decimal(r.get("PaidAmountINR"))
        t_dec = to_decimal(r.get("TotalAmountINR"))
        rem_dec = max(Decimal("0.00"), round_inr(t_dec - p_dec))
        if p_dec >= t_dec and t_dec > Decimal("0.00"):
            norm_st = "Paid"
        elif Decimal("0.00") < p_dec < t_dec:
            norm_st = "Partial"
        else:
            norm_st = "Unpaid"

        if status_sel != "All" and norm_st != status_sel:
            continue

        inv_no = _clean_val(r.get("InvoiceNumber"))
        prod_nm = _clean_val(r.get("ProductName"))
        parts_txt = _clean_val(r.get("PartsUsed")).replace(" x", " × ")
        if q_str and (
            q_str not in inv_no.lower()
            and q_str not in prod_nm.lower()
            and q_str not in parts_txt.lower()
        ):
            continue

        rows_list.append(
            {
                "inv_no": inv_no,
                "issued": format_date_dd_mmm_yyyy(r.get("IssuedAt")),
                "product": prod_nm,
                "parts": parts_txt,
                "subtotal": format_inr(r.get("SubtotalINR"), 2),
                "gst": format_inr(r.get("GSTAmountINR"), 2),
                "total": format_inr(t_dec, 2),
                "paid": format_inr(p_dec, 2),
                "due": format_inr(rem_dec, 2),
                "badge_html": _payment_badge(p_dec, t_dec, r.get("PaymentStatus")),
            }
        )

    if not rows_list:
        st.info("No invoices match your current filter.")
        return

    for item in rows_list:
        with st.container(border=True):
            st.markdown(
                f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                f"<strong style='font-size:15px;color:#F8FAFC;'>{item['inv_no']} · {item['product']}</strong>"
                f"{item['badge_html']}</div>"
                f"<div style='font-size:12.5px;color:#94A3B8;margin-top:6px;'>"
                f"Issued: <strong style='color:#CBD5E1;'>{item['issued']}</strong> · "
                f"Subtotal: <strong style='color:#CBD5E1;'>{item['subtotal']}</strong> · "
                f"GST: <strong style='color:#CBD5E1;'>{item['gst']}</strong> · "
                f"Total: <strong style='color:#F8FAFC;'>{item['total']}</strong> · "
                f"Paid: <strong style='color:#22C55E;'>{item['paid']}</strong> · "
                f"Due: <strong style='color:#EF4444;'>{item['due']}</strong>"
                f"</div>"
                f"<div style='font-size:12px;color:#94A3B8;margin-top:4px;'>"
                f"Parts: <span style='color:#CBD5E1;'>{item['parts']}</span></div>",
                unsafe_allow_html=True,
            )


if __name__ == "__main__":
    render()