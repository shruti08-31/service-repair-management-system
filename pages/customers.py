from __future__ import annotations

import hashlib
import math
import re
from datetime import date, datetime
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

from config.db_connection import execute_in_transaction, fetch_df
from data.queries import (
    get_customer_invoices_and_parts,
    get_customer_products_detail,
    get_customer_repair_history,
    get_customers,
)
from logic.services import create_customer, update_customer
from utils.role_access import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_TECHNICIAN, get_current_user
from utils.shared_ui import (
    badge,
    format_date_dd_mmm_yyyy,
    format_inr,
    format_phone,
    inject_css,
    render_sidebar,
)

PLOTLY_CONFIG = {"displayModeBar": False}

INDIAN_STATES_AND_UTS = [
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
]

AVATAR_PALETTE = [
    "#4F8CFF",
    "#14B8A6",
    "#8B5CF6",
    "#F59E0B",
    "#EC4899",
    "#22C55E",
    "#06B6D4",
    "#F97316",
]

CUSTOMERS_PAGE_CSS = """
<style>
.block-container {
    padding-top: 0.75rem !important;
    padding-bottom: 2rem !important;
}

.cust-res-gap {
    margin-bottom: 24px;
}

.cust-chip-row {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 8px;
    align-items: center;
}

.cust-recent-chip {
    background: #222634;
    border: 1px solid #2A2E3B;
    color: #E2E8F0;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}

.cust-snapshot-card {
    background: #1A1D27;
    border: 1px solid #2A2E3B;
    border-radius: 14px;
    padding: 22px 24px;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.35);
}

.cust-avatar-72 {
    width: 72px;
    height: 72px;
    border-radius: 999px;
    color: #FFFFFF;
    font-size: 24px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.cust-avatar-40 {
    width: 40px;
    height: 40px;
    border-radius: 999px;
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.cust-contact-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #222634;
    border: 1px solid #2A2E3B;
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 12.5px;
    color: #E2E8F0;
}

.cust-mini-stat {
    background: #222634;
    border: 1px solid #2A2E3B;
    border-radius: 12px;
    padding: 12px 14px;
    display: flex;
    align-items: center;
    gap: 10px;
}

.cust-mini-icon {
    width: 34px;
    height: 34px;
    border-radius: 999px;
    background: rgba(79, 140, 255, 0.14);
    border: 1px solid rgba(79, 140, 255, 0.35);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 15px;
    flex-shrink: 0;
}

.cust-dev-chip {
    background: #222634;
    border: 1px solid #2A2E3B;
    border-radius: 10px;
    padding: 9px 12px;
    min-width: 190px;
}

.cust-tl-item {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 8px 0;
    border-bottom: 1px solid rgba(42, 46, 59, 0.65);
    font-size: 13px;
}

.cust-tl-item:last-child {
    border-bottom: none;
}

.cust-tl-dot {
    width: 10px;
    height: 10px;
    border-radius: 999px;
    margin-top: 5px;
    flex-shrink: 0;
}

.cust-grid-card {
    background: #1A1D27;
    border: 1px solid #2A2E3B;
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.28);
    margin-bottom: 8px;
}

.cust-hl {
    background: rgba(79, 140, 255, 0.28);
    color: #FFFFFF;
    padding: 0 3px;
    border-radius: 4px;
    font-weight: 700;
}

.cust-empty-box {
    background: #1A1D27;
    border: 1px solid #2A2E3B;
    border-radius: 14px;
    padding: 28px 24px;
    text-align: center;
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.3);
}
</style>
"""


def _inject_customers_css() -> None:
    """Injects shared RepairDesk CSS plus customer page layout styles."""
    inject_css()
    st.markdown(CUSTOMERS_PAGE_CSS, unsafe_allow_html=True)


def _clean_text(val: Any) -> str:
    """Returns '—' for null/blank/sentinel values and trimmed text otherwise."""
    if val is None:
        return "—"
    s = str(val).strip()
    if not s or s.lower() in ("none", "nan", "nat"):
        return "—"
    return s


def _display_customer_name(val: Any) -> str:
    """Cleans trailing ' #142' suffix for display."""
    cleaned = _clean_text(val)
    if cleaned == "—":
        return cleaned
    return re.sub(r"\s*#\d+$", "", cleaned).strip() or cleaned


def _customer_initials(name: str) -> str:
    """Extracts 1–2 initials from a customer's display name."""
    parts = [w[0].upper() for w in (name or "C").strip().split() if w]
    return "".join(parts[:2]) or "C"


def _avatar_color_for_name(name: str) -> str:
    """Deterministically picks one of 8 avatar colors from a hash of the customer name."""
    digest = hashlib.md5((name or "Customer").strip().lower().encode("utf-8")).hexdigest()
    return AVATAR_PALETTE[int(digest[:8], 16) % len(AVATAR_PALETTE)]


def _mask_phone_for_grid(phone: Any) -> str:
    """Masks phone numbers on result cards as '+91 90011 ••••12', or '—' when empty."""
    if phone is None:
        return "—"
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 10:
        return f"+91 {digits[:5]} ••••{digits[-2:]}"
    cleaned = str(phone).strip()
    return cleaned if cleaned else "—"


def _detect_search_mode(query: str) -> tuple[str, str]:
    """Detects search intent from input text and returns (mode_key, helper_label)."""
    q = (query or "").strip()
    if not q:
        return "name_or_city", "Searching by name or city"
    digits_only = "".join(ch for ch in q if ch.isdigit())
    if len(digits_only) == 10 and q.replace("+", "").replace(" ", "").replace("-", "").isdigit():
        return "phone", "Searching by phone"
    if "@" in q:
        return "email", "Searching by email"
    if q.isdigit() and 1 <= len(q) <= 4:
        return "id", "Searching by customer ID"
    return "name_or_city", "Searching by name or city"


def _highlight_name_match(full_name: str, query: str) -> str:
    """Highlights matching characters in full_name with an accent span."""
    q = (query or "").strip()
    if not q or "@" in q or q.isdigit():
        return full_name
    pattern = re.compile(re.escape(q), re.IGNORECASE)
    return pattern.sub(lambda m: f'<span class="cust-hl">{m.group(0)}</span>', full_name)


def _device_category_icon(category: Any) -> str:
    """Maps device categories to concise emojis."""
    c = str(category or "").strip().lower()
    if "air" in c or "ac" in c or "cool" in c:
        return "❄️"
    if "refrig" in c or "fridge" in c:
        return "🧊"
    if "wash" in c:
        return "🫧"
    if "tv" in c or "tele" in c:
        return "📺"
    if "lap" in c or "pc" in c or "comp" in c:
        return "💻"
    if "mob" in c or "phone" in c:
        return "📱"
    return "📦"


def _customer_tenure_chip(created_at: Any) -> str:
    """Formats 'Customer since Jul 2026 · 5 months' from CreatedAt."""
    if created_at is None or created_at == "" or (isinstance(created_at, float) and math.isnan(created_at)):
        return "Customer since —"
    dt_val = pd.to_datetime(created_at, errors="coerce")
    if pd.isna(dt_val):
        return "Customer since —"
    today_dt = date.today()
    months_diff = max(0, (today_dt.year - dt_val.year) * 12 + (today_dt.month - dt_val.month))
    m_label = "1 month" if months_diff == 1 else f"{months_diff} months"
    return f"Customer since {dt_val.strftime('%b %Y')} · {m_label}"


def _render_copy_button(label: str, copy_value: str, uid: str) -> None:
    """Renders a compact clipboard copy button using navigator.clipboard with safe fallback."""
    safe_val = copy_value.replace("\\", "\\\\").replace("'", "\\'").replace('"', "&quot;")
    components.html(
        f"""
        <div style="display:inline-flex;align-items:center;gap:6px;font-family:Inter,sans-serif;">
            <button id="cp_btn_{uid}" onclick="
                navigator.clipboard.writeText('{safe_val}').then(function() {{
                    document.getElementById('cp_st_{uid}').innerText = 'Copied';
                }}).catch(function() {{
                    document.getElementById('cp_fb_{uid}').style.display = 'block';
                }});
            " style="background:#2A2E3B;color:#F8FAFC;border:1px solid #3B4152;border-radius:6px;padding:2px 8px;font-size:11px;cursor:pointer;">
                {label}
            </button>
            <span id="cp_st_{uid}" style="font-size:11px;color:#22C55E;"></span>
        </div>
        <div id="cp_fb_{uid}" style="display:none;margin-top:4px;font-size:11px;color:#CBD5E1;">{safe_val}</div>
        """,
        height=34,
    )


