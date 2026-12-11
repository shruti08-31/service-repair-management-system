from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import fetch_df
from utils.role_access import ROLE_TECHNICIAN, get_current_user
from utils.shared_ui import badge, format_date_dd_mmm_yyyy, inject_css, render_sidebar

TECH_SPARE_PARTS_CSS = """
<style>
:root {
    --tsp-bg: #0E1117;
    --tsp-surface: #161B22;
    --tsp-elevated: #1C2128;
    --tsp-border: rgba(255, 255, 255, 0.08);
    --tsp-border-hover: rgba(59, 130, 246, 0.45);
    --tsp-accent: #3B82F6;
    --tsp-accent-soft: rgba(59, 130, 246, 0.14);
    --tsp-green: #10B981;
    --tsp-text: #F8FAFC;
    --tsp-muted: #94A3B8;
}

.tsp-kpi-card {
    background: var(--tsp-surface);
    border: 1px solid var(--tsp-border);
    border-top-width: 3px;
    border-top-style: solid;
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    display: flex;
    align-items: center;
    gap: 14px;
}

.tsp-kpi-icon {
    width: 42px;
    height: 42px;
    border-radius: 999px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 18px;
    flex-shrink: 0;
}

.tsp-kpi-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--tsp-muted);
}

.tsp-kpi-value {
    font-size: 26px;
    font-weight: 700;
    color: var(--tsp-text);
    line-height: 1.15;
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
}

.tsp-kpi-sub {
    font-size: 11.5px;
    color: var(--tsp-muted);
    margin-top: 3px;
}

.tsp-code-pill {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 11.5px;
    font-weight: 600;
    color: #93C5FD;
    background: var(--tsp-accent-soft);
    border: 1px solid rgba(59, 130, 246, 0.35);
    padding: 2px 8px;
    border-radius: 6px;
}

.tsp-hist-card {
    background: var(--tsp-surface);
    border: 1px solid var(--tsp-border);
    border-left: 3px solid #3B82F6;
    border-radius: 12px;
    padding: 15px 18px;
    margin-bottom: 10px;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22);
    transition: border-color 0.16s ease, background-color 0.16s ease;
}

.tsp-hist-card:hover {
    background: var(--tsp-elevated);
    border-color: var(--tsp-border-hover);
}
</style>
"""


def _inject_tsp_css() -> None:
    """Injects shared RepairDesk styling plus technician used-parts cards and KPIs."""
    inject_css()
    st.markdown(TECH_SPARE_PARTS_CSS, unsafe_allow_html=True)


def _clean_text(val: Any) -> str:
    """Returns '—' for null/blank/sentinel strings and trimmed text otherwise."""
    if val is None:
        return "—"
    s = str(val).strip()
    return "—" if not s or s.lower() in ("none", "nan", "nat") else s


def _clean_part_name(val: Any) -> str:
    """Removes trailing ' - Model 25' suffix for display."""
    cleaned = _clean_text(val)
    if cleaned == "—":
        return cleaned
    return re.sub(r"\s*-\s*Model\s*25\s*$", "", cleaned, flags=re.IGNORECASE).strip() or cleaned


