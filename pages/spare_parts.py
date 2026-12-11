from __future__ import annotations

import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config.db_connection import execute_in_transaction, fetch_df
from logic.services import add_spare_part, record_repair_part_usage, restock_spare_part
from utils.role_access import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_TECHNICIAN, get_current_user

try:
    from utils.shared_ui import render_sidebar as _shared_render_sidebar
except Exception:
    _shared_render_sidebar = None

st.set_page_config(
    page_title="RepairDesk | Spare Parts",
    page_icon="🛠️",
    layout="wide",
)

PLOTLY_CONFIG = {"displayModeBar": False}

SPARE_PARTS_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg-canvas: #0F1117;
    --bg-surface: #1A1D27;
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

.sp-gap {
    margin-bottom: 24px;
}

.sp-title {
    font-size: 28px;
    font-weight: 600;
    color: var(--text-primary);
    margin: 0;
    letter-spacing: -0.02em;
    line-height: 1.2;
}

.sp-subtitle {
    font-size: 13.5px;
    color: var(--text-muted);
    margin: 4px 0 0 0;
}

.sp-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
}

.sp-icon-circle {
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

.sp-icon-lg {
    width: 56px;
    height: 56px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.42);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 24px;
    flex-shrink: 0;
}

.sp-kpi-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--text-muted);
}

.sp-kpi-value {
    font-size: 22px;
    font-weight: 700;
    color: var(--text-primary);
    line-height: 1.25;
}

.sp-kpi-caption {
    font-size: 11.5px;
    color: var(--text-muted);
    margin-top: 2px;
}

.sp-health-tile {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
}

.sp-cat-tile {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 14px;
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.22);
    min-height: 118px;
}

.sp-part-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 15px 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.26);
    margin-bottom: 10px;
}