def _record_recent_search(query: str) -> None:
    """Stores up to 5 most recent non-empty search terms in st.session_state['recent_searches']."""
    cleaned = (query or "").strip()
    if not cleaned:
        return
    rec: list[str] = [x for x in st.session_state.get("recent_searches", []) if x != cleaned]
    rec.insert(0, cleaned)
    st.session_state["recent_searches"] = rec[:5]


def _record_recent_customer(customer_id: int, name: str, city: str) -> None:
    """Stores up to 5 recently viewed customers in st.session_state['recent_customers']."""
    entries: list[dict[str, Any]] = [
        x for x in st.session_state.get("recent_customers", []) if int(x.get("id", -1)) != int(customer_id)
    ]
    entries.insert(0, {"id": int(customer_id), "name": name, "city": city})
    st.session_state["recent_customers"] = entries[:5]


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    """Checks whether ServiceRepairDB is reachable."""
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _load_all_customers_cached() -> pd.DataFrame:
    """Fetches customers for filter lists and CSV export."""
    return get_customers("")


@st.cache_data(ttl=60, show_spinner=False)
def _load_customers_summary_stats(role: str, technician_id: int | None, customer_id: int | None) -> dict[str, int]:
    """Fetches aggregate counts for Total Customers, New in Last 90 Days, Cities Covered, and Business."""
    scope_sql = ""
    params: list[Any] = []
    if role == ROLE_CUSTOMER and customer_id is not None:
        scope_sql = " WHERE [CustomerID] = ?"
        params.append(int(customer_id))
    elif role == ROLE_TECHNICIAN and technician_id is not None:
        scope_sql = """
            WHERE [CustomerID] IN (
                SELECT DISTINCT p.[CustomerID]
                FROM [dbo].[Products] p
                INNER JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
                INNER JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
                WHERE rj.[TechnicianID] = ?
            )
        """
        params.append(int(technician_id))

    df = fetch_df(
        f"""
        SELECT
            COUNT(*) AS TotalCustomers,
            SUM(CASE WHEN [CreatedAt] >= DATEADD(day, -90, GETDATE()) THEN 1 ELSE 0 END) AS NewLast90Days,
            COUNT(DISTINCT NULLIF(LTRIM(RTRIM([City])), N'')) AS CitiesCovered,
            SUM(CASE WHEN [GSTIN] IS NOT NULL AND LTRIM(RTRIM([GSTIN])) <> '' THEN 1 ELSE 0 END) AS BusinessCustomers
        FROM [dbo].[Customers]
        {scope_sql};
        """,
        params,
    )
    if df.empty:
        return {"TotalCustomers": 0, "NewLast90Days": 0, "CitiesCovered": 0, "BusinessCustomers": 0}
    row = df.iloc[0]
    return {
        "TotalCustomers": int(row.get("TotalCustomers") or 0),
        "NewLast90Days": int(row.get("NewLast90Days") or 0),
        "CitiesCovered": int(row.get("CitiesCovered") or 0),
        "BusinessCustomers": int(row.get("BusinessCustomers") or 0),
    }


@st.cache_data(ttl=60, show_spinner=False)
def _search_customers_with_counts(
    role: str,
    technician_id: int | None,
    customer_id: int | None,
    search_text: str,
    city_filter: str,
    state_filter: str,
    type_filter: str,
    sort_by: str,
    page_num: int,
    page_size: int,
) -> tuple[pd.DataFrame, int, pd.DataFrame]:
    """Queries matching customers with grouped product/request/billed counts via parameterized SQL."""
    where_clauses = ["1=1"]
    params: list[Any] = []

    if role == ROLE_CUSTOMER and customer_id is not None:
        where_clauses.append("c.[CustomerID] = ?")
        params.append(int(customer_id))
    elif role == ROLE_TECHNICIAN and technician_id is not None:
        where_clauses.append(
            """
            c.[CustomerID] IN (
                SELECT DISTINCT p2.[CustomerID]
                FROM [dbo].[Products] p2
                INNER JOIN [dbo].[ServiceRequests] sr2 ON p2.[ProductID] = sr2.[ProductID]
                INNER JOIN [dbo].[RepairJobs] rj2 ON sr2.[RequestID] = rj2.[RequestID]
                WHERE rj2.[TechnicianID] = ?
            )
            """
        )
        params.append(int(technician_id))

    q = (search_text or "").strip()
    if q:
        mode, _ = _detect_search_mode(q)
        if mode == "id":
            where_clauses.append("c.[CustomerID] = ?")
            params.append(int(q))
        else:
            pat = f"%{q}%"
            where_clauses.append(
                "(c.[FullName] LIKE ? OR c.[PhoneNumber] LIKE ? OR ISNULL(c.[Email], N'') LIKE ? OR c.[City] LIKE ?)"
            )
            params.extend([pat, pat, pat, pat])

    if city_filter != "All cities":
        where_clauses.append("c.[City] = ?")
        params.append(city_filter)

    if state_filter != "All states":
        where_clauses.append("c.[StateName] = ?")
        params.append(state_filter)

    if type_filter == "Business":
        where_clauses.append("c.[GSTIN] IS NOT NULL AND LTRIM(RTRIM(c.[GSTIN])) <> ''")
    elif type_filter == "Individual":
        where_clauses.append("(c.[GSTIN] IS NULL OR LTRIM(RTRIM(c.[GSTIN])) = '')")

    where_sql = " AND ".join(where_clauses)
    order_sql = {
        "Newest first": "c.[CustomerID] DESC",
        "Oldest first": "c.[CustomerID] ASC",
        "Name A–Z": "c.[FullName] ASC, c.[CustomerID] ASC",
        "City A–Z": "c.[City] ASC, c.[FullName] ASC",
    }.get(sort_by, "c.[CustomerID] DESC")

    cnt_df = fetch_df(f"SELECT COUNT(*) AS TotalFiltered FROM [dbo].[Customers] c WHERE {where_sql};", params)
    total_filtered = int(cnt_df.iloc[0]["TotalFiltered"]) if not cnt_df.empty else 0

    select_cols = """
        SELECT
            c.[CustomerID],
            c.[FullName],
            c.[PhoneNumber],
            c.[Email],
            c.[City],
            c.[StateName],
            c.[StreetAddress],
            c.[GSTIN],
            c.[CreatedAt],
            COUNT(DISTINCT p.[ProductID]) AS ProductCount,
            COUNT(DISTINCT sr.[RequestID]) AS RequestCount,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS BilledINR
        FROM [dbo].[Customers] c
        LEFT JOIN [dbo].[Products] p ON c.[CustomerID] = p.[CustomerID]
        LEFT JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
    """
    group_sql = """
        GROUP BY
            c.[CustomerID], c.[FullName], c.[PhoneNumber], c.[Email],
            c.[City], c.[StateName], c.[StreetAddress], c.[GSTIN], c.[CreatedAt]
    """

    all_matching_df = fetch_df(
        f"{select_cols} WHERE {where_sql} {group_sql} ORDER BY {order_sql};",
        params,
    )

    safe_page = max(1, int(page_num))
    offset_rows = (safe_page - 1) * int(page_size)
    page_df = fetch_df(
        f"{select_cols} WHERE {where_sql} {group_sql} ORDER BY {order_sql} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;",
        [*params, offset_rows, int(page_size)],
    )
    return page_df, total_filtered, all_matching_df