def _format_inr_whole(amount: Any) -> str:
    """Formats rupee amounts in Indian grouping with zero decimals (e.g., ₹3,500)."""
    if amount is None or amount == "":
        return "—"
    if isinstance(amount, float) and (math.isnan(amount) or math.isinf(amount)):
        return "—"
    try:
        val = Decimal(str(amount)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return "—"

    sign = "-" if val < 0 else ""
    whole = f"{abs(val):.0f}"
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
    return f"{sign}₹{grouped}"


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    """Checks connectivity to ServiceRepairDB."""
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_my_used_parts_history(technician_id: int) -> pd.DataFrame:
    """Fetches only spare parts actually used on jobs assigned to technician_id."""
    return fetch_df(
        """
        SELECT
            rp.[RepairPartID],
            rp.[JobID],
            rp.[PartID],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            CAST(rp.[QuantityUsed] AS DECIMAL(18,2)) * CAST(rp.[UnitPriceINR] AS DECIMAL(18,2)) AS LineCostINR,
            rj.[AssignedAt],
            rj.[CompletedAt],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            c.[City] AS CustomerCity,
            sp.[PartCode],
            sp.[PartName]
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE rj.[TechnicianID] = ?
        ORDER BY COALESCE(rj.[CompletedAt], rj.[AssignedAt]) DESC, rp.[RepairPartID] DESC;
        """,
        (int(technician_id),),
    )


def render() -> None:
    """Renders only the spare parts used by the logged-in technician."""
    st.set_page_config(
        page_title="RepairDesk | Spare Parts & Usage",
        page_icon="🛠️",
        layout="wide",
    )
    _inject_tsp_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Spare Parts", db_connected=db_ok, checkpoint="S33_Spare_Parts.png")

    user = get_current_user() or {}
    role = str(user.get("role", ""))
    tech_id = user.get("technician_id")

    if role != ROLE_TECHNICIAN or tech_id is None:
        st.warning("This page is only available for signed-in Technician accounts.")
        return

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please check your SQL Server connection.")
        return

    tid = int(tech_id)

    with st.spinner("Loading spare parts used by you..."):
        try:
            used_df = _get_my_used_parts_history(tid)
        except Exception as exc:
            st.error(f"Could not load spare parts used on your jobs: {exc}")
            return

    h_left, h_right = st.columns([2.6, 1.1], vertical_alignment="center")
    with h_left:
        st.markdown(
            '<h1 class="rd-page-title">Spare Parts &amp; Usage</h1>'
            '<p class="rd-page-subtitle">Only spare parts you have used on your assigned repair jobs</p>',
            unsafe_allow_html=True,
        )
    with h_right:
        csv_payload = used_df.to_csv(index=False).encode("utf-8") if not used_df.empty else b""
        st.download_button(
            "Export My Usage CSV",
            data=csv_payload,
            file_name=f"my_used_spare_parts_tech_{tid}.csv",
            mime="text/csv",
            disabled=used_df.empty,
            type="primary",
            use_container_width=True,
            key="tsp_export_used_only_btn",
        )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    distinct_parts = int(used_df["PartID"].nunique()) if not used_df.empty and "PartID" in used_df.columns else 0
    total_units_used = (
        int(pd.to_numeric(used_df["QuantityUsed"], errors="coerce").fillna(0).sum())
        if not used_df.empty and "QuantityUsed" in used_df.columns
        else 0
    )
    jobs_with_parts = int(used_df["JobID"].nunique()) if not used_df.empty and "JobID" in used_df.columns else 0
    total_value_used = (
        float(pd.to_numeric(used_df["LineCostINR"], errors="coerce").fillna(0.0).sum())
        if not used_df.empty and "LineCostINR" in used_df.columns
        else 0.0
    )

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    c1.markdown(
        f"""
        <div class="tsp-kpi-card" style="border-top-color:#3B82F6;">
            <div class="tsp-kpi-icon" style="background:rgba(59,130,246,0.14);border:1px solid rgba(59,130,246,0.35);color:#60A5FA;">⚙️</div>
            <div>
                <div class="tsp-kpi-label">Distinct Parts Used</div>
                <div class="tsp-kpi-value">{distinct_parts:,}</div>
                <div class="tsp-kpi-sub">Used by you</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c2.markdown(
        f"""
        <div class="tsp-kpi-card" style="border-top-color:#8B5CF6;">
            <div class="tsp-kpi-icon" style="background:rgba(139,92,246,0.15);border:1px solid rgba(139,92,246,0.35);color:#C4B5FD;">✔️</div>
            <div>
                <div class="tsp-kpi-label">Total Units Used</div>
                <div class="tsp-kpi-value">{total_units_used:,}</div>
                <div class="tsp-kpi-sub">Logged on your jobs</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c3.markdown(
        f"""
        <div class="tsp-kpi-card" style="border-top-color:#F59E0B;">
            <div class="tsp-kpi-icon" style="background:rgba(245,158,11,0.15);border:1px solid rgba(245,158,11,0.35);color:#FBBF24;">🔧</div>
            <div>
                <div class="tsp-kpi-label">Jobs With Parts</div>
                <div class="tsp-kpi-value">{jobs_with_parts:,}</div>
                <div class="tsp-kpi-sub">Your repair jobs</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c4.markdown(
        f"""
        <div class="tsp-kpi-card" style="border-top-color:#10B981;">
            <div class="tsp-kpi-icon" style="background:rgba(16,185,129,0.15);border:1px solid rgba(16,185,129,0.35);color:#34D399;">₹</div>
            <div>
                <div class="tsp-kpi-label">Total Parts Value Used</div>
                <div class="tsp-kpi-value" style="color:#34D399;">{_format_inr_whole(total_value_used)}</div>
                <div class="tsp-kpi-sub">Your consumed parts value</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    if used_df.empty:
        st.info("You have not used any spare parts on your assigned repair jobs yet.")
        return

    q_filter = st.text_input(
        "Search spare parts used by me",
        placeholder="🔍 Search by part code, part name, Job #, device or city",
        key="tsp_used_only_search_q",
    ).strip().lower()

    filtered = used_df.copy()
    if q_filter:
        mask = (
            filtered["PartCode"].astype(str).str.lower().str.contains(q_filter, na=False)
            | filtered["PartName"].astype(str).str.lower().str.contains(q_filter, na=False)
            | filtered["JobID"].astype(str).str.lower().str.contains(q_filter, na=False)
            | filtered["BrandName"].astype(str).str.lower().str.contains(q_filter, na=False)
            | filtered["ModelName"].astype(str).str.lower().str.contains(q_filter, na=False)
            | filtered["CustomerCity"].astype(str).str.lower().str.contains(q_filter, na=False)
        )
        filtered = filtered[mask]

    st.subheader("Spare Parts Used by Me")
    if filtered.empty:
        st.info("No spare parts used by you match your search.")
        return

    for _, ur in filtered.iterrows():
        u_code = _clean_text(ur.get("PartCode"))
        u_name = _clean_part_name(ur.get("PartName"))
        u_qty = int(ur.get("QuantityUsed") or 0)
        u_job = int(ur.get("JobID") or 0)
        u_dev = f"{_clean_text(ur.get('BrandName'))} {_clean_text(ur.get('ModelName'))}".strip()
        u_city = _clean_text(ur.get("CustomerCity"))
        u_dt = format_date_dd_mmm_yyyy(ur.get("CompletedAt") or ur.get("AssignedAt"))
        u_cost = _format_inr_whole(ur.get("LineCostINR"))

        st.markdown(
            f"""
            <div class="tsp-hist-card">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
                    <div style="display:flex;align-items:center;gap:10px;">
                        <span class="tsp-code-pill">{u_code}</span>
                        <strong style="font-size:15px;color:#F8FAFC;">{u_name}</strong>
                        {badge(f"Used: {u_qty}", "info")}
                    </div>
                    <div style="font-size:15.5px;font-weight:700;color:#34D399;">{u_cost}</div>
                </div>
                <div style="font-size:12.5px;color:#94A3B8;margin-top:8px;">
                    🔧 <strong style="color:#CBD5E1;">Job #{u_job} • {u_dev}</strong>
                    &nbsp;•&nbsp; 📍 {u_city}
                    &nbsp;•&nbsp; 📅 {u_dt}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


if __name__ == "__main__":
    render()