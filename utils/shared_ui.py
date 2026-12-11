from __future__ import annotations

import math
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import streamlit as st

from utils.role_access import (
    ROLE_ADMIN,
    ROLE_CUSTOMER,
    ROLE_GUEST,
    ROLE_TECHNICIAN,
    get_current_user,
    logout_user,
)

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg-canvas: #0F1117;
    --bg-surface: #1A1D27;
    --bg-elevated: #222634;
    --border-subtle: #2A2E3B;
    --accent: #4F8CFF;
    --accent-tint: rgba(79, 140, 255, 0.14);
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

.block-container {
    padding-top: 1.25rem !important;
    padding-bottom: 2rem !important;
}

.section-gap {
    margin-bottom: 24px;
}

.rd-page-title {
    font-size: 28px;
    font-weight: 600;
    color: var(--text-primary);
    margin: 0;
    letter-spacing: -0.02em;
    line-height: 1.2;
}

.rd-page-subtitle {
    font-size: 13.5px;
    color: var(--text-muted);
    margin: 4px 0 0 0;
}

.rd-stat-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.28);
    display: flex;
    align-items: center;
    gap: 12px;
}

.rd-stat-icon {
    width: 38px;
    height: 38px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.35);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    flex-shrink: 0;
}

.rd-stat-label {
    font-size: 12px;
    color: var(--text-muted);
    font-weight: 500;
}

.rd-stat-value {
    font-size: 20px;
    font-weight: 700;
    color: var(--text-primary);
    line-height: 1.25;
}

.rd-profile-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 18px 20px;
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.3);
    margin-bottom: 16px;
}