@st.cache_data(ttl=60, show_spinner=False)
def _get_snapshot_analytics(customer_id: int) -> dict[str, Any]:
    """Fetches KPI tiles, request status counts, 6-month spend, and recent activity for a customer."""
    kpi_df = fetch_df(
        """
        SELECT
            COUNT(DISTINCT p.[ProductID]) AS RegisteredProducts,
            COUNT(DISTINCT sr.[RequestID]) AS ServiceRequests,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS TotalBilledINR,
            ISNULL(SUM(inv.[TotalAmountINR] - inv.[PaidAmountINR]), 0) AS OutstandingINR,
            MAX(COALESCE(inv.[IssuedAt], rj.[CompletedAt], rj.[AssignedAt], sr.[RequestedAt], c.[CreatedAt])) AS LastActivityAt
        FROM [dbo].[Customers] c
        LEFT JOIN [dbo].[Products] p ON c.[CustomerID] = p.[CustomerID]
        LEFT JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE c.[CustomerID] = ?;
        """,
        (int(customer_id),),
    )

    req_df = fetch_df(
        """
        SELECT
            sr.[RequestID],
            sr.[RequestedAt],
            sr.[RequestStatus],
            rj.[JobID],
            rj.[JobStatus],
            rj.[AssignedAt],
            rj.[CompletedAt],
            t.[FullName] AS TechnicianName,
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[IssuedAt],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            inv.[PaymentStatus]
        FROM [dbo].[Products] p
        INNER JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE p.[CustomerID] = ?;
        """,
        (int(customer_id),),
    )

    spend_df = fetch_df(
        """
        SELECT
            DATEFROMPARTS(YEAR(inv.[IssuedAt]), MONTH(inv.[IssuedAt]), 1) AS BillMonth,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS MonthSpendINR
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        WHERE p.[CustomerID] = ?
          AND inv.[IssuedAt] >= DATEADD(month, -6, GETDATE())
        GROUP BY DATEFROMPARTS(YEAR(inv.[IssuedAt]), MONTH(inv.[IssuedAt]), 1)
        ORDER BY BillMonth ASC;
        """,
        (int(customer_id),),
    )

    return {
        "kpis": kpi_df.iloc[0].to_dict() if not kpi_df.empty else {},
        "activity_source": req_df,
        "spend_6m": spend_df,
    }


def _has_customer_dependencies(customer_id: int) -> bool:
    """Checks whether a customer has linked products, service requests, repair jobs, or invoices."""
    df = fetch_df(
        """
        SELECT TOP 1 1 AS HasDeps
        FROM [dbo].[Products] p
        LEFT JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE p.[CustomerID] = ?;
        """,
        (int(customer_id),),
    )
    return not df.empty


def _delete_customer_safe(customer_id: int) -> tuple[bool, str]:
    """Deletes a customer only when no linked products or service history exist."""
    if _has_customer_dependencies(customer_id):
        return False, "Cannot delete this customer because they have linked products, service requests, or invoices."
    try:
        def _del(cursor):
            cursor.execute("DELETE FROM [dbo].[Customers] WHERE [CustomerID] = ?;", (int(customer_id),))
            if cursor.rowcount == 0:
                raise ValueError("Customer record was not found.")

        execute_in_transaction(_del)
        return True, "Customer deleted."
    except Exception as exc:
        return False, f"Unable to delete customer: {exc}"


@st.dialog("Add customer")
def _open_add_customer_dialog() -> None:
    """Modal form to create a new customer with validation and duplicate checks."""
    all_cust = _load_all_customers_cached()
    existing_phones = set(all_cust["PhoneNumber"].astype(str).str.strip()) if not all_cust.empty else set()
    existing_emails = {
        str(e).strip().lower()
        for e in all_cust["Email"].dropna().tolist()
        if str(e).strip()
    } if not all_cust.empty else set()

    with st.form("dialog_add_customer_form", clear_on_submit=False):
        st.markdown("**Personal details**")
        full_name = st.text_input("Full name*", placeholder="e.g., Ananya Sharma")

        p_col1, p_col2 = st.columns([1, 4])
        with p_col1:
            st.markdown('<div style="padding-top:30px;font-weight:600;color:#CBD5E1;">+91</div>', unsafe_allow_html=True)
        with p_col2:
            mobile = st.text_input("Mobile number*", placeholder="10-digit mobile number", max_chars=10)

        email = st.text_input("Email", placeholder="e.g., ananya@example.in")

        st.markdown("**Address**")
        street_address = st.text_input("Street address", placeholder="House / flat no., street, locality")
        a_col1, a_col2 = st.columns(2)
        city = a_col1.text_input("City", placeholder="e.g., Vadodara")
        state = a_col2.selectbox("State", options=INDIAN_STATES_AND_UTS, index=INDIAN_STATES_AND_UTS.index("Gujarat"))

        st.markdown("**Business (optional)**")
        gstin = st.text_input("GSTIN", placeholder="15-character GSTIN", max_chars=15)

        b_col1, b_col2 = st.columns(2)
        save_clicked = b_col1.form_submit_button("Save customer", type="primary", use_container_width=True)
        cancel_clicked = b_col2.form_submit_button("Cancel", use_container_width=True)

    if cancel_clicked:
        st.rerun()

    if save_clicked:
        errors: list[str] = []
        clean_name = full_name.strip()
        clean_mobile = "".join(ch for ch in mobile if ch.isdigit())
        clean_email = email.strip()
        clean_addr = street_address.strip() or "Not specified"
        clean_city = city.strip() or "Vadodara"
        clean_gstin = gstin.strip().upper()

        if not clean_name:
            errors.append("Full name is required.")
        if len(clean_mobile) != 10 or clean_mobile[0] not in "6789":
            errors.append("Mobile number must be exactly 10 digits starting with 6, 7, 8, or 9.")
        elif clean_mobile in existing_phones:
            errors.append("A customer with this mobile number already exists.")

        if clean_email:
            if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
                errors.append("Enter a valid email address.")
            elif clean_email.lower() in existing_emails:
                errors.append("A customer with this email address already exists.")

        if clean_gstin and len(clean_gstin) != 15:
            errors.append("GSTIN must be exactly 15 characters.")

        if errors:
            for err in errors:
                st.error(err)
            return

        try:
            create_customer(
                full_name=clean_name,
                phone_number=clean_mobile,
                email=clean_email or None,
                city=clean_city,
                state_name=state,
                street_address=clean_addr,
                gstin=clean_gstin or None,
            )
            st.cache_data.clear()
            st.toast("Customer added")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not save customer: {exc}")