.sp-chip {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 500;
    background: var(--bg-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    margin-right: 6px;
}

.sp-bar-track {
    position: relative;
    width: 100%;
    height: 8px;
    border-radius: 999px;
    background: #262B3A;
    overflow: visible;
    margin: 6px 0;
}

.sp-bar-fill {
    height: 100%;
    border-radius: 999px;
    transition: width 0.2s ease;
}

.sp-bar-marker {
    position: absolute;
    top: -3px;
    width: 2px;
    height: 14px;
    background: #F8FAFC;
    opacity: 0.85;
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
    """Injects the dark SaaS stylesheet for the Spare Parts module."""
    st.markdown(SPARE_PARTS_CSS, unsafe_allow_html=True)


def format_inr(amount: Any, decimals: int = 0) -> str:
    """Formats numbers in Indian grouping style (e.g., ₹3,800 or ₹13,29,185)."""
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


def badge(text: str, tone: str = "neutral") -> str:
    """Renders an accessible pill badge with semantic colors."""
    colors = {
        "success": ("rgba(34, 197, 94, 0.16)", "#86EFAC", "rgba(34, 197, 94, 0.4)"),
        "warning": ("rgba(245, 158, 11, 0.16)", "#FCD34D", "rgba(245, 158, 11, 0.4)"),
        "danger": ("rgba(239, 68, 68, 0.16)", "#FCA5A5", "rgba(239, 68, 68, 0.4)"),
        "info": ("rgba(79, 140, 255, 0.16)", "#93C5FD", "rgba(79, 140, 255, 0.4)"),
        "neutral": ("#222634", "#CBD5E1", "#2A2E3B"),
    }
    bg, fg, border = colors.get(tone, colors["neutral"])
    return (
        f'<span style="display:inline-block;padding:2px 9px;border-radius:999px;'
        f'font-size:11.5px;font-weight:600;background:{bg};color:{fg};border:1px solid {border};">'
        f"{text}</span>"
    )


def compute_stock_status(stock: int, reorder_level: int, stored_status: Any = None) -> str:
    """Determines stock status: Out of stock (0), Low stock (<= reorder_level), or In stock."""
    if stored_status is not None and str(stored_status).strip() not in ("", "None", "nan"):
        raw = str(stored_status).strip().lower()
        if "out" in raw:
            return "Out of stock"
        if "low" in raw:
            return "Low stock"
        if "in" in raw or raw == "ok":
            return "In stock"
    if int(stock) <= 0:
        return "Out of stock"
    if int(stock) <= int(reorder_level):
        return "Low stock"
    return "In stock"


def status_color_and_tone(status_label: str) -> tuple[str, str]:
    """Returns semantic hex color (#22C55E / #F59E0B / #EF4444) and badge tone."""
    if status_label == "Out of stock":
        return "#EF4444", "danger"
    if status_label == "Low stock":
        return "#F59E0B", "warning"
    return "#22C55E", "success"


def part_icon(category: Any) -> str:
    """Returns a category icon for a spare part or device category."""
    cat = (str(category or "")).strip().lower()
    mapping = {
        "air conditioner": "❄️",
        "refrigerator": "🧊",
        "washing machine": "🫧",
        "television": "📺",
        "tv": "📺",
        "laptop": "💻",
        "mobile phone": "📱",
        "microwave": "📡",
        "water purifier": "💧",
    }
    for key, ico in mapping.items():
        if key in cat:
            return ico
    return "⚙️"


def stock_bar(stock: int, reorder_level: int, status_label: str | None = None) -> str:
    """Renders a stock bar filled to stock/(reorder_level*3) capped at 100%, with reorder marker."""
    qty = max(0, int(stock))
    r_lvl = max(1, int(reorder_level))
    st_lbl = status_label or compute_stock_status(qty, r_lvl)
    bar_hex, _ = status_color_and_tone(st_lbl)

    cap_denom = max(r_lvl * 3, 1)
    fill_pct = min(100.0, max(0.0, (qty / cap_denom) * 100.0))
    marker_pct = min(98.0, max(2.0, (r_lvl / cap_denom) * 100.0))

    return (
        f'<div class="sp-bar-track" title="Reorder threshold: {r_lvl}">'
        f'<div class="sp-bar-fill" style="width:{fill_pct:.1f}%;background:{bar_hex};"></div>'
        f'<div class="sp-bar-marker" style="left:{marker_pct:.1f}%;"></div>'
        f"</div>"
        f'<div style="font-size:12px;color:#94A3B8;">'
        f'<strong style="color:#F8FAFC;">{qty:,}</strong> in stock · reorder at {r_lvl:,} ({st_lbl})'
        f"</div>"
    )


def clean_part_display_name(name: Any) -> str:
    """Cleans display name by stripping trailing ' - Model 25' suffix for display only."""
    if name is None:
        return "—"
    s = str(name).strip()
    if not s or s.lower() in ("none", "nan"):
        return "—"
    return re.sub(r"\s*-\s*Model\s*25\s*$", "", s, flags=re.IGNORECASE).strip() or s


def format_date_dd_mmm_yyyy(val: Any) -> str:
    """Formats dates/timestamps as 'DD MMM YYYY', or '—' when empty."""
    if val is None or val == "" or (isinstance(val, float) and math.isnan(val)):
        return "—"
    if isinstance(val, datetime):
        return val.strftime("%d %b %Y")
    parsed = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            parsed = datetime.strptime(str(val)[:19], fmt)
            break
        except ValueError:
            continue
    return parsed.strftime("%d %b %Y") if parsed else str(val)


def render_sidebar(active_page: str = "Spare Parts", db_connected: bool = True, checkpoint: str = "S33_Spare_Parts.png") -> None:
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
            if st.button(f"{ico}  {lbl}", key=f"sp_nav_{route}", type="primary" if is_act else "secondary", use_container_width=True):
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
            f'<div class="sp-icon-circle" style="font-size:12px;font-weight:700;color:#F8FAFC;">{initials}</div>'
            f'<div><div style="font-size:13px;font-weight:600;color:#F8FAFC;">{name}</div>'
            f'<div style="margin-top:3px;">{badge(role, "info")}</div></div></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("🚪 Sign out", key="sp_signout_btn", use_container_width=True):
            st.session_state["auth_user"] = None
            st.rerun()


# --- Cached Queries (Parameterized SQL, Role-Scoped) ---

@st.cache_data(ttl=60, show_spinner=False)
def _check_db_connected() -> bool:
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_inventory_summary_kpis(role: str, technician_id: int | None) -> dict[str, Any]:
    if role == ROLE_TECHNICIAN and technician_id is not None:
        df = fetch_df(
            """
            SELECT
                (SELECT COUNT(*) FROM [dbo].[SpareParts]) AS TotalParts,
                (SELECT COALESCE(
                    NULLIF(SUM(CASE
                        WHEN YEAR(rj.[AssignedAt]) = YEAR(GETDATE())
                         AND MONTH(rj.[AssignedAt]) = MONTH(GETDATE())
                        THEN rp.[QuantityUsed] ELSE 0
                    END), 0),
                    SUM(rp.[QuantityUsed]),
                    0
                 )
                 FROM [dbo].[RepairParts] rp
                 INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
                 WHERE rj.[TechnicianID] = ?) AS PartsUsedThisMonth,
                (SELECT COUNT(*) FROM [dbo].[SpareParts]
                 WHERE [StockQuantity] > 0 AND [StockQuantity] <= [ReorderLevel]) AS LowStockCount,
                (SELECT COUNT(*) FROM [dbo].[SpareParts]
                 WHERE [StockQuantity] <= 0) AS OutOfStockCount,
                (SELECT COUNT(*) FROM [dbo].[SpareParts]
                 WHERE [StockQuantity] > [ReorderLevel]) AS InStockCount,
                ISNULL((SELECT MIN([UnitPriceINR]) FROM [dbo].[SpareParts]), 0) AS MinPriceINR,
                ISNULL((SELECT MAX([UnitPriceINR]) FROM [dbo].[SpareParts]), 0) AS MaxPriceINR
            """,
            (int(technician_id),),
        )
    else:
        df = fetch_df(
            """
            SELECT
                (SELECT COUNT(*) FROM [dbo].[SpareParts]) AS TotalParts,
                (SELECT ISNULL(SUM(CAST([StockQuantity] AS DECIMAL(18,2)) * CAST([UnitPriceINR] AS DECIMAL(18,2))), 0)
                 FROM [dbo].[SpareParts]) AS InventoryValueINR,
                (SELECT COUNT(*) FROM [dbo].[SpareParts]
                 WHERE [StockQuantity] > 0 AND [StockQuantity] <= [ReorderLevel]) AS LowStockCount,
                (SELECT COUNT(*) FROM [dbo].[SpareParts]
                 WHERE [StockQuantity] <= 0) AS OutOfStockCount,
                (SELECT COUNT(*) FROM [dbo].[SpareParts]
                 WHERE [StockQuantity] > [ReorderLevel]) AS InStockCount,
                ISNULL((SELECT MIN([UnitPriceINR]) FROM [dbo].[SpareParts]), 0) AS MinPriceINR,
                ISNULL((SELECT MAX([UnitPriceINR]) FROM [dbo].[SpareParts]), 0) AS MaxPriceINR
            """
        )
    return df.iloc[0].to_dict() if not df.empty else {}


@st.cache_data(ttl=60, show_spinner=False)
def _get_category_breakdown() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            ISNULL(NULLIF(LTRIM(RTRIM([CompatibleCategory])), N''), N'Other') AS CategoryName,
            COUNT(*) AS PartCount,
            SUM(CASE WHEN [StockQuantity] > 0 AND [StockQuantity] <= [ReorderLevel] THEN 1 ELSE 0 END) AS LowCount,
            SUM(CASE WHEN [StockQuantity] <= 0 THEN 1 ELSE 0 END) AS OutCount,
            ISNULL(SUM(CAST([StockQuantity] AS DECIMAL(18,2)) * CAST([UnitPriceINR] AS DECIMAL(18,2))), 0) AS CategoryValueINR
        FROM [dbo].[SpareParts]
        GROUP BY ISNULL(NULLIF(LTRIM(RTRIM([CompatibleCategory])), N''), N'Other')
        ORDER BY PartCount DESC, CategoryName ASC
        """
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_urgent_restock_parts(limit: int = 5) -> pd.DataFrame:
    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            [PartID],
            [PartCode],
            [PartName],
            [CompatibleCategory],
            [StockQuantity],
            [ReorderLevel]
        FROM [dbo].[SpareParts]
        WHERE [StockQuantity] <= [ReorderLevel]
        ORDER BY
            CAST([StockQuantity] AS FLOAT) / CASE WHEN [ReorderLevel] <= 0 THEN 1.0 ELSE CAST([ReorderLevel] AS FLOAT) END ASC,
            [StockQuantity] ASC,
            [PartID] ASC
        """
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_most_used_parts(role: str, technician_id: int | None, limit: int = 10) -> pd.DataFrame:
    if role == ROLE_TECHNICIAN and technician_id is not None:
        return fetch_df(
            f"""
            SELECT TOP ({int(limit)})
                sp.[PartID],
                sp.[PartCode],
                sp.[PartName],
                ISNULL(SUM(rp.[QuantityUsed]), 0) AS TotalQtyUsed
            FROM [dbo].[SpareParts] sp
            INNER JOIN [dbo].[RepairParts] rp ON sp.[PartID] = rp.[PartID]
            INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
            WHERE rj.[TechnicianID] = ?
            GROUP BY sp.[PartID], sp.[PartCode], sp.[PartName]
            ORDER BY TotalQtyUsed DESC, sp.[PartName] ASC
            """,
            (int(technician_id),),
        )
    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            sp.[PartID],
            sp.[PartCode],
            sp.[PartName],
            ISNULL(SUM(rp.[QuantityUsed]), 0) AS TotalQtyUsed
        FROM [dbo].[SpareParts] sp
        INNER JOIN [dbo].[RepairParts] rp ON sp.[PartID] = rp.[PartID]
        GROUP BY sp.[PartID], sp.[PartCode], sp.[PartName]
        ORDER BY TotalQtyUsed DESC, sp.[PartName] ASC
        """
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_parts_used_over_time(role: str, technician_id: int | None, part_id: int | None = None) -> pd.DataFrame:
    where_clauses = ["1=1"]
    params: list[Any] = []
    if part_id is not None:
        where_clauses.append("rp.[PartID] = ?")
        params.append(int(part_id))
    if role == ROLE_TECHNICIAN and technician_id is not None:
        where_clauses.append("rj.[TechnicianID] = ?")
        params.append(int(technician_id))

    where_sql = " AND ".join(where_clauses)
    return fetch_df(
        f"""
        SELECT
            DATEFROMPARTS(YEAR(rj.[AssignedAt]), MONTH(rj.[AssignedAt]), 1) AS UsageMonth,
            ISNULL(SUM(rp.[QuantityUsed]), 0) AS QtyUsed
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        WHERE {where_sql}
        GROUP BY DATEFROMPARTS(YEAR(rj.[AssignedAt]), MONTH(rj.[AssignedAt]), 1)
        ORDER BY UsageMonth ASC
        """,
        params,
    )


@st.cache_data(ttl=60, show_spinner=False)
def _search_spare_parts_paginated(
    search_text: str,
    category: str,
    stock_status: str,
    min_price: float,
    max_price: float,
    sort_by: str,
    page: int,
    page_size: int,
) -> tuple[pd.DataFrame, int, pd.DataFrame]:
    where_clauses = ["[UnitPriceINR] BETWEEN ? AND ?"]
    params: list[Any] = [float(min_price), float(max_price)]

    if search_text.strip():
        like_pat = f"%{search_text.strip()}%"
        where_clauses.append("([PartName] LIKE ? OR [PartCode] LIKE ?)")
        params.extend([like_pat, like_pat])

    if category != "All":
        where_clauses.append("[CompatibleCategory] = ?")
        params.append(category)

    if stock_status == "Out of stock":
        where_clauses.append("[StockQuantity] <= 0")
    elif stock_status == "Low stock":
        where_clauses.append("[StockQuantity] > 0 AND [StockQuantity] <= [ReorderLevel]")
    elif stock_status == "In stock":
        where_clauses.append("[StockQuantity] > [ReorderLevel]")

    where_sql = " AND ".join(where_clauses)

    order_map = {
        "Lowest stock first": "[StockQuantity] ASC, [PartID] ASC",
        "Name A–Z": "[PartName] ASC, [PartID] ASC",
        "Price low to high": "[UnitPriceINR] ASC, [PartID] ASC",
        "Price high to low": "[UnitPriceINR] DESC, [PartID] ASC",
        "Most used": """
            (SELECT ISNULL(SUM(rp.[QuantityUsed]), 0)
             FROM [dbo].[RepairParts] rp
             WHERE rp.[PartID] = [dbo].[SpareParts].[PartID]) DESC, [PartID] ASC
        """,
    }
    order_sql = order_map.get(sort_by, "[StockQuantity] ASC, [PartID] ASC")

    count_df = fetch_df(f"SELECT COUNT(*) AS TotalCount FROM [dbo].[SpareParts] WHERE {where_sql};", params)
    total_count = int(count_df.iloc[0]["TotalCount"]) if not count_df.empty else 0

    all_filtered_df = fetch_df(
        f"""
        SELECT
            [PartID], [PartCode], [PartName], [CompatibleCategory],
            [UnitPriceINR], [GSTRatePercent], [StockQuantity], [ReorderLevel],
            CASE
                WHEN [StockQuantity] <= 0 THEN N'Out of stock'
                WHEN [StockQuantity] <= [ReorderLevel] THEN N'Low stock'
                ELSE N'In stock'
            END AS [StockStatus]
        FROM [dbo].[SpareParts]
        WHERE {where_sql}
        ORDER BY {order_sql};
        """,
        params,
    )

    safe_page = max(1, int(page))
    offset_val = (safe_page - 1) * int(page_size)
    page_df = fetch_df(
        f"""
        SELECT
            [PartID], [PartCode], [PartName], [CompatibleCategory],
            [UnitPriceINR], [GSTRatePercent], [StockQuantity], [ReorderLevel],
            CASE
                WHEN [StockQuantity] <= 0 THEN N'Out of stock'
                WHEN [StockQuantity] <= [ReorderLevel] THEN N'Low stock'
                ELSE N'In stock'
            END AS [StockStatus]
        FROM [dbo].[SpareParts]
        WHERE {where_sql}
        ORDER BY {order_sql}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """,
        [*params, offset_val, int(page_size)],
    )
    return page_df, total_count, all_filtered_df


@st.cache_data(ttl=60, show_spinner=False)
def _get_part_detail_and_stats(part_id: int) -> dict[str, Any]:
    part_df = fetch_df(
        """
        SELECT
            [PartID], [PartCode], [PartName], [CompatibleCategory],
            [UnitPriceINR], [GSTRatePercent], [StockQuantity], [ReorderLevel],
            CASE
                WHEN [StockQuantity] <= 0 THEN N'Out of stock'
                WHEN [StockQuantity] <= [ReorderLevel] THEN N'Low stock'
                ELSE N'In stock'
            END AS [StockStatus]
        FROM [dbo].[SpareParts]
        WHERE [PartID] = ?
        """,
        (int(part_id),),
    )
    stats_df = fetch_df(
        """
        SELECT
            ISNULL(SUM(rp.[QuantityUsed]), 0) AS TotalQtyUsed,
            ISNULL(SUM(CAST(rp.[QuantityUsed] AS DECIMAL(18,2)) * CAST(rp.[UnitPriceINR] AS DECIMAL(18,2))), 0) AS RevenueFromPartINR
        FROM [dbo].[RepairParts] rp
        WHERE rp.[PartID] = ?
        """,
        (int(part_id),),
    )
    return {
        "part": part_df.iloc[0].to_dict() if not part_df.empty else None,
        "stats": stats_df.iloc[0].to_dict() if not stats_df.empty else {"TotalQtyUsed": 0, "RevenueFromPartINR": 0.0},
    }


@st.cache_data(ttl=60, show_spinner=False)
def _get_part_usage_timeline(part_id: int, role: str, technician_id: int | None) -> pd.DataFrame:
    if role == ROLE_TECHNICIAN and technician_id is not None:
        return fetch_df(
            """
            SELECT TOP 10
                rj.[AssignedAt],
                rj.[JobID],
                rp.[QuantityUsed],
                t.[FullName] AS TechnicianName
            FROM [dbo].[RepairParts] rp
            INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
            LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
            WHERE rp.[PartID] = ? AND rj.[TechnicianID] = ?
            ORDER BY rj.[AssignedAt] DESC, rp.[RepairPartID] DESC
            """,
            (int(part_id), int(technician_id)),
        )
    return fetch_df(
        """
        SELECT TOP 10
            rj.[AssignedAt],
            rj.[JobID],
            rp.[QuantityUsed],
            t.[FullName] AS TechnicianName
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE rp.[PartID] = ?
        ORDER BY rj.[AssignedAt] DESC, rp.[RepairPartID] DESC
        """,
        (int(part_id),),
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_part_jobs_customers_and_invoices(part_id: int, role: str, technician_id: int | None, customer_id: int | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    where_clauses = ["rp.[PartID] = ?"]
    params: list[Any] = [int(part_id)]

    if role == ROLE_TECHNICIAN and technician_id is not None:
        where_clauses.append("rj.[TechnicianID] = ?")
        params.append(int(technician_id))
    elif role == ROLE_CUSTOMER and customer_id is not None:
        where_clauses.append("c.[CustomerID] = ?")
        params.append(int(customer_id))

    where_sql = " AND ".join(where_clauses)

    jobs_df = fetch_df(
        f"""
        SELECT
            rj.[JobID],
            rj.[JobStatus],
            p.[BrandName] + N' ' + p.[ModelName] AS DeviceName,
            t.[FullName] AS TechnicianName,
            c.[FullName] AS CustomerName,
            rp.[QuantityUsed]
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE {where_sql}
        ORDER BY rj.[JobID] DESC
        """,
        params,
    )

    inv_df = fetch_df(
        f"""
        SELECT DISTINCT
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[IssuedAt],
            inv.[TotalAmountINR],
            inv.[PaymentStatus]
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        INNER JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE {where_sql}
        ORDER BY inv.[IssuedAt] DESC
        """,
        params,
    )
    return jobs_df, inv_df


@st.cache_data(ttl=60, show_spinner=False)
def _get_eligible_repairing_jobs(compatible_category: str, role: str, technician_id: int | None) -> pd.DataFrame:
    where_clauses = ["rj.[JobStatus] = N'Repairing'"]
    params: list[Any] = []

    if compatible_category and compatible_category.strip().lower() != "other":
        where_clauses.append("LOWER(LTRIM(RTRIM(p.[DeviceCategory]))) = LOWER(LTRIM(RTRIM(?)))")
        params.append(compatible_category.strip())

    if role == ROLE_TECHNICIAN and technician_id is not None:
        where_clauses.append("rj.[TechnicianID] = ?")
        params.append(int(technician_id))

    where_sql = " AND ".join(where_clauses)
    return fetch_df(
        f"""
        SELECT
            rj.[JobID],
            p.[BrandName],
            p.[ModelName],
            p.[DeviceCategory],
            t.[FullName] AS TechnicianName
        FROM [dbo].[RepairJobs] rj
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE {where_sql}
        ORDER BY rj.[JobID] DESC
        """,
        params,
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_next_part_code() -> str:
    df = fetch_df("SELECT [PartCode] FROM [dbo].[SpareParts];")
    max_num = 150
    if not df.empty:
        for val in df["PartCode"].dropna().tolist():
            m = re.search(r"(\d+)$", str(val).strip())
            if m:
                max_num = max(max_num, int(m.group(1)))
    return f"PRT-{max_num + 1:04d}"


# --- Dialogs: Add Spare Part, Restock, Use in Repair Job ---

@st.dialog("Add spare part")
def _open_add_part_dialog(categories: list[str]) -> None:
    next_code = _get_next_part_code()
    cat_choices = sorted({c for c in categories if c and c != "All"} | {"Other"})

    with st.form("sp_add_dialog_form", clear_on_submit=False):
        st.markdown("**Identity**")
        i1, i2, i3 = st.columns(3)
        part_code = i1.text_input("Part code*", value=next_code, max_chars=30)
        part_name = i2.text_input("Part name*", placeholder="e.g., Inverter Compressor 1.5T")
        comp_cat = i3.selectbox("Compatible category", options=cat_choices)

        st.markdown("**Pricing**")
        p1, p2 = st.columns(2)
        unit_price = p1.number_input("Unit price ₹*", min_value=0.0, value=3800.0, step=50.0, format="%.2f")
        gst_rate = p2.selectbox("GST rate (%)", options=[5, 12, 18, 28], index=2)
        incl_gst = (Decimal(str(unit_price)) * (Decimal("100") + Decimal(str(gst_rate))) / Decimal("100")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
        st.caption(f"Price incl. GST: {format_inr(incl_gst, 0)}")

        st.markdown("**Stock**")
        s1, s2 = st.columns(2)
        opening_stock = s1.number_input("Opening stock", min_value=0, value=10, step=1)
        reorder_level = s2.number_input("Reorder level", min_value=0, value=5, step=1)

        b1, b2 = st.columns(2)
        save_btn = b1.form_submit_button("Save part", type="primary", use_container_width=True)
        cancel_btn = b2.form_submit_button("Cancel", use_container_width=True)

    if cancel_btn:
        st.rerun()

    if save_btn:
        clean_code = part_code.strip().upper()
        clean_name = part_name.strip()
        if not clean_code:
            st.error("Part code is required.")
            return
        if not clean_name:
            st.error("Part name is required.")
            return
        if float(unit_price) <= 0:
            st.error("Unit price must be greater than ₹0.")
            return

        dup_df = fetch_df("SELECT TOP 1 [PartID] FROM [dbo].[SpareParts] WHERE [PartCode] = ?;", (clean_code,))
        if not dup_df.empty:
            st.error(f"Part code '{clean_code}' already exists. Choose a unique code.")
            return

        try:
            new_id = add_spare_part(
                clean_code,
                clean_name,
                comp_cat,
                float(unit_price),
                float(gst_rate),
                int(opening_stock),
                int(reorder_level),
            )
            st.cache_data.clear()
            st.session_state["selected_part_id"] = int(new_id)
            st.toast("Part added")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not add part: {exc}")


@st.dialog("Restock part")
def _open_restock_dialog(preselected_part_id: int | None = None) -> None:
    all_parts = fetch_df(
        "SELECT [PartID], [PartCode], [PartName], [StockQuantity], [ReorderLevel] FROM [dbo].[SpareParts] ORDER BY [PartName] ASC;"
    )
    if all_parts.empty:
        st.info("No spare parts found.")
        return

    labels: list[str] = []
    id_by_label: dict[str, tuple[int, int, str]] = {}
    default_idx = 0
    for idx, r in all_parts.iterrows():
        pid = int(r["PartID"])
        clean_n = clean_part_display_name(r["PartName"])
        stk = int(r["StockQuantity"])
        lbl = f"{clean_n} · {stk} in stock ({r['PartCode']})"
        labels.append(lbl)
        id_by_label[lbl] = (pid, stk, clean_n)
        if preselected_part_id is not None and pid == int(preselected_part_id):
            default_idx = len(labels) - 1

    with st.form("sp_restock_dialog_form", clear_on_submit=False):
        chosen_lbl = st.selectbox("Part", options=labels, index=default_idx)
        pid, cur_stock, p_name = id_by_label[chosen_lbl]
        add_qty = st.number_input("Quantity to add*", min_value=1, value=10, step=1)
        new_stock = cur_stock + int(add_qty)
        st.info(f"New stock level: {cur_stock:,} → {new_stock:,}")

        b1, b2 = st.columns(2)
        confirm_btn = b1.form_submit_button("Confirm restock", type="primary", use_container_width=True)
        cancel_btn = b2.form_submit_button("Cancel", use_container_width=True)

    if cancel_btn:
        st.rerun()

    if confirm_btn:
        try:
            restock_spare_part(int(pid), int(add_qty), None)
            st.cache_data.clear()
            st.toast(f"Restocked {p_name} (+{int(add_qty)})")
            st.rerun()
        except Exception as exc:
            st.error(f"Restock failed: {exc}")


@st.dialog("Use in repair job")
def _open_use_part_dialog(part_row: dict[str, Any], role: str, technician_id: int | None) -> None:
    part_id = int(part_row["PartID"])
    avail_stock = int(part_row.get("StockQuantity") or 0)
    comp_cat = str(part_row.get("CompatibleCategory") or "Other")
    p_name = clean_part_display_name(part_row.get("PartName"))

    jobs_df = _get_eligible_repairing_jobs(comp_cat, role, technician_id)
    st.caption(f"Available: {avail_stock:,} in stock · Compatible with: {comp_cat}")

    if avail_stock <= 0:
        st.error("This part is out of stock and cannot be used on a repair job.")
        return

    if jobs_df.empty:
        st.info("No active 'Repairing' jobs match this part's compatible category.")
        return

    job_labels: list[str] = []
    job_ids: dict[str, int] = {}
    for _, jr in jobs_df.iterrows():
        jid = int(jr["JobID"])
        dev = f"{jr.get('BrandName', '')} {jr.get('ModelName', '')}".strip()
        tech_n = clean_part_display_name(jr.get("TechnicianName"))
        lbl = f"#{jid} · {dev} · {tech_n}"
        job_labels.append(lbl)
        job_ids[lbl] = jid

    with st.form("sp_use_part_form", clear_on_submit=False):
        sel_job_lbl = st.selectbox("Repairing job", options=job_labels)
        qty_used = st.number_input("Quantity to use", min_value=1, value=1, step=1)
        b1, b2 = st.columns(2)
        sub_btn = b1.form_submit_button("Record usage", type="primary", use_container_width=True)
        can_btn = b2.form_submit_button("Cancel", use_container_width=True)

    if can_btn:
        st.rerun()

    if sub_btn:
        if int(qty_used) > avail_stock:
            st.error(f"Requested quantity ({int(qty_used)}) exceeds available stock ({avail_stock}).")
            return
        try:
            record_repair_part_usage(int(job_ids[sel_job_lbl]), part_id, int(qty_used))
            st.cache_data.clear()
            st.toast(f"Used {int(qty_used)} × {p_name} on job #{job_ids[sel_job_lbl]}")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not record part usage: {exc}")


# --- Part Detail View ---

def _render_part_detail(part_id: int, role: str, technician_id: int | None, customer_id: int | None) -> None:
    top_l, top_r = st.columns([3, 1.5], vertical_alignment="center")
    with top_l:
        if st.button("← Back to results", key="sp_back_to_results"):
            st.session_state.pop("selected_part_id", None)
            st.rerun()

    with st.spinner("Loading part details..."):
        try:
            detail = _get_part_detail_and_stats(int(part_id))
        except Exception as exc:
            st.error(f"Could not load spare part details: {exc}")
            return

    part = detail.get("part")
    if not part:
        st.session_state.pop("selected_part_id", None)
        st.warning("Selected spare part was not found.")
        return

    stats = detail.get("stats") or {}
    p_name = clean_part_display_name(part.get("PartName"))
    p_code = str(part.get("PartCode") or "—")
    p_cat = str(part.get("CompatibleCategory") or "Other")
    p_stock = int(part.get("StockQuantity") or 0)
    p_reorder = int(part.get("ReorderLevel") or 0)
    p_status = compute_stock_status(p_stock, p_reorder, part.get("StockStatus"))
    p_color, p_tone = status_color_and_tone(p_status)

    unit_price = Decimal(str(part.get("UnitPriceINR") or 0))
    gst_pct = Decimal(str(part.get("GSTRatePercent") or 0))
    gst_amt = (unit_price * gst_pct / Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    total_incl_gst = (unit_price + gst_amt).quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    with top_l:
        st.caption(f"Spare Parts / {p_name}")

    with top_r:
        if role == ROLE_ADMIN:
            a_col1, a_col2 = st.columns(2)
            if a_col1.button("Restock", key=f"det_restock_{part_id}", use_container_width=True):
                _open_restock_dialog(preselected_part_id=int(part_id))
            if a_col2.button("Use in repair job", key=f"det_use_{part_id}", type="primary", use_container_width=True):
                _open_use_part_dialog(part, role, technician_id)
        elif role == ROLE_TECHNICIAN:
            if st.button("Use in repair job", key=f"det_use_tech_{part_id}", type="primary", use_container_width=True):
                _open_use_part_dialog(part, role, technician_id)

    # Header card
    st.markdown(
        f"""
        <div class="sp-card sp-gap">
            <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
                <div style="display:flex;align-items:center;gap:14px;">
                    <div class="sp-icon-lg">{part_icon(p_cat)}</div>
                    <div>
                        <div style="font-size:21px;font-weight:700;color:#F8FAFC;">{p_name}</div>
                        <div style="margin-top:6px;">
                            <span class="sp-chip">{p_code}</span>
                            <span class="sp-chip">{p_cat}</span>
                        </div>
                    </div>
                </div>
                <div>{badge(p_status, p_tone)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Side-by-side: Stock Gauge (left) & Price Breakdown (right)
    g_col, pr_col = st.columns(2, gap="medium")
    gauge_max = max(p_stock, max(p_reorder * 3, 10))

    with g_col:
        with st.container(border=True):
            st.markdown('<div style="font-size:15px;font-weight:600;color:#F8FAFC;">Stock level</div>', unsafe_allow_html=True)
            fig_gauge = go.Figure(
                go.Indicator(
                    mode="gauge+number",
                    value=p_stock,
                    number={"font": {"size": 28, "color": "#F8FAFC"}},
                    gauge={
                        "axis": {"range": [0, gauge_max], "tickfont": {"color": "#94A3B8"}},
                        "bar": {"color": p_color},
                        "bgcolor": "#222634",
                        "borderwidth": 1,
                        "bordercolor": "#2A2E3B",
                        "threshold": {
                            "line": {"color": "#F8FAFC", "width": 3},
                            "thickness": 0.85,
                            "value": p_reorder,
                        },
                    },
                )
            )
            fig_gauge.update_layout(
                height=210,
                margin=dict(t=20, b=10, l=20, r=20),
                paper_bgcolor="rgba(0,0,0,0)",
                font={"color": "#F8FAFC"},
            )
            st.plotly_chart(fig_gauge, use_container_width=True, config=PLOTLY_CONFIG)
            st.caption(f"Reorder threshold line: {p_reorder:,} units · Current status: {p_status}")

    with pr_col:
        with st.container(border=True):
            st.markdown('<div style="font-size:15px;font-weight:600;color:#F8FAFC;margin-bottom:10px;">Price breakdown</div>', unsafe_allow_html=True)
            base_pct = float((unit_price / total_incl_gst) * 100) if total_incl_gst > 0 else 85.0
            gst_share_pct = max(0.0, 100.0 - base_pct)
            st.markdown(
                f"""
                <div style="width:100%;height:14px;border-radius:999px;overflow:hidden;display:flex;background:#222634;margin-bottom:14px;">
                    <div style="width:{base_pct:.1f}%;background:#4F8CFF;"></div>
                    <div style="width:{gst_share_pct:.1f}%;background:#14B8A6;"></div>
                </div>
                <div style="font-size:14px;color:#E2E8F0;line-height:1.8;">
                    <div>Base price: <strong>{format_inr(unit_price, 0)}</strong></div>
                    <div>GST ({gst_pct:.0f}%): <strong>{format_inr(gst_amt, 0)}</strong></div>
                    <div style="font-size:15px;color:#F8FAFC;margin-top:4px;">Total incl. GST: <strong>{format_inr(total_incl_gst, 0)}</strong></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    # 4 mini stat cards
    tot_used = int(stats.get("TotalQtyUsed") or 0)
    rev_part = float(stats.get("RevenueFromPartINR") or 0.0)
    s1, s2, s3, s4 = st.columns(4)
    s1.markdown(
        f'<div class="sp-card"><div class="sp-kpi-label">In Stock</div><div class="sp-kpi-value">{p_stock:,}</div></div>',
        unsafe_allow_html=True,
    )
    s2.markdown(
        f'<div class="sp-card"><div class="sp-kpi-label">Reorder Level</div><div class="sp-kpi-value">{p_reorder:,}</div></div>',
        unsafe_allow_html=True,
    )
    s3.markdown(
        f'<div class="sp-card"><div class="sp-kpi-label">Total Quantity Used</div><div class="sp-kpi-value">{tot_used:,}</div></div>',
        unsafe_allow_html=True,
    )
    fourth_val = format_inr(rev_part, 0) if role == ROLE_ADMIN else "—"
    fourth_lbl = "Revenue From This Part" if role == ROLE_ADMIN else "Part Revenue (Admin)"
    s4.markdown(
        f'<div class="sp-card"><div class="sp-kpi-label">{fourth_lbl}</div><div class="sp-kpi-value">{fourth_val}</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    # 3 tabs
    t_usage, t_jobs, t_inv = st.tabs(["Usage", "Jobs & Customers", "Invoices"])

    with t_usage:
        try:
            m_df = _get_parts_used_over_time(role, technician_id, part_id=int(part_id))
            if m_df.empty:
                st.info("This part hasn't been used in any job yet")
            else:
                m_df["MonthDt"] = pd.to_datetime(m_df["UsageMonth"])
                m_df = m_df.sort_values("MonthDt")
                m_df["MonthLabel"] = m_df["MonthDt"].dt.strftime("%b %Y")
                m_df["QtyUsed"] = pd.to_numeric(m_df["QtyUsed"], errors="coerce").fillna(0).astype(int)

                fig_u = px.area(m_df, x="MonthLabel", y="QtyUsed", markers=True)
                fig_u.update_traces(line=dict(color="#4F8CFF", width=2.5), fillcolor="rgba(79, 140, 255, 0.16)")
                fig_u.update_layout(
                    height=240,
                    margin=dict(t=10, b=20, l=10, r=10),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    yaxis=dict(tickformat=",d", gridcolor="rgba(42,46,59,0.5)"),
                )
                st.plotly_chart(fig_u, use_container_width=True, config=PLOTLY_CONFIG)

            tl_df = _get_part_usage_timeline(int(part_id), role, technician_id)
            st.markdown("**Recent usage timeline**")
            if tl_df.empty:
                st.info("This part hasn't been used in any job yet")
            else:
                for _, tr in tl_df.iterrows():
                    dt_s = format_date_dd_mmm_yyyy(tr.get("AssignedAt"))
                    jid_s = f"Job #{int(tr['JobID'])}" if pd.notna(tr.get("JobID")) else "Job —"
                    u_qty = int(tr.get("QuantityUsed") or 0)
                    u_lbl = "1 unit" if u_qty == 1 else f"{u_qty} units"
                    tech_s = clean_part_display_name(tr.get("TechnicianName"))
                    st.markdown(
                        f'<div class="sp-part-card" style="padding:10px 14px;font-size:13px;color:#E2E8F0;">'
                        f"{dt_s} · {jid_s} · {u_lbl} · {tech_s}"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
        except Exception as exc:
            st.error(f"Could not load part usage history: {exc}")

    with t_jobs:
        try:
            jobs_df, _ = _get_part_jobs_customers_and_invoices(int(part_id), role, technician_id, customer_id)
            if jobs_df.empty:
                st.info("This part hasn't been used in any job yet")
            else:
                as_tbl = st.toggle("Show as table", value=False, key=f"jobs_tbl_toggle_{part_id}")
                if as_tbl:
                    tbl_rows = [
                        {
                            "Job ID": f"#{int(jr['JobID'])}",
                            "Status": str(jr.get("JobStatus") or "—"),
                            "Device": clean_part_display_name(jr.get("DeviceName")),
                            "Technician": clean_part_display_name(jr.get("TechnicianName")),
                            "Customer": clean_part_display_name(jr.get("CustomerName")),
                            "Quantity Used": int(jr.get("QuantityUsed") or 0),
                        }
                        for _, jr in jobs_df.iterrows()
                    ]
                    st.dataframe(pd.DataFrame(tbl_rows), use_container_width=True, hide_index=True)
                else:
                    for _, jr in jobs_df.iterrows():
                        j_st = str(jr.get("JobStatus") or "Pending")
                        j_tone = "success" if j_st.lower() == "completed" else ("info" if "repair" in j_st.lower() or "diagnos" in j_st.lower() else "warning")
                        st.markdown(
                            f"""
                            <div class="sp-part-card">
                                <div style="display:flex;justify-content:space-between;align-items:center;">
                                    <strong>Job #{int(jr['JobID'])} · {clean_part_display_name(jr.get('DeviceName'))}</strong>
                                    {badge(j_st, j_tone)}
                                </div>
                                <div style="font-size:12.5px;color:#94A3B8;margin-top:6px;">
                                    Technician: <strong style="color:#CBD5E1;">{clean_part_display_name(jr.get('TechnicianName'))}</strong> ·
                                    Customer: <strong style="color:#CBD5E1;">{clean_part_display_name(jr.get('CustomerName'))}</strong> ·
                                    Qty used: <strong style="color:#F8FAFC;">{int(jr.get('QuantityUsed') or 0)}</strong>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
        except Exception as exc:
            st.error(f"Could not load linked jobs: {exc}")

    with t_inv:
        try:
            _, inv_df = _get_part_jobs_customers_and_invoices(int(part_id), role, technician_id, customer_id)
            if inv_df.empty:
                st.info("No invoices found for this spare part yet.")
            else:
                for _, ir in inv_df.iterrows():
                    ps = str(ir.get("PaymentStatus") or "Unpaid")
                    ps_low = ps.lower()
                    if ps_low == "paid":
                        p_disp = "🟢 Paid"
                    elif "partial" in ps_low:
                        p_disp = "🟠 Partial"
                    else:
                        p_disp = "🔴 Unpaid"
                    st.markdown(
                        f"""
                        <div class="sp-part-card">
                            <div style="display:flex;justify-content:space-between;align-items:center;">
                                <strong>{ir.get('InvoiceNumber') or '—'}</strong>
                                <span>{p_disp}</span>
                            </div>
                            <div style="font-size:12.5px;color:#94A3B8;margin-top:6px;">
                                Date: <strong style="color:#CBD5E1;">{format_date_dd_mmm_yyyy(ir.get('IssuedAt'))}</strong> ·
                                Amount: <strong style="color:#F8FAFC;">{format_inr(ir.get('TotalAmountINR'), 0)}</strong>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
        except Exception as exc:
            st.error(f"Could not load invoices for part: {exc}")


# --- Main Spare Parts Page ---

def render() -> None:
    inject_css()
    db_ok = _check_db_connected()
    render_sidebar(active_page="Spare Parts", db_connected=db_ok, checkpoint="S33_Spare_Parts.png")

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please verify your SQL Server connection.")
        return

    user = get_current_user() or {}
    role = str(user.get("role", ROLE_ADMIN))
    tech_id = user.get("technician_id")
    cust_id = user.get("customer_id")

    # Customer accounts do not see spare parts inventory; show only parts on their own invoices read-only
    if role == ROLE_CUSTOMER:
        st.markdown(
            '<h1 class="sp-title">Spare Parts on My Invoices</h1>'
            '<p class="sp-subtitle">Read-only view of spare parts recorded on your service invoices</p>',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)
        try:
            c_parts = fetch_df(
                """
                SELECT
                    inv.[InvoiceNumber],
                    sp.[PartCode],
                    sp.[PartName],
                    sp.[CompatibleCategory],
                    rp.[QuantityUsed],
                    rp.[UnitPriceINR]
                FROM [dbo].[Invoices] inv
                INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
                INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
                INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
                INNER JOIN [dbo].[RepairParts] rp ON rj.[JobID] = rp.[JobID]
                INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
                WHERE p.[CustomerID] = ?
                ORDER BY inv.[IssuedAt] DESC
                """,
                (int(cust_id or 0),),
            )
            if c_parts.empty:
                st.info("No spare parts appear on your invoices yet.")
            else:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Invoice No.": r.get("InvoiceNumber") or "—",
                                "Part": clean_part_display_name(r.get("PartName")),
                                "Category": r.get("CompatibleCategory") or "—",
                                "Quantity Used": int(r.get("QuantityUsed") or 0),
                                "Unit Price": format_inr(r.get("UnitPriceINR"), 0),
                            }
                            for _, r in c_parts.iterrows()
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
        except Exception as exc:
            st.error(f"Could not load invoice spare parts: {exc}")
        return

    st.session_state.setdefault("part_search_active", False)
    st.session_state.setdefault("sp_filter_q", "")
    st.session_state.setdefault("sp_filter_cat", "All")
    st.session_state.setdefault("sp_filter_status", "All")
    st.session_state.setdefault("sp_sort_by", "Lowest stock first")
    st.session_state.setdefault("sp_page", 1)
    st.session_state.setdefault("sp_view_mode", "Cards")

    selected_part = st.session_state.get("selected_part_id")
    if selected_part is not None:
        _render_part_detail(
            int(selected_part),
            role=role,
            technician_id=int(tech_id) if tech_id is not None else None,
            customer_id=int(cust_id) if cust_id is not None else None,
        )
        return

    with st.spinner("Loading spare-parts summary..."):
        try:
            kpis = _get_inventory_summary_kpis(role, int(tech_id) if tech_id is not None else None)
            cat_df = _get_category_breakdown()
        except Exception as exc:
            st.error(f"Could not load spare-parts overview metrics: {exc}")
            return

    categories_list = cat_df["CategoryName"].dropna().astype(str).tolist() if not cat_df.empty else []
    min_p = float(kpis.get("MinPriceINR") or 0.0)
    max_p = float(kpis.get("MaxPriceINR") or 5000.0)
    if max_p <= min_p:
        max_p = min_p + 1000.0

    st.session_state.setdefault("sp_price_range", (min_p, max_p))
    cur_price_min, cur_price_max = st.session_state["sp_price_range"]
    cur_price_min = max(min_p, min(float(cur_price_min), max_p))
    cur_price_max = max(cur_price_min, min(float(cur_price_max), max_p))

    search_active = bool(st.session_state.get("part_search_active", False))
    all_filtered_df = pd.DataFrame()
    page_df = pd.DataFrame()
    total_matching = 0

    if search_active:
        page_size_default = 12 if st.session_state.get("sp_view_mode", "Cards") == "Cards" else 15
        page_size = int(st.session_state.get("sp_page_size", page_size_default))
        cur_page = int(st.session_state.get("sp_page", 1))
        with st.spinner("Searching spare parts..."):
            try:
                page_df, total_matching, all_filtered_df = _search_spare_parts_paginated(
                    search_text=str(st.session_state.get("sp_filter_q", "")),
                    category=str(st.session_state.get("sp_filter_cat", "All")),
                    stock_status=str(st.session_state.get("sp_filter_status", "All")),
                    min_price=cur_price_min,
                    max_price=cur_price_max,
                    sort_by=str(st.session_state.get("sp_sort_by", "Lowest stock first")),
                    page=cur_page,
                    page_size=page_size,
                )
            except Exception as exc:
                st.error(f"Could not search spare parts: {exc}")
                return

        typed_q = str(st.session_state.get("sp_filter_q", "")).strip().upper()
        if total_matching == 1 and not all_filtered_df.empty:
            only_row = all_filtered_df.iloc[0]
            if typed_q and str(only_row.get("PartCode") or "").strip().upper() == typed_q:
                st.session_state["selected_part_id"] = int(only_row["PartID"])
                st.rerun()

    # 1. Page Header
    h_left, h_right = st.columns([2.2, 1.3], vertical_alignment="center")
    with h_left:
        st.markdown(
            '<h1 class="sp-title">Spare Parts</h1>'
            '<p class="sp-subtitle">Stock levels, pricing and where every part is used</p>',
            unsafe_allow_html=True,
        )
    with h_right:
        if role == ROLE_ADMIN:
            b1, b2, b3 = st.columns(3)
            if b1.button("+ Add Spare Part", type="primary", use_container_width=True, key="sp_hdr_add"):
                _open_add_part_dialog(categories_list)
            if b2.button("Restock", use_container_width=True, key="sp_hdr_restock"):
                _open_restock_dialog()
            csv_data = all_filtered_df.to_csv(index=False).encode("utf-8") if search_active else b""
            b3.download_button(
                "Export CSV",
                data=csv_data,
                file_name="spare_parts_filtered.csv",
                mime="text/csv",
                disabled=not search_active,
                use_container_width=True,
                key="sp_hdr_export",
            )
        elif role == ROLE_TECHNICIAN:
            csv_data = all_filtered_df.to_csv(index=False).encode("utf-8") if search_active else b""
            st.download_button(
                "Export CSV",
                data=csv_data,
                file_name="spare_parts_filtered.csv",
                mime="text/csv",
                disabled=not search_active,
                use_container_width=True,
                key="sp_hdr_export_tech",
            )

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    # 2. Summary Cards (4 equal cards, one row)
    tot_parts = int(kpis.get("TotalParts") or 0)
    low_cnt = int(kpis.get("LowStockCount") or 0)
    out_cnt = int(kpis.get("OutOfStockCount") or 0)

    if role == ROLE_ADMIN:
        val_metric_label = "Inventory Value"
        val_metric_disp = format_inr(kpis.get("InventoryValueINR") or 0, 0)
        val_metric_cap = "Stock × unit price (INR)"
    else:
        val_metric_label = "Parts Used This Month"
        val_metric_disp = f"{int(kpis.get('PartsUsedThisMonth') or 0):,}"
        val_metric_cap = "Current month usage"

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f'<div class="sp-card"><div style="display:flex;align-items:center;gap:12px;"><div class="sp-icon-circle">⚙️</div>'
        f'<div><div class="sp-kpi-label">Total Parts</div><div class="sp-kpi-value">{tot_parts:,}</div>'
        f'<div class="sp-kpi-caption">Catalog SKUs</div></div></div></div>',
        unsafe_allow_html=True,
    )
    c2.markdown(
        f'<div class="sp-card"><div style="display:flex;align-items:center;gap:12px;"><div class="sp-icon-circle">💰</div>'
        f'<div><div class="sp-kpi-label">{val_metric_label}</div><div class="sp-kpi-value">{val_metric_disp}</div>'
        f'<div class="sp-kpi-caption">{val_metric_cap}</div></div></div></div>',
        unsafe_allow_html=True,
    )
    c3.markdown(
        f'<div class="sp-card"><div style="display:flex;align-items:center;gap:12px;"><div class="sp-icon-circle">⚠️</div>'
        f'<div><div class="sp-kpi-label">Low Stock</div><div class="sp-kpi-value" style="color:#F59E0B;">{low_cnt:,}</div>'
        f'<div class="sp-kpi-caption">At or below reorder level</div></div></div></div>',
        unsafe_allow_html=True,
    )
    c4.markdown(
        f'<div class="sp-card"><div style="display:flex;align-items:center;gap:12px;"><div class="sp-icon-circle">🛑</div>'
        f'<div><div class="sp-kpi-label">Out of Stock</div><div class="sp-kpi-value" style="color:#EF4444;">{out_cnt:,}</div>'
        f'<div class="sp-kpi-caption">Zero units remaining</div></div></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    # 3. Stock-Health Strip (Left 35% donut + Right 65% three clickable tiles)
    in_cnt = int(kpis.get("InStockCount") or max(0, tot_parts - low_cnt - out_cnt))
    strip_l, strip_r = st.columns([0.35, 0.65], gap="medium")

    with strip_l:
        with st.container(border=True):
            st.markdown('<div style="font-size:15px;font-weight:600;color:#F8FAFC;">Stock Health</div>', unsafe_allow_html=True)
            h_df = pd.DataFrame(
                [
                    {"Bucket": "In stock", "Count": in_cnt, "Color": "#22C55E"},
                    {"Bucket": "Low stock", "Count": low_cnt, "Color": "#F59E0B"},
                    {"Bucket": "Out of stock", "Count": out_cnt, "Color": "#EF4444"},
                ]
            )
            if tot_parts > 0:
                fig_h = px.pie(
                    h_df,
                    names="Bucket",
                    values="Count",
                    hole=0.66,
                    color="Bucket",
                    color_discrete_map={"In stock": "#22C55E", "Low stock": "#F59E0B", "Out of stock": "#EF4444"},
                )
                fig_h.update_traces(textinfo="none", marker=dict(line=dict(color="#1A1D27", width=2)))
                fig_h.update_layout(
                    height=180,
                    margin=dict(t=8, b=8, l=8, r=8),
                    showlegend=False,
                    paper_bgcolor="rgba(0,0,0,0)",
                    annotations=[
                        dict(
                            text=f"<b>{tot_parts:,}</b><br><span style='font-size:11px;color:#94A3B8;'>Total</span>",
                            x=0.5,
                            y=0.5,
                            font=dict(size=18, color="#F8FAFC"),
                            showarrow=False,
                        )
                    ],
                )
                st.plotly_chart(fig_h, use_container_width=True, config=PLOTLY_CONFIG)
                leg_parts = []
                for _, hr in h_df.iterrows():
                    pct = (int(hr["Count"]) / tot_parts * 100.0) if tot_parts > 0 else 0.0
                    leg_parts.append(f"<span style='color:{hr['Color']};font-weight:600;'>{hr['Bucket']}</span>: {int(hr['Count']):,} ({pct:.0f}%)")
                st.markdown(
                    f"<div style='font-size:11.5px;color:#CBD5E1;text-align:center;'>{' · '.join(leg_parts)}</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.info("No spare parts available.")

    with strip_r:
        t_in, t_low, t_out = st.columns(3, gap="medium")
        for col, lbl, cnt_val, top_hex, key_tag in [
            (t_in, "In stock", in_cnt, "#22C55E", "tile_in_stock"),
            (t_low, "Low stock", low_cnt, "#F59E0B", "tile_low_stock"),
            (t_out, "Out of stock", out_cnt, "#EF4444", "tile_out_stock"),
        ]:
            with col:
                st.markdown(
                    f'<div class="sp-health-tile" style="border-top:3px solid {top_hex};margin-bottom:8px;">'
                    f'<div style="font-size:12.5px;color:#94A3B8;font-weight:500;">{lbl}</div>'
                    f'<div style="font-size:24px;font-weight:700;color:#F8FAFC;margin-top:4px;">{cnt_val:,}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
                if st.button(f"Filter {lbl}", key=key_tag, use_container_width=True):
                    st.session_state["sp_filter_status"] = lbl
                    st.session_state["part_search_active"] = True
                    st.session_state["sp_page"] = 1
                    st.rerun()

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    # 4. Search Panel (inside st.form)
    with st.container(border=True):
        with st.form("sp_search_form", clear_on_submit=False):
            q_val = st.text_input(
                "Search spare parts",
                value=str(st.session_state.get("sp_filter_q", "")),
                placeholder="🔍 Search by part name or code",
                help="Search by part code (e.g., PRT-0150) or part name.",
            )
            st.caption("Tip: type a code like PRT-0150 to open that part directly.")

            f1, f2, f3 = st.columns([1.2, 1.2, 1.6])
            cat_opts = ["All"] + categories_list
            cur_cat = str(st.session_state.get("sp_filter_cat", "All"))
            cat_idx = cat_opts.index(cur_cat) if cur_cat in cat_opts else 0
            f_cat = f1.selectbox("Category", options=cat_opts, index=cat_idx, help="Filter by compatible device category.")

            st_opts = ["All", "In stock", "Low stock", "Out of stock"]
            cur_st = str(st.session_state.get("sp_filter_status", "All"))
            st_idx = st_opts.index(cur_st) if cur_st in st_opts else 0
            f_st = f2.selectbox("Stock status", options=st_opts, index=st_idx, help="Filter by stock health bucket.")

            p_rng = f3.slider(
                "Price range (₹)",
                min_value=float(min_p),
                max_value=float(max_p),
                value=(cur_price_min, cur_price_max),
                step=50.0,
                help="Filter spare parts by unit price in INR.",
            )

            a1, a2, a3, a4 = st.columns([1.2, 1.4, 1.4, 1.0])
            do_search = a1.form_submit_button("Search", type="primary", use_container_width=True)
            do_show_all = a2.form_submit_button("Show all spare parts", use_container_width=True)
            do_needs_restock = a3.form_submit_button("Needs restocking", use_container_width=True)
            do_clear = a4.form_submit_button("Clear", use_container_width=True)

        if do_search:
            has_criteria = bool(
                q_val.strip()
                or f_cat != "All"
                or f_st != "All"
                or float(p_rng[0]) > float(min_p)
                or float(p_rng[1]) < float(max_p)
            )
            st.session_state["sp_filter_q"] = q_val.strip()
            st.session_state["sp_filter_cat"] = f_cat
            st.session_state["sp_filter_status"] = f_st
            st.session_state["sp_price_range"] = (float(p_rng[0]), float(p_rng[1]))
            st.session_state["sp_page"] = 1
            st.session_state["part_search_active"] = has_criteria
            st.rerun()

        if do_show_all:
            st.session_state["sp_filter_q"] = q_val.strip()
            st.session_state["sp_filter_cat"] = "All"
            st.session_state["sp_filter_status"] = "All"
            st.session_state["sp_price_range"] = (float(min_p), float(max_p))
            st.session_state["sp_page"] = 1
            st.session_state["part_search_active"] = True
            st.rerun()

        if do_needs_restock:
            st.session_state["sp_filter_q"] = ""
            st.session_state["sp_filter_cat"] = "All"
            st.session_state["sp_filter_status"] = "Low stock"
            st.session_state["sp_price_range"] = (float(min_p), float(max_p))
            st.session_state["sp_page"] = 1
            st.session_state["part_search_active"] = True
            st.rerun()

        if do_clear:
            st.session_state["sp_filter_q"] = ""
            st.session_state["sp_filter_cat"] = "All"
            st.session_state["sp_filter_status"] = "All"
            st.session_state["sp_price_range"] = (float(min_p), float(max_p))
            st.session_state["sp_page"] = 1
            st.session_state["part_search_active"] = False
            st.rerun()

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    # 5. Overview (shown ONLY while no search is active) OR Results (shown ONLY after a search)
    if not search_active:
        # Browse by category (up to 5 per row)
        st.subheader("Browse by category")
        if not cat_df.empty:
            cat_rows = cat_df.to_dict("records")
            for start_i in range(0, len(cat_rows), 5):
                row_cols = st.columns(5, gap="small")
                for offset in range(5):
                    if start_i + offset >= len(cat_rows):
                        continue
                    item = cat_rows[start_i + offset]
                    c_name = str(item["CategoryName"])
                    c_cnt = int(item["PartCount"])
                    c_low = int(item.get("LowCount") or 0) + int(item.get("OutCount") or 0)
                    low_tag = f'<div style="margin-top:6px;">{badge(f"{c_low} low", "warning")}</div>' if c_low > 0 else ""
                    with row_cols[offset]:
                        st.markdown(
                            f'<div class="sp-cat-tile" style="margin-bottom:6px;">'
                            f'<div style="font-size:18px;">{part_icon(c_name)}</div>'
                            f'<div style="font-size:13.5px;font-weight:600;color:#F8FAFC;margin-top:6px;">{c_name}</div>'
                            f'<div style="font-size:12px;color:#94A3B8;">{c_cnt:,} parts</div>'
                            f"{low_tag}</div>",
                            unsafe_allow_html=True,
                        )
                        if st.button(f"Open {c_name}", key=f"cat_tile_btn_{c_name}", use_container_width=True):
                            st.session_state["sp_filter_cat"] = c_name
                            st.session_state["part_search_active"] = True
                            st.session_state["sp_page"] = 1
                            st.rerun()

        st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

        # Charts Row: Most Used Parts (60%) + Parts Used Over Time (40%)
        ch_l, ch_r = st.columns([0.60, 0.40], gap="medium")
        with ch_l:
            with st.container(border=True):
                st.markdown("**Most Used Parts**")
                st.caption("Top 10 parts by total quantity used in repair jobs")
                try:
                    mu_df = _get_most_used_parts(role, int(tech_id) if tech_id is not None else None, limit=10)
                    if not mu_df.empty:
                        mu_df["CleanName"] = mu_df["PartName"].apply(clean_part_display_name)
                        mu_df["TotalQtyUsed"] = pd.to_numeric(mu_df["TotalQtyUsed"], errors="coerce").fillna(0).astype(int)
                        mu_sorted = mu_df.sort_values("TotalQtyUsed", ascending=True)
                        fig_mu = px.bar(mu_sorted, x="TotalQtyUsed", y="CleanName", orientation="h")
                        fig_mu.update_traces(marker_color="#4F8CFF")
                        fig_mu.update_layout(
                            height=280,
                            margin=dict(t=10, b=20, l=10, r=15),
                            paper_bgcolor="rgba(0,0,0,0)",
                            plot_bgcolor="rgba(0,0,0,0)",
                            xaxis=dict(tickformat=",d", gridcolor="rgba(42,46,59,0.5)"),
                            yaxis=dict(title=None),
                        )
                        st.plotly_chart(fig_mu, use_container_width=True, config=PLOTLY_CONFIG)
                    else:
                        st.info("No part usage recorded yet.")
                except Exception as exc:
                    st.error(f"Could not load Most Used Parts chart: {exc}")

        with ch_r:
            with st.container(border=True):
                st.markdown("**Parts Used Over Time**")
                st.caption("Monthly quantity of spare parts consumed")
                try:
                    ot_df = _get_parts_used_over_time(role, int(tech_id) if tech_id is not None else None, part_id=None)
                    if not ot_df.empty:
                        ot_df["MonthDt"] = pd.to_datetime(ot_df["UsageMonth"])
                        ot_df = ot_df.sort_values("MonthDt")
                        ot_df["MonthLabel"] = ot_df["MonthDt"].dt.strftime("%b %Y")
                        ot_df["QtyUsed"] = pd.to_numeric(ot_df["QtyUsed"], errors="coerce").fillna(0).astype(int)
                        fig_ot = px.area(ot_df, x="MonthLabel", y="QtyUsed", markers=True)
                        fig_ot.update_traces(line=dict(color="#14B8A6", width=2.5), fillcolor="rgba(20, 184, 166, 0.16)")
                        fig_ot.update_layout(
                            height=280,
                            margin=dict(t=10, b=20, l=10, r=15),
                            paper_bgcolor="rgba(0,0,0,0)",
                            plot_bgcolor="rgba(0,0,0,0)",
                            yaxis=dict(tickformat=",d", gridcolor="rgba(42,46,59,0.5)"),
                            xaxis=dict(title=None),
                        )
                        st.plotly_chart(fig_ot, use_container_width=True, config=PLOTLY_CONFIG)
                    else:
                        st.info("No monthly part consumption data yet.")
                except Exception as exc:
                    st.error(f"Could not load Parts Used Over Time chart: {exc}")

        # Admin-only full-width chart: Inventory Value by Category
        if role == ROLE_ADMIN and not cat_df.empty:
            st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown("**Inventory Value by Category**")
                st.caption("Stock valuation in ₹ across compatible categories")
                val_df = cat_df.copy()
                val_df["CategoryValueINR"] = pd.to_numeric(val_df["CategoryValueINR"], errors="coerce").fillna(0.0)
                val_df["FormattedINR"] = val_df["CategoryValueINR"].apply(lambda v: format_inr(v, 0))
                val_sorted = val_df.sort_values("CategoryValueINR", ascending=True)
                fig_val = px.bar(
                    val_sorted,
                    x="CategoryValueINR",
                    y="CategoryName",
                    orientation="h",
                    custom_data=["FormattedINR"],
                )
                fig_val.update_traces(
                    marker_color="#4F8CFF",
                    hovertemplate="<b>%{y}</b><br>Inventory Value: %{customdata[0]}<extra></extra>",
                )
                fig_val.update_layout(
                    height=250,
                    margin=dict(t=10, b=20, l=10, r=20),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(tickformat=",.0f", title="Value (₹)", gridcolor="rgba(42,46,59,0.5)"),
                    yaxis=dict(title=None),
                )
                st.plotly_chart(fig_val, use_container_width=True, config=PLOTLY_CONFIG)

        st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)
        st.info("Search above or pick a category to see spare parts.")
        return

    # 6. Results (shown ONLY after a search)
    cur_q = str(st.session_state.get("sp_filter_q", ""))
    cur_cat = str(st.session_state.get("sp_filter_cat", "All"))
    cur_st = str(st.session_state.get("sp_filter_status", "All"))
    cur_sort = str(st.session_state.get("sp_sort_by", "Lowest stock first"))
    cur_page = int(st.session_state.get("sp_page", 1))
    view_mode = str(st.session_state.get("sp_view_mode", "Cards"))
    page_size = int(st.session_state.get("sp_page_size", 12 if view_mode == "Cards" else 15))

    top_res_l, top_res_r = st.columns([3.2, 1.0], vertical_alignment="center")
    with top_res_l:
        if total_matching > 0 and not page_df.empty:
            s_idx = (cur_page - 1) * page_size + 1
            e_idx = min(s_idx + len(page_df) - 1, total_matching)
            st.markdown(f"**Showing {s_idx}–{e_idx} of {total_matching:,} parts**")
        else:
            st.markdown("**0 parts matching**")

        if cur_q:
            if st.button(f"Search: {cur_q} ✕", key="chip_rem_q"):
                st.session_state["sp_filter_q"] = ""
                st.session_state["sp_page"] = 1
                st.rerun()
        if cur_cat != "All":
            if st.button(f"Category: {cur_cat} ✕", key="chip_rem_cat"):
                st.session_state["sp_filter_cat"] = "All"
                st.session_state["sp_page"] = 1
                st.rerun()
        if cur_st != "All":
            if st.button(f"Status: {cur_st} ✕", key="chip_rem_st"):
                st.session_state["sp_filter_status"] = "All"
                st.session_state["sp_page"] = 1
                st.rerun()

    with top_res_r:
        if st.button("← Back to overview", key="sp_back_overview", use_container_width=True):
            st.session_state["part_search_active"] = False
            st.session_state["sp_page"] = 1
            st.rerun()

    if total_matching == 0 or page_df.empty:
        st.info("No spare parts match your search")
        if st.button("Clear filters", key="sp_empty_clear"):
            st.session_state["sp_filter_q"] = ""
            st.session_state["sp_filter_cat"] = "All"
            st.session_state["sp_filter_status"] = "All"
            st.session_state["sp_price_range"] = (float(min_p), float(max_p))
            st.session_state["sp_page"] = 1
            st.session_state["part_search_active"] = False
            st.rerun()
        return

    ctl_l, ctl_r = st.columns([1.4, 1.4], vertical_alignment="center")
    with ctl_l:
        chosen_mode = st.segmented_control(
            "View mode",
            options=["Cards", "Table"],
            default=view_mode if view_mode in ("Cards", "Table") else "Cards",
            label_visibility="collapsed",
        )
        if chosen_mode and chosen_mode != view_mode:
            st.session_state["sp_view_mode"] = chosen_mode
            st.session_state["sp_page_size"] = 12 if chosen_mode == "Cards" else 15
            st.session_state["sp_page"] = 1
            st.rerun()

    with ctl_r:
        sort_opts = ["Lowest stock first", "Name A–Z", "Price low to high", "Price high to low", "Most used"]
        new_sort = st.selectbox(
            "Sort by",
            options=sort_opts,
            index=sort_opts.index(cur_sort) if cur_sort in sort_opts else 0,
            key="sp_sort_selector",
            help="Sort search results.",
        )
        if new_sort != cur_sort:
            st.session_state["sp_sort_by"] = new_sort
            st.session_state["sp_page"] = 1
            st.rerun()

    st.markdown('<div class="sp-gap"></div>', unsafe_allow_html=True)

    active_mode = st.session_state.get("sp_view_mode", "Cards")
    if active_mode == "Cards":
        p_rows = page_df.to_dict("records")
        for r_start in range(0, len(p_rows), 4):
            g_cols = st.columns(4, gap="medium")
            for idx, g_col in enumerate(g_cols):
                if r_start + idx >= len(p_rows):
                    continue
                pr = p_rows[r_start + idx]
                pid = int(pr["PartID"])
                p_nm = clean_part_display_name(pr.get("PartName"))
                p_cd = str(pr.get("PartCode") or "—")
                p_ct = str(pr.get("CompatibleCategory") or "Other")
                p_pr = format_inr(pr.get("UnitPriceINR"), 0)
                p_gst = int(float(pr.get("GSTRatePercent") or 0))
                p_sk = int(pr.get("StockQuantity") or 0)
                p_rl = int(pr.get("ReorderLevel") or 0)
                p_st = compute_stock_status(p_sk, p_rl, pr.get("StockStatus"))
                _, p_tn = status_color_and_tone(p_st)

                with g_col:
                    with st.container(border=True):
                        st.markdown(
                            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">'
                            f'<div class="sp-icon-circle">{part_icon(p_ct)}</div>'
                            f"{badge(p_st, p_tn)}</div>"
                            f'<div style="font-size:15px;font-weight:700;color:#F8FAFC;">{p_nm}</div>'
                            f'<div style="font-size:12px;color:#94A3B8;margin-bottom:8px;">{p_cd}</div>'
                            f'<div style="margin-bottom:10px;"><span class="sp-chip">{p_ct}</span></div>'
                            f'<div style="font-size:15px;font-weight:700;color:#F8FAFC;">{p_pr} '
                            f'<span style="font-size:11.5px;font-weight:400;color:#94A3B8;">+{p_gst}% GST</span></div>'
                            f'<div style="margin-top:8px;">{stock_bar(p_sk, p_rl, p_st)}</div>',
                            unsafe_allow_html=True,
                        )
                        if st.button("View", key=f"sp_card_view_{pid}", use_container_width=True):
                            st.session_state["selected_part_id"] = pid
                            st.rerun()
    else:
        tbl_data = []
        for _, pr in page_df.iterrows():
            p_sk = int(pr.get("StockQuantity") or 0)
            p_rl = int(pr.get("ReorderLevel") or 0)
            p_st = compute_stock_status(p_sk, p_rl, pr.get("StockStatus"))
            p_icon_txt = "🟢" if p_st == "In stock" else ("🟡" if p_st == "Low stock" else "🔴")
            tbl_data.append(
                {
                    "Code": str(pr.get("PartCode") or "—"),
                    "Part": clean_part_display_name(pr.get("PartName")),
                    "Category": str(pr.get("CompatibleCategory") or "—"),
                    "Price (₹)": format_inr(pr.get("UnitPriceINR"), 0),
                    "GST": f"{int(float(pr.get('GSTRatePercent') or 0))}%",
                    "In Stock": p_sk,
                    "Reorder At": p_rl,
                    "Status": f"{p_icon_txt} {p_st}",
                }
            )
        t_df = pd.DataFrame(tbl_data)
        ev = st.dataframe(
            t_df,
            use_container_width=True,
            hide_index=True,
            height=len(t_df) * 38 + 42,
            on_select="rerun",
            selection_mode="single-row",
            key=f"sp_table_grid_p{cur_page}",
        )
        sel_rows = ev.selection.rows if ev and ev.selection else []
        if sel_rows:
            st.session_state["selected_part_id"] = int(page_df.iloc[sel_rows[0]]["PartID"])
            st.rerun()

    total_pages = max(1, math.ceil(total_matching / page_size))
    pg1, pg2, pg3, pg4 = st.columns([1, 2, 1, 1.3], vertical_alignment="center")
    if pg1.button("Previous", disabled=(cur_page <= 1), key="sp_prev_btn", use_container_width=True):
        st.session_state["sp_page"] = cur_page - 1
        st.rerun()
    pg2.markdown(
        f"<div style='text-align:center;font-size:13px;color:#CBD5E1;'>Page <strong>{cur_page}</strong> of <strong>{total_pages}</strong></div>",
        unsafe_allow_html=True,
    )
    if pg3.button("Next", disabled=(cur_page >= total_pages), key="sp_next_btn", use_container_width=True):
        st.session_state["sp_page"] = cur_page + 1
        st.rerun()

    size_choices = [12, 24, 48] if active_mode == "Cards" else [10, 15, 25]
    cur_sz = page_size if page_size in size_choices else size_choices[0]
    picked_sz = pg4.selectbox(
        "Page size",
        options=size_choices,
        index=size_choices.index(cur_sz),
        label_visibility="collapsed",
        key="sp_page_size_box",
    )
    if int(picked_sz) != page_size:
        st.session_state["sp_page_size"] = int(picked_sz)
        st.session_state["sp_page"] = 1
        st.rerun()


if __name__ == "__main__":
    render()