.rd-avatar-lg {
    width: 56px;
    height: 56px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid var(--accent);
    color: var(--text-primary);
    font-weight: 700;
    font-size: 19px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.rd-avatar-sm {
    width: 34px;
    height: 34px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.45);
    color: var(--text-primary);
    font-weight: 700;
    font-size: 12px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.rd-chip {
    display: inline-block;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 500;
    background: var(--bg-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    margin-right: 6px;
    margin-top: 6px;
}

.rd-badge {
    display: inline-block;
    padding: 2px 9px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
}

.rd-badge-info {
    background: rgba(79, 140, 255, 0.15);
    color: #93C5FD;
    border: 1px solid rgba(79, 140, 255, 0.35);
}

.rd-badge-success {
    background: rgba(34, 197, 94, 0.15);
    color: #86EFAC;
    border: 1px solid rgba(34, 197, 94, 0.35);
}

.rd-badge-warning {
    background: rgba(245, 158, 11, 0.15);
    color: #FCD34D;
    border: 1px solid rgba(245, 158, 11, 0.35);
}

.rd-badge-danger {
    background: rgba(239, 68, 68, 0.15);
    color: #FCA5A5;
    border: 1px solid rgba(239, 68, 68, 0.35);
}

.rd-badge-neutral {
    background: var(--bg-elevated);
    color: var(--text-secondary);
    border: 1px solid var(--border-subtle);
}

[data-testid="stSidebar"] {
    background-color: #131620 !important;
    border-right: 1px solid var(--border-subtle) !important;
}

[data-testid="stSidebar"] .stButton > button[kind="primary"],
div[data-testid="stButton"] > button[kind="primary"] {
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


def inject_css() -> None:
    """Injects the shared RepairDesk dark theme stylesheet once per render."""
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def format_inr(amount: Any, decimals: int = 0) -> str:
    """Formats a numeric value in Indian grouping style (e.g., ₹13,29,185)."""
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
        last_three = whole[-3:]
        rest = whole[:-3]
        chunks: list[str] = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        chunks.reverse()
        grouped = ",".join(chunks) + "," + last_three

    return f"{sign}₹{grouped}{suffix}"


def format_phone(phone: Any) -> str:
    """Formats a 10-digit Indian mobile number as '+91 90008 79009', or '—' when empty."""
    if phone is None:
        return "—"
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 10:
        return f"+91 {digits[:5]} {digits[5:]}"
    cleaned = str(phone).strip()
    return cleaned if cleaned else "—"


def format_date_dd_mmm_yyyy(value: Any) -> str:
    """Formats dates/timestamps as 'DD MMM YYYY' (e.g., '11 Dec 2026'), or '—' when missing."""
    if value is None or value == "":
        return "—"
    if isinstance(value, float) and math.isnan(value):
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%d %b %Y")
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    parsed = None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            parsed = datetime.strptime(str(value)[:19], fmt)
            break
        except ValueError:
            continue
    return parsed.strftime("%d %b %Y") if parsed else str(value)


def badge(text: str, tone: str = "neutral") -> str:
    """Returns an HTML pill badge string for inline status or role rendering."""
    tone_cls = {
        "info": "rd-badge-info",
        "success": "rd-badge-success",
        "warning": "rd-badge-warning",
        "danger": "rd-badge-danger",
    }.get(tone, "rd-badge-neutral")
    return f'<span class="rd-badge {tone_cls}">{text}</span>'


def _initials(name: str) -> str:
    parts = [p[0].upper() for p in (name or "U").strip().split() if p]
    return "".join(parts[:2]) or "U"


def render_sidebar(active_page: str = "Customers", db_connected: bool = True, checkpoint: str = "S28_Customer_Management.png") -> None:
    """Renders the navigation sidebar, bottom DB status pill, and current user card."""
    user = get_current_user() or {}
    role = str(user.get("role", ROLE_GUEST))
    display_name = str(user.get("display_name", "Guest"))

    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 4px 0 12px 0; border-bottom: 1px solid #2A2E3B; margin-bottom: 12px;">
                <div style="font-size: 16px; font-weight: 700; color: #F8FAFC;">🛠️ RepairDesk</div>
                <div style="font-size: 12px; color: #94A3B8;">Service &amp; Repair Management</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if role == ROLE_ADMIN:
            menu_items = [
                ("📊", "Dashboard", "dashboard"),
                ("👥", "Customers", "customers"),
                ("📦", "Products", "products"),
                ("📝", "Service Requests", "service-requests"),
                ("🧑‍🔧", "Technicians", "technicians"),
                ("🔧", "Repairs", "repairs"),
                ("⚙️", "Spare Parts", "spare-parts"),
                ("🧾", "Invoices", "invoices"),
                ("📈", "Reports", "reports"),
            ]
        elif role == ROLE_TECHNICIAN:
            menu_items = [
                ("🔧", "Repairs", "repairs"),
                ("📝", "Service Requests", "service-requests"),
                ("⚙️", "Spare Parts", "spare-parts"),
            ]
        elif role == ROLE_CUSTOMER:
            menu_items = [
                ("👥", "Customers", "customers"),
                ("📦", "Products", "products"),
                ("📝", "Service Requests", "service-requests"),
                ("🧾", "Invoices", "invoices"),
            ]
        else:
            menu_items = [
                ("📊", "Dashboard", "guest-features"),
            ]

        for icon, label, url_path in menu_items:
            is_active = label.lower() == active_page.lower()
            btn_type = "primary" if is_active else "secondary"
            if st.button(f"{icon}  {label}", key=f"nav_{url_path}", type=btn_type, use_container_width=True):
                try:
                    st.switch_page(url_path)
                except Exception:
                    st.session_state["active_page"] = label
                    st.rerun()

        if st.query_params.get("dev") == "1":
            st.caption(f"Checkpoint: `{checkpoint}`")

        st.divider()

        dot_color = "#22C55E" if db_connected else "#EF4444"
        status_label = "Database connected" if db_connected else "Disconnected"
        st.markdown(
            f"""
            <div style="display:flex; align-items:center; gap:8px; font-size:12px; color:#CBD5E1; margin-bottom:10px;">
                <span style="width:8px; height:8px; border-radius:50%; background:{dot_color}; display:inline-block;"></span>
                <span>{status_label}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        role_tone = "info" if role == ROLE_ADMIN else ("warning" if role == ROLE_TECHNICIAN else "success")
        st.markdown(
            f"""
            <div style="background:#1A1D27; border:1px solid #2A2E3B; border-radius:10px; padding:10px 12px; margin-bottom:8px;">
                <div style="display:flex; align-items:center; gap:10px;">
                    <div class="rd-avatar-sm">{_initials(display_name)}</div>
                    <div style="min-width:0;">
                        <div style="font-size:13px; font-weight:600; color:#F8FAFC; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{display_name}</div>
                        <div style="margin-top:3px;">{badge(role, role_tone)}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("🚪 Sign out", key="sidebar_sign_out_btn", use_container_width=True):
            logout_user()
            st.rerun()