@st.dialog("Edit customer")
def _open_edit_customer_dialog(customer_id: int) -> None:
    """Modal form to edit an existing customer (and optionally delete if unreferenced)."""
    all_cust = _load_all_customers_cached()
    matched = all_cust[all_cust["CustomerID"] == int(customer_id)]
    if matched.empty:
        st.error("Customer record not found.")
        return

    row = matched.iloc[0]
    other_cust = all_cust[all_cust["CustomerID"] != int(customer_id)]
    other_phones = set(other_cust["PhoneNumber"].astype(str).str.strip()) if not other_cust.empty else set()
    other_emails = {
        str(e).strip().lower()
        for e in other_cust["Email"].dropna().tolist()
        if str(e).strip()
    } if not other_cust.empty else set()

    current_state = str(row.get("StateName") or "Gujarat")
    state_idx = INDIAN_STATES_AND_UTS.index(current_state) if current_state in INDIAN_STATES_AND_UTS else 0

    with st.form("dialog_edit_customer_form", clear_on_submit=False):
        st.text_input("Customer ID", value=f"#{int(row['CustomerID'])}", disabled=True)

        st.markdown("**Personal details**")
        full_name = st.text_input("Full name*", value=_display_customer_name(row.get("FullName")))

        p_col1, p_col2 = st.columns([1, 4])
        with p_col1:
            st.markdown('<div style="padding-top:30px;font-weight:600;color:#CBD5E1;">+91</div>', unsafe_allow_html=True)
        with p_col2:
            mobile = st.text_input(
                "Mobile number*",
                value="".join(ch for ch in str(row.get("PhoneNumber") or "") if ch.isdigit())[-10:],
                max_chars=10,
            )

        email = st.text_input("Email", value=_clean_text(row.get("Email")).replace("—", ""))

        st.markdown("**Address**")
        street_address = st.text_input("Street address", value=_clean_text(row.get("StreetAddress")).replace("—", ""))
        a_col1, a_col2 = st.columns(2)
        city = a_col1.text_input("City", value=str(row.get("City") or ""))
        state = a_col2.selectbox("State", options=INDIAN_STATES_AND_UTS, index=state_idx)

        st.markdown("**Business (optional)**")
        gstin = st.text_input("GSTIN", value=_clean_text(row.get("GSTIN")).replace("—", ""), max_chars=15)

        b_col1, b_col2 = st.columns(2)
        save_changes = b_col1.form_submit_button("Save changes", type="primary", use_container_width=True)
        cancel_edit = b_col2.form_submit_button("Cancel", use_container_width=True)

    if cancel_edit:
        st.session_state.pop("confirm_delete_cust_id", None)
        st.rerun()

    if save_changes:
        errors: list[str] = []
        clean_name = full_name.strip()
        clean_mobile = "".join(ch for ch in mobile if ch.isdigit())
        clean_email = email.strip()
        clean_addr = street_address.strip() or "Not specified"
        clean_city = city.strip() or "Vadodara"
        clean_gstin = gstin.strip().upper()

        if not clean_name:
            errors.append("Full name is required.")
        if len(clean_mobile) != 10 or clean_mobile[0] not in "6789":
            errors.append("Mobile number must be exactly 10 digits starting with 6, 7, 8, or 9.")
        elif clean_mobile in other_phones:
            errors.append("Another customer already uses this mobile number.")

        if clean_email:
            if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
                errors.append("Enter a valid email address.")
            elif clean_email.lower() in other_emails:
                errors.append("Another customer already uses this email address.")

        if clean_gstin and len(clean_gstin) != 15:
            errors.append("GSTIN must be exactly 15 characters.")

        if errors:
            for err in errors:
                st.error(err)
            return

        try:
            update_customer(
                customer_id=int(customer_id),
                full_name=clean_name,
                phone_number=clean_mobile,
                email=clean_email or None,
                city=clean_city,
                state_name=state,
                street_address=clean_addr,
                gstin=clean_gstin or None,
            )
            st.cache_data.clear()
            st.toast("Customer updated")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not update customer: {exc}")

    st.divider()
    confirm_key = "confirm_delete_cust_id"
    if st.session_state.get(confirm_key) != int(customer_id):
        if st.button("Delete customer", key=f"del_init_{customer_id}"):
            st.session_state[confirm_key] = int(customer_id)
            st.rerun()
    else:
        st.warning("Are you sure you want to permanently delete this customer?")
        c_yes, c_no = st.columns(2)
        if c_yes.button("Confirm delete", type="primary", key=f"del_confirm_{customer_id}"):
            ok, msg = _delete_customer_safe(int(customer_id))
            st.session_state.pop(confirm_key, None)
            if ok:
                st.cache_data.clear()
                st.toast(msg)
                st.rerun()
            else:
                st.error(msg)
        if c_no.button("Keep customer", key=f"del_cancel_{customer_id}"):
            st.session_state.pop(confirm_key, None)
            st.rerun()


def _render_full_customer_profile(customer_id: int, role: str) -> None:
    """Renders the detailed linked-records profile view when 'View full profile' is clicked."""
    all_cust = _load_all_customers_cached()
    matched = all_cust[all_cust["CustomerID"] == int(customer_id)]
    if matched.empty:
        st.session_state.pop("selected_customer_id", None)
        st.warning("Customer record was not found.")
        return

    row = matched.iloc[0]
    disp_name = _display_customer_name(row.get("FullName"))
    if st.button("← Back to snapshot", key="back_to_snap_from_full"):
        st.session_state.pop("selected_customer_id", None)
        st.session_state["snapshot_customer_id"] = int(customer_id)
        st.rerun()

    st.markdown(f"## {disp_name} (Customer #{int(customer_id)})")
    st.caption(
        f"Phone: {format_phone(row.get('PhoneNumber'))} · Email: {_clean_text(row.get('Email'))} · "
        f"Address: {_clean_text(row.get('StreetAddress'))}, {_clean_text(row.get('City'))}, {_clean_text(row.get('StateName'))}"
    )

    if role == ROLE_ADMIN:
        if st.button("Edit customer", key="full_prof_edit_btn"):
            _open_edit_customer_dialog(int(customer_id))

    t1, t2, t3 = st.tabs(["Products", "Service Requests & Repairs", "Invoices & Spare Parts"])
    with t1:
        pdf = get_customer_products_detail(int(customer_id))
        if pdf.empty:
            st.info("No products registered yet")
        else:
            st.dataframe(pdf, use_container_width=True, hide_index=True)
    with t2:
        rdf = get_customer_repair_history(int(customer_id))
        if rdf.empty:
            st.info("No service requests or repairs recorded yet")
        else:
            st.dataframe(rdf, use_container_width=True, hide_index=True)
    with t3:
        idf = get_customer_invoices_and_parts(int(customer_id))
        if idf.empty:
            st.info("No invoices recorded yet")
        else:
            st.dataframe(idf, use_container_width=True, hide_index=True)


