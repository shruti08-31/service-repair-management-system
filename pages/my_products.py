from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import fetch_df
from data.queries import get_customer_products_detail, get_customer_repair_history
from utils.role_access import ROLE_CUSTOMER, get_current_user
from utils.shared_ui import (
    badge,
    format_date_dd_mmm_yyyy,
    inject_css,
    render_sidebar,
)


def _clean_val(val: Any) -> str:
    if val is None:
        return "—"
    s = str(val).strip()
    return "—" if not s or s.lower() in ("none", "nan", "nat") else s


def _warranty_label_and_tone(expiry_raw: Any, today_dt: date) -> tuple[str, str]:
    if expiry_raw is None or expiry_raw == "" or pd.isna(expiry_raw):
        return "—", "neutral"
    exp_date = pd.to_datetime(expiry_raw).date()
    days_left = (exp_date - today_dt).days
    if days_left < 0:
        return "Expired", "danger"
    if days_left <= 30:
        return f"Expiring in {days_left} days", "warning"
    return f"Active · {days_left} days left", "success"


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_my_product_kpis(customer_id: int) -> dict[str, int]:
    df = fetch_df(
        """
        SELECT
            COUNT(*) AS TotalMine,
            SUM(CASE WHEN [WarrantyExpiryDate] >= CAST(GETDATE() AS DATE) THEN 1 ELSE 0 END) AS UnderWarranty,
            SUM(CASE
                WHEN [WarrantyExpiryDate] >= CAST(GETDATE() AS DATE)
                 AND [WarrantyExpiryDate] <= DATEADD(day, 30, CAST(GETDATE() AS DATE))
                THEN 1 ELSE 0
            END) AS Expiring30,
            SUM(CASE
                WHEN [WarrantyExpiryDate] IS NOT NULL
                 AND [WarrantyExpiryDate] < CAST(GETDATE() AS DATE)
                THEN 1 ELSE 0
            END) AS ExpiredCount
        FROM [dbo].[Products]
        WHERE [CustomerID] = ?;
        """,
        (int(customer_id),),
    )
    if df.empty:
        return {"TotalMine": 0, "UnderWarranty": 0, "Expiring30": 0, "ExpiredCount": 0}
    r = df.iloc[0]
    return {
        "TotalMine": int(r.get("TotalMine") or 0),
        "UnderWarranty": int(r.get("UnderWarranty") or 0),
        "Expiring30": int(r.get("Expiring30") or 0),
        "ExpiredCount": int(r.get("ExpiredCount") or 0),
    }


def render() -> None:
    st.set_page_config(
        page_title="RepairDesk | My Products",
        page_icon="🛠️",
        layout="wide",
    )
    inject_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Products", db_connected=db_ok, checkpoint="S29_Product_Management.png")

    user = get_current_user() or {}
    role = str(user.get("role", ""))
    cust_id = user.get("customer_id")

    if role != ROLE_CUSTOMER or cust_id is None:
        st.warning("This view is only available for signed-in Customer accounts.")
        return

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please check your SQL Server connection.")
        return

    cid = int(cust_id)

    st.markdown(
        '<h1 class="rd-page-title">My Products</h1>'
        '<p class="rd-page-subtitle">Your registered devices, warranty status and service history</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    with st.spinner("Loading your registered products..."):
        try:
            kpis = _get_my_product_kpis(cid)
            prod_df = get_customer_products_detail(cid)
            hist_df = get_customer_repair_history(cid)
        except Exception as exc:
            st.error(f"Could not load your products: {exc}")
            return

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">📦</div><div><div class="rd-stat-label">My Products</div><div class="rd-stat-value">{kpis["TotalMine"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    c2.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🛡️</div><div><div class="rd-stat-label">Under Warranty</div><div class="rd-stat-value">{kpis["UnderWarranty"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    c3.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">⏳</div><div><div class="rd-stat-label">Expiring in 30 Days</div><div class="rd-stat-value">{kpis["Expiring30"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    c4.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">⚠️</div><div><div class="rd-stat-label">Warranty Expired</div><div class="rd-stat-value">{kpis["ExpiredCount"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    search_q = st.text_input(
        "Filter my products",
        placeholder="🔍 Filter your products by brand, model or serial number",
        key="my_prod_filter_q",
    ).strip().lower()

    cats = ["All categories"] + sorted(
        prod_df["DeviceCategory"].dropna().astype(str).str.strip().unique().tolist()
    ) if not prod_df.empty else ["All categories"]
    chosen_cat = st.selectbox("Category", options=cats, key="my_prod_cat_sel")

    filtered = prod_df.copy() if not prod_df.empty else pd.DataFrame()
    if not filtered.empty:
        if chosen_cat != "All categories":
            filtered = filtered[filtered["DeviceCategory"].astype(str).str.strip() == chosen_cat]
        if search_q:
            mask = (
                filtered["BrandName"].astype(str).str.lower().str.contains(search_q, na=False)
                | filtered["ModelName"].astype(str).str.lower().str.contains(search_q, na=False)
                | filtered["SerialNumber"].astype(str).str.lower().str.contains(search_q, na=False)
            )
            filtered = filtered[mask]

    if filtered.empty:
        st.info("No registered products match your filter.")
        return

    today_dt = date.today()
    for _, pr in filtered.iterrows():
        pid = int(pr["ProductID"])
        device_title = f"{_clean_val(pr.get('BrandName'))} {_clean_val(pr.get('ModelName'))}".strip()
        w_text, w_tone = _warranty_label_and_tone(pr.get("WarrantyExpiryDate"), today_dt)
        with st.container(border=True):
            st.markdown(
                f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                f"<strong style='font-size:15px;color:#F8FAFC;'>{device_title}</strong>"
                f"{badge(w_text, w_tone)}</div>"
                f"<div style='font-size:12.5px;color:#94A3B8;margin-top:6px;'>"
                f"Category: <strong style='color:#CBD5E1;'>{_clean_val(pr.get('DeviceCategory'))}</strong> · "
                f"Serial: <strong style='color:#CBD5E1;'>{_clean_val(pr.get('SerialNumber'))}</strong> · "
                f"Purchased: <strong style='color:#CBD5E1;'>{format_date_dd_mmm_yyyy(pr.get('PurchaseDate'))}</strong> · "
                f"Warranty Expiry: <strong style='color:#CBD5E1;'>{format_date_dd_mmm_yyyy(pr.get('WarrantyExpiryDate'))}</strong>"
                f"</div>",
                unsafe_allow_html=True,
            )

    if not hist_df.empty:
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader("Service History on My Products")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Request": f"#{int(hr['RequestID'])}" if pd.notna(hr.get("RequestID")) else "—",
                        "Device": f"{_clean_val(hr.get('BrandName'))} {_clean_val(hr.get('ModelName'))}".strip(),
                        "Issue": _clean_val(hr.get("ComplaintDescription")),
                        "Raised On": format_date_dd_mmm_yyyy(hr.get("RequestedAt")),
                        "Status": _clean_val(hr.get("JobStatus") or hr.get("RequestStatus")),
                    }
                    for _, hr in hist_df.iterrows()
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )


if __name__ == "__main__":
    render()