def _render_customer_snapshot(
    cust_row: dict[str, Any],
    role: str,
    search_query: str,
) -> None:
    """Renders the single-match Customer Snapshot card with stats, charts, devices, and timeline."""
    cid = int(cust_row["CustomerID"])
    disp_name = _display_customer_name(cust_row.get("FullName"))
    av_color = _avatar_color_for_name(disp_name)
    initials = _customer_initials(disp_name)

    mode, mode_label = _detect_search_mode(search_query)
    matched_badge = f"Matched on {mode}" if (search_query or "").strip() else mode_label

    gstin_clean = _clean_text(cust_row.get("GSTIN"))
    is_business = gstin_clean != "—"
    type_html = badge("🏢 Business", "info") if is_business else badge("👤 Individual", "neutral")
    tenure_html = f'<span class="cust-recent-chip">{_customer_tenure_chip(cust_row.get("CreatedAt"))}</span>'

    _record_recent_customer(cid, disp_name, _clean_text(cust_row.get("City")))

    with st.spinner("Loading customer snapshot..."):
        try:
            snap = _get_snapshot_analytics(cid)
            prod_df = get_customer_products_detail(cid)
            rep_df = get_customer_repair_history(cid)
        except Exception as exc:
            st.error(f"Could not load customer snapshot details: {exc}")
            return

    kpis = snap.get("kpis") or {}
    act_df: pd.DataFrame = snap.get("activity_source", pd.DataFrame())
    spend_df: pd.DataFrame = snap.get("spend_6m", pd.DataFrame())

    st.markdown('<div class="cust-snapshot-card cust-res-gap">', unsafe_allow_html=True)

    h_left, h_right = st.columns([2.6, 1.4], vertical_alignment="center")
    with h_left:
        st.markdown(
            f"""
            <div style="display:flex;align-items:center;gap:16px;">
                <div class="cust-avatar-72" style="background:{av_color};">{initials}</div>
                <div>
                    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                        <span style="font-size:24px;font-weight:600;color:#F8FAFC;">{disp_name}</span>
                        <span style="font-size:13px;color:#94A3B8;font-weight:600;">Customer #{cid}</span>
                        {badge(matched_badge, "info")}
                    </div>
                    <div class="cust-chip-row">
                        {type_html}
                        {tenure_html}
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with h_right:
        if st.button("View full profile", key=f"snap_full_prof_{cid}", type="primary", use_container_width=True):
            st.session_state["selected_customer_id"] = cid
            st.rerun()
        if role == ROLE_ADMIN:
            a1, a2 = st.columns(2)
            if a1.button("New service request", key=f"snap_new_sr_{cid}", use_container_width=True):
                st.session_state["preselected_customer_id"] = cid
                try:
                    st.switch_page("service-requests")
                except Exception:
                    st.rerun()
            if a2.button("Edit", key=f"snap_edit_{cid}", use_container_width=True):
                _open_edit_customer_dialog(cid)

    city_s = _clean_text(cust_row.get("City"))
    state_s = _clean_text(cust_row.get("StateName"))
    if role == ROLE_ADMIN:
        phone_s = format_phone(cust_row.get("PhoneNumber"))
        email_s = _clean_text(cust_row.get("Email"))
        gst_chip = f'<span class="cust-contact-pill">🧾 {gstin_clean}</span>' if is_business else ""
        st.markdown(
            f"""
            <div class="cust-chip-row" style="margin-top:14px;">
                <span class="cust-contact-pill">📞 {phone_s}</span>
                <span class="cust-contact-pill">✉️ {email_s}</span>
                <span class="cust-contact-pill">📍 {city_s}, {state_s}</span>
                {gst_chip}
            </div>
            """,
            unsafe_allow_html=True,
        )
        if phone_s != "—":
            _render_copy_button("Copy phone", phone_s, f"ph_{cid}")
        if email_s != "—":
            _render_copy_button("Copy email", email_s, f"em_{cid}")
    elif role == ROLE_CUSTOMER:
        phone_s = format_phone(cust_row.get("PhoneNumber"))
        email_s = _clean_text(cust_row.get("Email"))
        st.markdown(
            f"""
            <div class="cust-chip-row" style="margin-top:14px;">
                <span class="cust-contact-pill">📞 {phone_s}</span>
                <span class="cust-contact-pill">✉️ {email_s}</span>
                <span class="cust-contact-pill">📍 {city_s}, {state_s}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="cust-chip-row" style="margin-top:14px;"><span class="cust-contact-pill">📍 {city_s}, {state_s}</span></div>',
            unsafe_allow_html=True,
        )

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    m_prod = int(kpis.get("RegisteredProducts") or 0)
    m_req = int(kpis.get("ServiceRequests") or 0)
    t1, t2, t3, t4 = st.columns(4, gap="small")
    t1.markdown(
        f'<div class="cust-mini-stat"><div class="cust-mini-icon">📦</div><div><div style="font-size:11.5px;color:#94A3B8;">Products</div><div style="font-size:18px;font-weight:700;color:#F8FAFC;">{m_prod:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    t2.markdown(
        f'<div class="cust-mini-stat"><div class="cust-mini-icon">📝</div><div><div style="font-size:11.5px;color:#94A3B8;">Service Requests</div><div style="font-size:18px;font-weight:700;color:#F8FAFC;">{m_req:,}</div></div></div>',
        unsafe_allow_html=True,
    )

    if role == ROLE_ADMIN:
        billed_val = float(kpis.get("TotalBilledINR") or 0.0)
        out_val = float(kpis.get("OutstandingINR") or 0.0)
        out_disp = format_inr(out_val, 0) if out_val > 0 else "All settled"
        out_col = "#EF4444" if out_val > 0 else "#22C55E"
        t3.markdown(
            f'<div class="cust-mini-stat"><div class="cust-mini-icon">💰</div><div><div style="font-size:11.5px;color:#94A3B8;">Total Billed</div><div style="font-size:18px;font-weight:700;color:#F8FAFC;">{format_inr(billed_val, 0)}</div></div></div>',
            unsafe_allow_html=True,
        )
        t4.markdown(
            f'<div class="cust-mini-stat"><div class="cust-mini-icon">💳</div><div><div style="font-size:11.5px;color:#94A3B8;">Outstanding</div><div style="font-size:18px;font-weight:700;color:{out_col};">{out_disp}</div></div></div>',
            unsafe_allow_html=True,
        )
    else:
        last_act_s = format_date_dd_mmm_yyyy(kpis.get("LastActivityAt"))
        t3.markdown(
            f'<div class="cust-mini-stat"><div class="cust-mini-icon">🕒</div><div><div style="font-size:11.5px;color:#94A3B8;">Last Activity</div><div style="font-size:16px;font-weight:700;color:#F8FAFC;">{last_act_s}</div></div></div>',
            unsafe_allow_html=True,
        )
        t4.markdown(
            f'<div class="cust-mini-stat"><div class="cust-mini-icon">📍</div><div><div style="font-size:11.5px;color:#94A3B8;">City</div><div style="font-size:16px;font-weight:700;color:#F8FAFC;">{city_s}</div></div></div>',
            unsafe_allow_html=True,
        )

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    v1, v2, v3 = st.columns(3, gap="medium")

    with v1:
        with st.container(border=True):
            st.markdown("**Request status**")
            open_c = inprog_c = comp_c = 0
            if not rep_df.empty:
                for _, rr in rep_df.iterrows():
                    st_txt = str(rr.get("JobStatus") or rr.get("RequestStatus") or "").strip().lower()
                    if "complet" in st_txt or "resolv" in st_txt:
                        comp_c += 1
                    elif "progress" in st_txt or "diagnos" in st_txt or "repair" in st_txt or "assign" in st_txt:
                        inprog_c += 1
                    else:
                        open_c += 1
            tot_r = open_c + inprog_c + comp_c
            if tot_r > 0:
                d_df = pd.DataFrame(
                    [
                        {"Stage": "Open", "Cnt": open_c, "Col": "#F59E0B"},
                        {"Stage": "In Progress", "Cnt": inprog_c, "Col": "#3B82F6"},
                        {"Stage": "Completed", "Cnt": comp_c, "Col": "#22C55E"},
                    ]
                )
                fig_d = px.pie(
                    d_df,
                    names="Stage",
                    values="Cnt",
                    hole=0.65,
                    color="Stage",
                    color_discrete_map={"Open": "#F59E0B", "In Progress": "#3B82F6", "Completed": "#22C55E"},
                )
                fig_d.update_traces(textinfo="none", marker=dict(line=dict(color="#1A1D27", width=2)))
                fig_d.update_layout(
                    height=160,
                    margin=dict(t=4, b=4, l=4, r=4),
                    showlegend=False,
                    paper_bgcolor="rgba(0,0,0,0)",
                    annotations=[
                        dict(
                            text=f"<b>{tot_r}</b>",
                            x=0.5,
                            y=0.5,
                            font=dict(size=16, color="#F8FAFC"),
                            showarrow=False,
                        )
                    ],
                )
                st.plotly_chart(fig_d, use_container_width=True, config=PLOTLY_CONFIG)
                st.caption(f"Open: {open_c} · In Progress: {inprog_c} · Completed: {comp_c}")
            else:
                st.caption("No requests yet")

    with v2:
        with st.container(border=True):
            if role == ROLE_ADMIN:
                st.markdown("**Spend over time**")
                latest_spend = float(spend_df.iloc[-1]["MonthSpendINR"]) if not spend_df.empty else 0.0
                st.markdown(f"<div style='font-size:18px;font-weight:700;color:#F8FAFC;'>{format_inr(latest_spend, 0)}</div>", unsafe_allow_html=True)
                if not spend_df.empty:
                    sp_c = spend_df.copy()
                    sp_c["MonthSpendINR"] = pd.to_numeric(sp_c["MonthSpendINR"], errors="coerce").fillna(0.0)
                    sp_c["Mlbl"] = pd.to_datetime(sp_c["BillMonth"]).dt.strftime("%b %Y")
                    fig_sp = px.area(sp_c, x="Mlbl", y="MonthSpendINR")
                    fig_sp.update_traces(line=dict(color="#4F8CFF", width=2), fillcolor="rgba(79,140,255,0.16)")
                    fig_sp.update_layout(
                        height=115,
                        margin=dict(t=4, b=4, l=0, r=0),
                        showlegend=False,
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis=dict(visible=False),
                        yaxis=dict(visible=False),
                    )
                    st.plotly_chart(fig_sp, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.caption("No billing in last 6 months")
            else:
                st.markdown("**Products by category**")
                if not prod_df.empty and "DeviceCategory" in prod_df.columns:
                    pc_df = prod_df["DeviceCategory"].fillna("Other").value_counts().reset_index()
                    pc_df.columns = ["Category", "Count"]
                    fig_pc = px.bar(pc_df, x="Count", y="Category", orientation="h")
                    fig_pc.update_traces(marker_color="#4F8CFF")
                    fig_pc.update_layout(
                        height=155,
                        margin=dict(t=4, b=4, l=4, r=8),
                        showlegend=False,
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        yaxis=dict(title=None),
                    )
                    st.plotly_chart(fig_pc, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.caption("No products registered")

    with v3:
        with st.container(border=True):
            st.markdown("**Warranty overview**")
            act_w = exp_30_w = exp_w = 0
            today_d = date.today()
            if not prod_df.empty and "WarrantyExpiryDate" in prod_df.columns:
                for _, pr in prod_df.iterrows():
                    w_raw = pr.get("WarrantyExpiryDate")
                    if pd.notna(w_raw) and str(w_raw).strip():
                        rem_days = (pd.to_datetime(w_raw).date() - today_d).days
                        if rem_days < 0:
                            exp_w += 1
                        elif rem_days <= 30:
                            exp_30_w += 1
                        else:
                            act_w += 1
            tot_w = max(1, act_w + exp_30_w + exp_w)
            st.markdown(
                f"""
                <div style="width:100%;height:14px;border-radius:999px;overflow:hidden;display:flex;background:#222634;margin:14px 0 12px 0;">
                    <div style="width:{act_w / tot_w * 100:.1f}%;background:#22C55E;"></div>
                    <div style="width:{exp_30_w / tot_w * 100:.1f}%;background:#F59E0B;"></div>
                    <div style="width:{exp_w / tot_w * 100:.1f}%;background:#EF4444;"></div>
                </div>
                <div style="font-size:12px;color:#CBD5E1;line-height:1.6;">
                    🟢 Active: <strong>{act_w}</strong> · 🟡 ≤30d: <strong>{exp_30_w}</strong> · 🔴 Expired: <strong>{exp_w}</strong>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    st.markdown("**Registered devices**")
    if prod_df.empty:
        st.info("No devices registered yet")
        if role == ROLE_ADMIN:
            if st.button("Register product", key=f"snap_reg_prod_{cid}"):
                try:
                    st.switch_page("products")
                except Exception:
                    st.rerun()
    else:
        today_d = date.today()
        dev_cols = st.columns(min(4, max(1, len(prod_df))), gap="small")
        for idx, (_, pr) in enumerate(prod_df.iterrows()):
            col_target = dev_cols[idx % len(dev_cols)]
            b_m = f"{_clean_text(pr.get('BrandName'))} {_clean_text(pr.get('ModelName'))}".strip()
            ico = _device_category_icon(pr.get("DeviceCategory"))
            w_raw = pr.get("WarrantyExpiryDate")
            w_bar_col = "#94A3B8"
            w_pct = 30.0
            w_txt = "—"
            if pd.notna(w_raw) and str(w_raw).strip():
                d_left = (pd.to_datetime(w_raw).date() - today_d).days
                if d_left < 0:
                    w_bar_col = "#EF4444"
                    w_pct = 100.0
                    w_txt = "Expired"
                elif d_left <= 30:
                    w_bar_col = "#F59E0B"
                    w_pct = 45.0
                    w_txt = f"{d_left} days left"
                else:
                    w_bar_col = "#22C55E"
                    w_pct = min(100.0, max(20.0, (d_left / 365.0) * 100.0))
                    w_txt = f"{d_left} days left"

            with col_target:
                st.markdown(
                    f"""
                    <div class="cust-dev-chip" style="margin-bottom:6px;">
                        <div style="font-size:13px;font-weight:600;color:#F8FAFC;">{ico} {b_m}</div>
                        <div style="width:100%;height:4px;border-radius:999px;background:#1A1D27;margin:6px 0 4px 0;overflow:hidden;">
                            <div style="width:{w_pct:.0f}%;height:100%;background:{w_bar_col};"></div>
                        </div>
                        <div style="font-size:11.5px;color:#94A3B8;">{w_txt}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    st.markdown("**Recent activity**")
    events: list[tuple[pd.Timestamp, str, str, str]] = []
    if not act_df.empty:
        for _, er in act_df.iterrows():
            if pd.notna(er.get("RequestedAt")) and pd.notna(er.get("RequestID")):
                ts = pd.to_datetime(er["RequestedAt"])
                events.append((ts, "#F59E0B", f"Service request #{int(er['RequestID'])} raised", format_date_dd_mmm_yyyy(ts)))
            if pd.notna(er.get("CompletedAt")) and pd.notna(er.get("JobID")):
                ts = pd.to_datetime(er["CompletedAt"])
                tech_n = _display_customer_name(er.get("TechnicianName"))
                events.append((ts, "#22C55E", f"Repair job completed by {tech_n}", format_date_dd_mmm_yyyy(ts)))
            if pd.notna(er.get("IssuedAt")) and er.get("InvoiceNumber"):
                ts = pd.to_datetime(er["IssuedAt"])
                amt_s = format_inr(er.get("TotalAmountINR"), 2)
                st_s = str(er.get("PaymentStatus") or "Unpaid")
                events.append((ts, "#4F8CFF", f"Invoice {er['InvoiceNumber']} issued · {amt_s} · {st_s}", format_date_dd_mmm_yyyy(ts)))

    events.sort(key=lambda x: x[0], reverse=True)
    top5_events = events[:5]
    if not top5_events:
        st.info("No activity yet")
    else:
        for dot_c, summary_txt, dt_txt in [(e[1], e[2], e[3]) for e in top5_events]:
            st.markdown(
                f"""
                <div class="cust-tl-item">
                    <span class="cust-tl-dot" style="background:{dot_c};"></span>
                    <div style="flex:1;color:#E2E8F0;">{summary_txt}</div>
                    <div style="font-size:12px;color:#94A3B8;">{dt_txt}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("</div>", unsafe_allow_html=True)


def _render_result_card_grid(
    page_df: pd.DataFrame,
    all_matching_df: pd.DataFrame,
    total_filtered: int,
    current_page: int,
    page_size: int,
    role: str,
    search_query: str,
) -> None:
    """Renders the 4-column card grid (or compact table view) for 2+ customer matches."""
    s_idx = (current_page - 1) * page_size + 1
    e_idx = min(s_idx + len(page_df) - 1, total_filtered)

    top_l, top_r = st.columns([1.8, 1.4], vertical_alignment="center")
    with top_l:
        st.markdown(f"**Showing {s_idx}–{e_idx} of {total_filtered:,} customers**")
    with top_r:
        if not all_matching_df.empty and "City" in all_matching_df.columns:
            city_counts = all_matching_df["City"].fillna("—").astype(str).value_counts()
            top5 = city_counts.head(5)
            other_cnt = int(city_counts.iloc[5:].sum()) if len(city_counts) > 5 else 0
            tot_c = max(1, int(city_counts.sum()))
            segs_html = []
            for idx_c, (c_nm, c_v) in enumerate(top5.items()):
                w_pct = int(c_v) / tot_c * 100.0
                col_hex = AVATAR_PALETTE[idx_c % len(AVATAR_PALETTE)]
                segs_html.append(
                    f'<div title="{c_nm}: {int(c_v)}" style="width:{w_pct:.1f}%;background:{col_hex};height:100%;"></div>'
                )
            if other_cnt > 0:
                segs_html.append(
                    f'<div title="Others: {other_cnt}" style="width:{other_cnt / tot_c * 100.0:.1f}%;background:#64748B;height:100%;"></div>'
                )
            st.markdown(
                f'<div style="font-size:11.5px;color:#94A3B8;margin-bottom:4px;">Results by city</div>'
                f'<div style="width:100%;height:8px;border-radius:999px;overflow:hidden;display:flex;background:#222634;">{"".join(segs_html)}</div>',
                unsafe_allow_html=True,
            )

    view_mode = str(st.session_state.get("cust_results_view", "Cards"))
    picked_mode = st.segmented_control(
        "Results layout",
        options=["Cards", "Table"],
        default=view_mode if view_mode in ("Cards", "Table") else "Cards",
        label_visibility="collapsed",
    )
    if picked_mode and picked_mode != view_mode:
        st.session_state["cust_results_view"] = picked_mode
        st.session_state["cust_page"] = 1
        st.rerun()

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    if st.session_state.get("cust_results_view", "Cards") == "Table":
        tbl_rows = []
        for _, r in page_df.iterrows():
            gst_s = _clean_text(r.get("GSTIN"))
            tbl_rows.append(
                {
                    "ID": f"#{int(r['CustomerID'])}",
                    "Name": _display_customer_name(r.get("FullName")),
                    "City": _clean_text(r.get("City")),
                    "State": _clean_text(r.get("StateName")),
                    "Type": "🏢 Business" if gst_s != "—" else "👤 Individual",
                    "Joined": format_date_dd_mmm_yyyy(r.get("CreatedAt")),
                }
            )
        t_df = pd.DataFrame(tbl_rows)
        st.dataframe(t_df, use_container_width=True, hide_index=True, height=len(t_df) * 38 + 42)
    else:
        rows_list = page_df.to_dict("records")
        mode, _ = _detect_search_mode(search_query)
        for r_start in range(0, len(rows_list), 4):
            g_cols = st.columns(4, gap="medium")
            for idx, col in enumerate(g_cols):
                if r_start + idx >= len(rows_list):
                    continue
                cr = rows_list[r_start + idx]
                cid = int(cr["CustomerID"])
                disp_n = _display_customer_name(cr.get("FullName"))
                hl_name = _highlight_name_match(disp_n, search_query)
                av_col = _avatar_color_for_name(disp_n)
                ini = _customer_initials(disp_n)
                city_s = _clean_text(cr.get("City"))
                state_s = _clean_text(cr.get("StateName"))
                gst_s = _clean_text(cr.get("GSTIN"))
                t_badge = badge("🏢 Business", "info") if gst_s != "—" else badge("👤 Individual", "neutral")

                match_tag = ""
                if (search_query or "").strip() and mode in ("phone", "email"):
                    match_tag = f'<div style="margin-top:4px;">{badge(f"Matched on {mode}", "info")}</div>'

                phone_line = ""
                if role in (ROLE_ADMIN, ROLE_CUSTOMER):
                    phone_line = f'<div style="font-size:12px;color:#CBD5E1;margin-top:6px;">📞 {_mask_phone_for_grid(cr.get("PhoneNumber"))}</div>'

                p_cnt = int(cr.get("ProductCount") or 0)
                q_cnt = int(cr.get("RequestCount") or 0)
                billed_part = f" · <strong>{format_inr(cr.get('BilledINR') or 0, 0)}</strong>" if role == ROLE_ADMIN else ""
                joined_s = format_date_dd_mmm_yyyy(cr.get("CreatedAt"))

                with col:
                    st.markdown(
                        f"""
                        <div class="cust-grid-card">
                            <div style="display:flex;align-items:center;gap:10px;">
                                <div class="cust-avatar-40" style="background:{av_col};">{ini}</div>
                                <div style="min-width:0;">
                                    <div style="font-size:14.5px;font-weight:600;color:#F8FAFC;">{hl_name}</div>
                                    <div style="font-size:12px;color:#94A3B8;">Customer #{cid}</div>
                                </div>
                            </div>
                            {match_tag}
                            <div style="font-size:12px;color:#CBD5E1;margin-top:8px;">📍 {city_s}, {state_s}</div>
                            <div style="margin-top:6px;">{t_badge}</div>
                            {phone_line}
                            <div style="font-size:12px;color:#94A3B8;margin-top:8px;">{p_cnt} products · {q_cnt} requests{billed_part}</div>
                            <div style="font-size:11.5px;color:#64748B;margin-top:4px;">Joined {joined_s}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button("View", key=f"grid_view_cust_{cid}", use_container_width=True):
                        st.session_state["snapshot_customer_id"] = cid
                        st.rerun()

    total_pages = max(1, math.ceil(total_filtered / page_size))
    if total_pages > 1:
        pg1, pg2, pg3, pg4 = st.columns([1, 2, 1, 1.2], vertical_alignment="center")
        if pg1.button("Previous", disabled=(current_page <= 1), key="cust_grid_prev", use_container_width=True):
            st.session_state["cust_page"] = current_page - 1
            st.rerun()
        pg2.markdown(
            f"<div style='text-align:center;font-size:13px;color:#CBD5E1;'>Page <strong>{current_page}</strong> of <strong>{total_pages}</strong></div>",
            unsafe_allow_html=True,
        )
        if pg3.button("Next", disabled=(current_page >= total_pages), key="cust_grid_next", use_container_width=True):
            st.session_state["cust_page"] = current_page + 1
            st.rerun()
        sz_opts = [12, 24, 48]
        picked_sz = pg4.selectbox(
            "Cards per page",
            options=sz_opts,
            index=sz_opts.index(page_size) if page_size in sz_opts else 0,
            label_visibility="collapsed",
            key="cust_grid_page_size",
        )
        if int(picked_sz) != page_size:
            st.session_state["cust_page_size"] = int(picked_sz)
            st.session_state["cust_page"] = 1
            st.rerun()


def _render_empty_state(search_query: str, on_clear_all: Any) -> None:
    """Renders a friendly empty state when 0 customers match."""
    rec_searches: list[str] = list(st.session_state.get("recent_searches", []))
    suggestions = [s for s in rec_searches if s.lower() != (search_query or "").strip().lower()][:2]

    st.markdown(
        f"""
        <div class="cust-empty-box cust-res-gap">
            <div style="font-size:26px;margin-bottom:6px;">🔍</div>
            <div style="font-size:16px;font-weight:600;color:#F8FAFC;">No customers match '{search_query.strip() or 'your filters'}'</div>
            <div style="font-size:13px;color:#94A3B8;margin-top:4px;">Try fewer digits or a name</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if suggestions:
        s_cols = st.columns(len(suggestions))
        for idx, sug in enumerate(suggestions):
            if s_cols[idx].button(f"Try '{sug}'", key=f"empty_sug_{idx}"):
                st.session_state["cust_q_input"] = sug
                st.session_state["cust_table_visible"] = True
                st.session_state["cust_page"] = 1
                st.rerun()

    if st.button("Clear all", key="empty_clear_all_btn"):
        on_clear_all()
        st.rerun()


def _clear_all_filters() -> None:
    """Resets all search inputs, filters, sort, and pagination state."""
    st.session_state["cust_q_input"] = ""
    st.session_state["cust_city_sel"] = "All cities"
    st.session_state["cust_state_sel"] = "All states"
    st.session_state["cust_type_sel"] = "All"
    st.session_state["cust_sort_sel"] = "Newest first"
    st.session_state["cust_page"] = 1
    st.session_state["cust_table_visible"] = False
    st.session_state.pop("snapshot_customer_id", None)


def render() -> None:
    """Main entry point for the Customers page across Admin, Customer, and Technician roles."""
    _inject_customers_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Customers", db_connected=db_ok, checkpoint="S28_Customer_Management.png")

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please verify your SQL Server connection.")
        return

    user = get_current_user() or {}
    role = str(user.get("role", ROLE_CUSTOMER))
    tech_id = int(user["technician_id"]) if user.get("technician_id") is not None else None
    logged_cust_id = int(user["customer_id"]) if user.get("customer_id") is not None else None

    st.session_state.setdefault("recent_searches", [])
    st.session_state.setdefault("recent_customers", [])
    st.session_state.setdefault("cust_table_visible", False)
    st.session_state.setdefault("cust_page", 1)

    # Customer accounts directly view their own snapshot (or full profile if opened)
    if role == ROLE_CUSTOMER and logged_cust_id is not None:
        if st.session_state.get("selected_customer_id") is not None:
            _render_full_customer_profile(int(st.session_state["selected_customer_id"]), role=ROLE_CUSTOMER)
            return
        all_c = _load_all_customers_cached()
        mine = all_c[all_c["CustomerID"] == logged_cust_id]
        if not mine.empty:
            _render_customer_snapshot(mine.iloc[0].to_dict(), role=ROLE_CUSTOMER, search_query="")
        else:
            st.info("No customer profile found for your account.")
        return

    if st.session_state.get("selected_customer_id") is not None:
        _render_full_customer_profile(int(st.session_state["selected_customer_id"]), role=role)
        return

    with st.spinner("Loading customer summary..."):
        try:
            all_cust_df = _load_all_customers_cached()
            stats = _load_customers_summary_stats(role, tech_id, logged_cust_id)
        except Exception as exc:
            st.error(f"Could not load customer summary: {exc}")
            return

    # 1. Header
    h_left, h_right = st.columns([2.2, 1.1], vertical_alignment="center")
    with h_left:
        st.markdown(
            '<h1 style="font-size:28px;font-weight:600;color:#F8FAFC;margin:0;letter-spacing:-0.02em;">Customers</h1>'
            '<p style="font-size:13.5px;color:#94A3B8;margin:4px 0 0 0;">Manage customer profiles, registered products and service history</p>',
            unsafe_allow_html=True,
        )

    # 2. Summary Strip
    s1, s2, s3, s4 = st.columns(4)
    s1.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">👥</div><div><div class="rd-stat-label">Total Customers</div><div class="rd-stat-value">{stats["TotalCustomers"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    s2.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🆕</div><div><div class="rd-stat-label">New in Last 90 Days</div><div class="rd-stat-value">{stats["NewLast90Days"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    s3.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🏙️</div><div><div class="rd-stat-label">Cities Covered</div><div class="rd-stat-value">{stats["CitiesCovered"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    s4.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🏢</div><div><div class="rd-stat-label">Business Customers</div><div class="rd-stat-value">{stats["BusinessCustomers"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    # 3. Search Bar & Filters
    city_opts = ["All cities"] + sorted(all_cust_df["City"].dropna().astype(str).str.strip().unique().tolist()) if not all_cust_df.empty else ["All cities"]
    state_opts = ["All states"] + sorted(all_cust_df["StateName"].dropna().astype(str).str.strip().unique().tolist()) if not all_cust_df.empty else ["All states"]

    search_q = st.text_input(
        "Search customers",
        placeholder="🔍 Search by name, phone, email or city",
        key="cust_q_input",
        help="Search by 10-digit phone, email, 1–4 digit customer ID, or name/city.",
    )
    _, mode_hint = _detect_search_mode(search_q)
    st.caption(mode_hint)

    rec_searches: list[str] = list(st.session_state.get("recent_searches", []))
    if rec_searches:
        st.caption("Recent searches:")
        rs_cols = st.columns(min(5, len(rec_searches)))
        for idx, term in enumerate(rec_searches[:5]):
            if rs_cols[idx].button(term, key=f"rec_search_chip_{idx}"):
                st.session_state["cust_q_input"] = term
                st.session_state["cust_table_visible"] = True
                st.session_state["cust_page"] = 1
                st.session_state.pop("snapshot_customer_id", None)
                st.rerun()

    f1, f2, f3, f4 = st.columns(4)
    city_val = f1.selectbox("City", options=city_opts, key="cust_city_sel", help="Filter by city.")
    state_val = f2.selectbox("State", options=state_opts, key="cust_state_sel", help="Filter by state.")
    type_val = f3.selectbox("Customer type", options=["All", "Business", "Individual"], key="cust_type_sel", help="Filter by Business or Individual.")
    sort_val = f4.selectbox("Sort by", options=["Newest first", "Oldest first", "Name A–Z", "City A–Z"], key="cust_sort_sel", help="Sort matching customers.")

    has_any_criteria = bool(
        search_q.strip()
        or city_val != "All cities"
        or state_val != "All states"
        or type_val != "All"
    )
    if has_any_criteria:
        st.session_state["cust_table_visible"] = True
        if search_q.strip():
            _record_recent_search(search_q.strip())

    # Recently viewed strip (last 5 opened in this session, hidden if empty)
    recent_custs: list[dict[str, Any]] = list(st.session_state.get("recent_customers", []))
    if recent_custs:
        st.markdown('<div style="font-size:12px;color:#94A3B8;margin-top:10px;margin-bottom:4px;">Recently viewed</div>', unsafe_allow_html=True)
        rv_cols = st.columns(min(5, len(recent_custs)))
        for idx, rc in enumerate(recent_custs[:5]):
            r_id = int(rc["id"])
            r_nm = str(rc["name"])
            r_ct = str(rc["city"])
            if rv_cols[idx].button(f"{_customer_initials(r_nm)} · {r_nm} ({r_ct})", key=f"rv_btn_{r_id}_{idx}"):
                st.session_state["snapshot_customer_id"] = r_id
                st.session_state["cust_table_visible"] = True
                st.rerun()

    table_visible = bool(st.session_state.get("cust_table_visible", False))
    page_size = int(st.session_state.get("cust_page_size", 12))
    current_page = int(st.session_state.get("cust_page", 1))

    page_df = pd.DataFrame()
    total_filtered = 0
    all_matching_df = pd.DataFrame()

    if table_visible:
        with st.spinner("Searching customers..."):
            try:
                page_df, total_filtered, all_matching_df = _search_customers_with_counts(
                    role=role,
                    technician_id=tech_id,
                    customer_id=logged_cust_id,
                    search_text=search_q,
                    city_filter=city_val,
                    state_filter=state_val,
                    type_filter=type_val,
                    sort_by=sort_val,
                    page_num=current_page,
                    page_size=page_size,
                )
            except Exception as exc:
                st.error(f"Could not search customers: {exc}")
                return

    with h_right:
        if role == ROLE_ADMIN:
            b_add, b_exp = st.columns(2)
            if b_add.button("+ Add Customer", type="primary", use_container_width=True, key="header_add_cust_btn"):
                _open_add_customer_dialog()
            export_df = all_matching_df if table_visible else all_cust_df
            b_exp.download_button(
                label="Export CSV",
                data=export_df.to_csv(index=False).encode("utf-8"),
                file_name="customers.csv",
                mime="text/csv",
                use_container_width=True,
                key="header_export_csv_btn",
            )
        else:
            export_df = all_matching_df if table_visible else pd.DataFrame()
            st.download_button(
                label="Export CSV",
                data=export_df.to_csv(index=False).encode("utf-8"),
                file_name="customers.csv",
                mime="text/csv",
                disabled=not table_visible,
                use_container_width=True,
                key="header_export_csv_non_admin",
            )

    st.markdown('<div class="cust-res-gap"></div>', unsafe_allow_html=True)

    # Active filter chips with ✕ + Clear all link
    if has_any_criteria:
        if search_q.strip():
            if st.button(f"Search: {search_q.strip()} ✕", key="act_chip_q"):
                st.session_state["cust_q_input"] = ""
                st.session_state["cust_page"] = 1
                st.rerun()
        if city_val != "All cities":
            if st.button(f"City: {city_val} ✕", key="act_chip_city"):
                st.session_state["cust_city_sel"] = "All cities"
                st.session_state["cust_page"] = 1
                st.rerun()
        if state_val != "All states":
            if st.button(f"State: {state_val} ✕", key="act_chip_state"):
                st.session_state["cust_state_sel"] = "All states"
                st.session_state["cust_page"] = 1
                st.rerun()
        if type_val != "All":
            if st.button(f"Type: {type_val} ✕", key="act_chip_type"):
                st.session_state["cust_type_sel"] = "All"
                st.session_state["cust_page"] = 1
                st.rerun()
        if st.button("Clear all", key="act_clear_all_btn"):
            _clear_all_filters()
            st.rerun()

    # 4. Result Routing
    if not table_visible:
        st.info("Enter a search term or choose a filter above to view matching customers.")
        return

    snap_cid = st.session_state.get("snapshot_customer_id")
    if snap_cid is not None:
        if st.button("← Back to results", key="back_to_grid_from_snap"):
            st.session_state.pop("snapshot_customer_id", None)
            st.rerun()
        snap_match = all_matching_df[all_matching_df["CustomerID"] == int(snap_cid)]
        if snap_match.empty:
            snap_match = all_cust_df[all_cust_df["CustomerID"] == int(snap_cid)]
        if not snap_match.empty:
            _render_customer_snapshot(snap_match.iloc[0].to_dict(), role=role, search_query=search_q)
            return
        st.session_state.pop("snapshot_customer_id", None)

    if total_filtered == 0 or all_matching_df.empty:
        _render_empty_state(search_q, _clear_all_filters)
        return

    if total_filtered == 1:
        _render_customer_snapshot(all_matching_df.iloc[0].to_dict(), role=role, search_query=search_q)
        return

    _render_result_card_grid(
        page_df=page_df,
        all_matching_df=all_matching_df,
        total_filtered=total_filtered,
        current_page=current_page,
        page_size=page_size,
        role=role,
        search_query=search_q,
    )


if __name__ == "__main__":
    render()