from __future__ import annotations

import os
import re
from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import fetch_df
from data.queries import get_customers, get_technicians
from utils.role_access import (
    ROLE_ADMIN,
    ROLE_CUSTOMER,
    ROLE_GUEST,
    ROLE_TECHNICIAN,
    init_auth_state,
    login_as_admin,
    login_as_customer,
    login_as_guest,
    login_as_technician,
)

# --- CSS Block: Dark SaaS theme, hidden sidebar pre-login, split layout & responsive rules ---
SIGNIN_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg-canvas: #0F1117;
    --bg-surface: #1A1D27;
    --bg-elevated: #222634;
    --border-subtle: #2A2E3B;
    --accent: #4F8CFF;
    --accent-hover: #3B78EB;
    --accent-tint: rgba(79, 140, 255, 0.14);
    --text-primary: #F3F4F6;
    --text-muted: #9CA3AF;
    --success-dot: #22C55E;
    --danger-dot: #EF4444;
}

html, body, [data-testid="stAppViewContainer"], .main {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    background-color: var(--bg-canvas) !important;
    color: var(--text-primary) !important;
}

/* Hide Streamlit default chrome, deploy button, footer & sidebar before sign-in */
#MainMenu,
header[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
.stDeployButton,
footer,
[data-testid="stSidebar"],
[data-testid="collapsedControl"] {
    display: none !important;
    visibility: hidden !important;
}

.block-container {
    max-width: 100% !important;
    padding: 0 1.5rem !important;
    margin: 0 auto !important;
}

/* Left brand panel styling */
.rd-brand-panel {
    position: relative;
    overflow: hidden;
    min-height: calc(100vh - 3.2rem);
    max-height: 730px;
    padding: 2.25rem 2.5rem;
    border-radius: 14px;
    border: 1px solid var(--border-subtle);
    background: linear-gradient(145deg, #10162B 0%, #161E3F 52%, #1D2554 100%);
    box-shadow: 0 18px 40px rgba(0, 0, 0, 0.42);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

.rd-orb-one {
    position: absolute;
    width: 240px;
    height: 240px;
    border-radius: 999px;
    top: -60px;
    right: -50px;
    background: radial-gradient(circle, rgba(79, 140, 255, 0.24) 0%, rgba(79, 140, 255, 0) 70%);
    pointer-events: none;
}

.rd-orb-two {
    position: absolute;
    width: 190px;
    height: 190px;
    border-radius: 999px;
    bottom: -45px;
    left: 28%;
    background: radial-gradient(circle, rgba(99, 102, 241, 0.22) 0%, rgba(99, 102, 241, 0) 72%);
    pointer-events: none;
}

.rd-logo-row {
    display: flex;
    align-items: center;
    gap: 0.7rem;
    z-index: 1;
}

.rd-logo-mark {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.45);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.15rem;
}

.rd-brand-title {
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--text-primary);
    line-height: 1.2;
}

.rd-brand-tag {
    font-size: 0.8rem;
    color: var(--text-muted);
}

.rd-hero-copy {
    z-index: 1;
    max-width: 500px;
}

.rd-headline {
    font-size: 1.85rem;
    font-weight: 700;
    line-height: 1.22;
    letter-spacing: -0.02em;
    color: #FFFFFF;
    margin-bottom: 1.25rem;
}

.rd-feature-list {
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
}

.rd-feature-item {
    font-size: 0.92rem;
    color: #D1D5DB;
    padding: 0.55rem 0.8rem;
    border-radius: 10px;
    background: rgba(15, 17, 23, 0.38);
    border: 1px solid rgba(255, 255, 255, 0.07);
}

/* Right card container spacing */
.rd-card-wrap {
    max-width: 440px;
    margin: 0 auto;
    padding-top: 0.4rem;
}

.rd-card-heading {
    font-size: 26px !important;
    font-weight: 600 !important;
    color: var(--text-primary) !important;
    margin: 0 0 0.25rem 0 !important;
    line-height: 1.25 !important;
}

.rd-card-subtitle {
    font-size: 0.9rem;
    color: var(--text-muted);
    margin-bottom: 1.1rem;
}

.rd-role-caption {
    font-size: 0.82rem;
    color: var(--text-muted);
    margin: 0.35rem 0 0.85rem 0;
}

.rd-prefix-box {
    height: 38px;
    margin-top: 1.65rem;
    border-radius: 8px;
    background: var(--bg-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-primary);
    font-weight: 600;
    font-size: 0.9rem;
    display: flex;
    align-items: center;
    justify-content: center;
}

.rd-helper-link {
    font-size: 0.8rem;
    color: var(--accent) !important;
    text-decoration: none;
    display: inline-block;
    margin-top: 0.35rem;
}

.rd-helper-link:hover {
    text-decoration: underline;
}

.rd-muted-link {
    font-size: 0.8rem;
    color: var(--text-muted) !important;
    text-decoration: none;
    text-align: right;
    display: block;
    margin-top: 0.35rem;
}

/* Segmented role selector styling */
[data-testid="stSegmentedControl"] > div {
    background-color: var(--bg-surface) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: 12px !important;
    padding: 4px !important;
}

[data-testid="stSegmentedControl"] button {
    border-radius: 9px !important;
    color: var(--text-muted) !important;
    font-weight: 500 !important;
    font-size: 0.8rem !important;
    border: 1px solid transparent !important;
}

[data-testid="stSegmentedControl"] button[aria-pressed="true"] {
    background-color: var(--accent-tint) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--accent) !important;
}

/* Primary submit button styling */
div[data-testid="stFormSubmitButton"] > button {
    width: 100% !important;
    height: 44px !important;
    background-color: var(--accent) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    font-size: 0.95rem !important;
    box-shadow: 0 8px 20px rgba(79, 140, 255, 0.25) !important;
}

div[data-testid="stFormSubmitButton"] > button:hover:not(:disabled) {
    background-color: var(--accent-hover) !important;
}

div[data-testid="stFormSubmitButton"] > button:disabled {
    opacity: 0.45 !important;
    cursor: not-allowed !important;
}

/* Visible accessibility focus rings */
input:focus, textarea:focus, select:focus, button:focus-visible {
    outline: 2px solid var(--accent) !important;
    outline-offset: 1px !important;
}

/* Footer bar */
.rd-footer {
    margin-top: 1rem;
    padding-top: 0.65rem;
    border-top: 1px solid var(--border-subtle);
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 0.78rem;
    color: var(--text-muted);
}

.rd-status-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
}

.rd-dot-ok {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background-color: var(--success-dot);
    display: inline-block;
}

.rd-dot-bad {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background-color: var(--danger-dot);
    display: inline-block;
}

/* Responsive: hide brand panel on narrow screens */
@media (max-width: 900px) {
    .rd-brand-col {
        display: none !important;
    }
    .rd-card-wrap {
        padding-top: 1rem;
    }
}
</style>
"""

ROLE_META: dict[str, dict[str, str]] = {
    ROLE_CUSTOMER: {
        "label": "👤 Customer",
        "caption": "View your registered products, service requests, repairs, and invoices.",
        "cta": "Sign in",
    },
    ROLE_TECHNICIAN: {
        "label": "🧑‍🔧 Technician",
        "caption": "View assigned repair jobs, device faults, spare parts, and limited customer info.",
        "cta": "Sign in",
    },
    ROLE_ADMIN: {
        "label": "🛡️ Admin",
        "caption": "Full access to customers, products, technicians, repairs, inventory, billing, and reports.",
        "cta": "Sign in",
    },
    ROLE_GUEST: {
        "label": "👀 Guest",
        "caption": "Preview available application features without viewing live database records.",
        "cta": "Continue as Guest",
    },
}


# --- Helper Functions ---

def _inject_signin_styles() -> None:
    """Injects Inter typography, dark theme tokens, sidebar hiding rules, and responsive layout CSS."""
    st.markdown(SIGNIN_CSS, unsafe_allow_html=True)


def _is_valid_ten_digit_mobile(value: str) -> bool:
    """Validates a 10-digit Indian mobile number starting with 6, 7, 8, or 9."""
    return bool(re.fullmatch(r"[6-9][0-9]{9}", (value or "").strip()))


def _is_database_online() -> bool:
    """Checks SQL Server connectivity safely without raising uncaught exceptions."""
    try:
        df = fetch_df("SELECT 1 AS HealthCheck;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=300, show_spinner=False)
def _load_demo_customers() -> pd.DataFrame:
    """Caches customer lookup rows for the collapsed demo account selector."""
    return get_customers("")


@st.cache_data(ttl=300, show_spinner=False)
def _load_demo_technicians() -> pd.DataFrame:
    """Caches technician lookup rows for the collapsed demo account selector."""
    return get_technicians("", "All")


def _authenticate_technician_by_id_or_phone(identifier: str) -> tuple[bool, str]:
    """Signs in a technician matching either TechnicianID (integer) or 10-digit PhoneNumber."""
    cleaned = (identifier or "").strip()
    if not cleaned:
        return False, "Enter your Technician ID or 10-digit mobile number."

    techs_df = _load_demo_technicians()
    if techs_df.empty:
        return False, "No technician accounts are available right now."

    if cleaned.isdigit():
        # Check exact 10-digit phone first, otherwise match TechnicianID
        by_phone = techs_df[techs_df["PhoneNumber"].astype(str).str.strip() == cleaned]
        if not by_phone.empty:
            return login_as_technician(int(by_phone.iloc[0]["TechnicianID"]), cleaned)

        by_id = techs_df[techs_df["TechnicianID"].astype(int) == int(cleaned)]
        if not by_id.empty:
            return login_as_technician(int(by_id.iloc[0]["TechnicianID"]), "")

    return False, "We couldn't find a technician matching that ID or mobile number. Check it and try again."


def _navigate_to_dashboard_after_login(display_name: str) -> None:
    """Displays a welcome toast and switches to the Dashboard route while preserving session state."""
    st.session_state["remember_me"] = st.session_state.get("rd_remember_me", False)
    st.toast(f"Welcome, {display_name}")
    try:
        st.switch_page("dashboard")
    except Exception:
        st.rerun()


def _render_brand_panel() -> None:
    """Renders the left split-screen brand showcase with CSS-only decorative shapes."""
    st.markdown(
        """
        <div class="rd-brand-panel">
            <div class="rd-orb-one"></div>
            <div class="rd-orb-two"></div>
            <div class="rd-logo-row">
                <div class="rd-logo-mark">🛠️</div>
                <div>
                    <div class="rd-brand-title">RepairDesk</div>
                    <div class="rd-brand-tag">Service &amp; Repair Management</div>
                </div>
            </div>
            <div class="rd-hero-copy">
                <div class="rd-headline">Manage every repair, from request to invoice.</div>
                <div class="rd-feature-list">
                    <div class="rd-feature-item">📝 Track service requests in real time</div>
                    <div class="rd-feature-item">🔧 Assign and monitor technicians</div>
                    <div class="rd-feature-item">🧾 Instant invoices and payments</div>
                </div>
            </div>
            <div style="height: 4px;"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_footer(db_online: bool) -> None:
    """Renders the compact bottom footer with live SQL Server status indicator."""
    dot_class = "rd-dot-ok" if db_online else "rd-dot-bad"
    status_text = "System online" if db_online else "Database unavailable"
    st.markdown(
        f"""
        <div class="rd-footer">
            <span>© 2026 RepairDesk</span>
            <span class="rd-status-pill"><span class="{dot_class}"></span>{status_text}</span>
            <span>Privacy · Terms</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


# --- Main Sign-In Page Renderer ---

def render() -> None:
    init_auth_state()
    _inject_signin_styles()
    db_online = _is_database_online()

    left_col, right_col = st.columns([55, 45], gap="large")

    with left_col:
        st.markdown('<div class="rd-brand-col">', unsafe_allow_html=True)
        _render_brand_panel()
        st.markdown("</div>", unsafe_allow_html=True)

    with right_col:
        st.markdown('<div class="rd-card-wrap">', unsafe_allow_html=True)
        st.markdown('<h1 class="rd-card-heading">Welcome back</h1>', unsafe_allow_html=True)
        st.markdown('<div class="rd-card-subtitle">Sign in to continue to your account</div>', unsafe_allow_html=True)

        option_labels = [meta["label"] for meta in ROLE_META.values()]
        label_to_role = {meta["label"]: role_key for role_key, meta in ROLE_META.items()}

        selected_label = st.segmented_control(
            "Role",
            options=option_labels,
            default=ROLE_META[ROLE_CUSTOMER]["label"],
            label_visibility="collapsed",
        )
        active_role = label_to_role.get(selected_label or ROLE_META[ROLE_CUSTOMER]["label"], ROLE_CUSTOMER)
        meta = ROLE_META[active_role]

        st.markdown(f'<div class="rd-role-caption">{meta["caption"]}</div>', unsafe_allow_html=True)

        form_message: tuple[str, str] | None = None
        mobile_valid = True

        with st.form(key=f"signin_form_{active_role}", clear_on_submit=False):
            if active_role == ROLE_CUSTOMER:
                pref_col, inp_col = st.columns([1, 4], gap="small")
                with pref_col:
                    st.markdown('<div class="rd-prefix-box">+91</div>', unsafe_allow_html=True)
                with inp_col:
                    mobile_input = st.text_input(
                        "Mobile number",
                        placeholder="10-digit mobile number",
                        max_chars=10,
                        help="Enter your registered 10-digit mobile number starting with 6–9.",
                    )
                mobile_valid = _is_valid_ten_digit_mobile(mobile_input)
                if mobile_input.strip() and not mobile_valid:
                    st.caption("Enter a valid 10-digit mobile number starting with 6–9.")

                demo_customer_id: int | None = None
                with st.expander("Demo mode: pick a sample account", expanded=False):
                    try:
                        cust_df = _load_demo_customers()
                        if not cust_df.empty:
                            cust_map = {
                                f"#{int(r['CustomerID'])} — {r['FullName']} ({r['City']})": int(r["CustomerID"])
                                for _, r in cust_df.iterrows()
                            }
                            picked_cust = st.selectbox("Select Customer Account", list(cust_map.keys()))
                            demo_customer_id = cust_map[picked_cust]
                        else:
                            st.caption("No sample customers found.")
                    except Exception:
                        st.error("Unable to load sample customer accounts right now.")

                submitted = st.form_submit_button(meta["cta"], disabled=not mobile_valid and demo_customer_id is None)
                if submitted:
                    with st.spinner("Signing you in..."):
                        try:
                            if mobile_input.strip():
                                if not _is_valid_ten_digit_mobile(mobile_input):
                                    form_message = ("error", "We couldn't find that mobile number. Check it and try again.")
                                else:
                                    cust_df = _load_demo_customers()
                                    matched = cust_df[cust_df["PhoneNumber"].astype(str).str.strip() == mobile_input.strip()]
                                    if matched.empty:
                                        form_message = ("error", "We couldn't find that mobile number. Check it and try again.")
                                    else:
                                        cid = int(matched.iloc[0]["CustomerID"])
                                        ok, msg = login_as_customer(cid, mobile_input.strip())
                                        if ok:
                                            _navigate_to_dashboard_after_login(str(matched.iloc[0]["FullName"]))
                                        else:
                                            form_message = ("error", msg)
                            elif demo_customer_id is not None:
                                cust_df = _load_demo_customers()
                                matched = cust_df[cust_df["CustomerID"] == demo_customer_id]
                                cname = str(matched.iloc[0]["FullName"]) if not matched.empty else "Customer"
                                ok, msg = login_as_customer(demo_customer_id, "")
                                if ok:
                                    _navigate_to_dashboard_after_login(cname)
                                else:
                                    form_message = ("error", msg)
                        except Exception:
                            form_message = ("error", "Unable to sign in right now. Please try again.")

            elif active_role == ROLE_TECHNICIAN:
                tech_identifier = st.text_input(
                    "Technician ID or mobile number",
                    placeholder="e.g., 1 or 10-digit mobile number",
                )

                demo_tech_id: int | None = None
                with st.expander("Demo mode: pick a sample account", expanded=False):
                    try:
                        tech_df = _load_demo_technicians()
                        if not tech_df.empty:
                            tech_map = {
                                f"#{int(r['TechnicianID'])} — {r['FullName']} ({r['Specialization']})": int(r["TechnicianID"])
                                for _, r in tech_df.iterrows()
                            }
                            picked_tech = st.selectbox("Select Technician Account", list(tech_map.keys()))
                            demo_tech_id = tech_map[picked_tech]
                        else:
                            st.caption("No sample technicians found.")
                    except Exception:
                        st.error("Unable to load sample technician accounts right now.")

                submitted = st.form_submit_button(meta["cta"])
                if submitted:
                    with st.spinner("Signing you in..."):
                        try:
                            if tech_identifier.strip():
                                ok, msg = _authenticate_technician_by_id_or_phone(tech_identifier.strip())
                                if ok:
                                    user_info = st.session_state.get("auth_user") or {}
                                    _navigate_to_dashboard_after_login(str(user_info.get("display_name", "Technician")))
                                else:
                                    form_message = ("error", msg)
                            elif demo_tech_id is not None:
                                tech_df = _load_demo_technicians()
                                matched = tech_df[tech_df["TechnicianID"] == demo_tech_id]
                                tname = str(matched.iloc[0]["FullName"]) if not matched.empty else "Technician"
                                ok, msg = login_as_technician(demo_tech_id, "")
                                if ok:
                                    _navigate_to_dashboard_after_login(tname)
                                else:
                                    form_message = ("error", msg)
                            else:
                                form_message = ("error", "Enter a Technician ID or mobile number to sign in.")
                        except Exception:
                            form_message = ("error", "Unable to sign in right now. Please try again.")

            elif active_role == ROLE_ADMIN:
                admin_user = st.text_input("Username", placeholder="Enter admin username")
                admin_pass = st.text_input("Password", type="password", placeholder="Enter admin password")
                st.markdown(
                    '<a class="rd-muted-link" href="#forgot-password">Forgot password?</a>',
                    unsafe_allow_html=True,
                )

                submitted = st.form_submit_button(meta["cta"])
                if submitted:
                    with st.spinner("Signing you in..."):
                        try:
                            ok, msg = login_as_admin(admin_user, admin_pass)
                            if ok:
                                default_user = os.getenv("ADMIN_USERNAME", "admin").strip()
                                _navigate_to_dashboard_after_login(f"Admin ({admin_user.strip() or default_user})")
                            else:
                                form_message = ("error", "Invalid username or password. Check your credentials and try again.")
                        except Exception:
                            form_message = ("error", "Unable to sign in right now. Please try again.")

            else:  # ROLE_GUEST
                st.info("Preview the app with sample screens. No database data is shown.")
                submitted = st.form_submit_button(meta["cta"])
                if submitted:
                    with st.spinner("Signing you in..."):
                        try:
                            ok, msg = login_as_guest()
                            if ok:
                                _navigate_to_dashboard_after_login("Guest")
                            else:
                                form_message = ("error", msg)
                        except Exception:
                            form_message = ("error", "Unable to start guest session right now.")

        if form_message is not None:
            level, text = form_message
            if level == "error":
                st.error(text)
            else:
                st.success(text)

        rem_col, help_col = st.columns([1, 1])
        with rem_col:
            st.checkbox("Remember me", key="rd_remember_me")
        with help_col:
            st.markdown(
                '<a class="rd-helper-link" style="text-align:right;display:block;margin-top:0.45rem;" href="#support">Need help? Contact support</a>',
                unsafe_allow_html=True,
            )

        _render_footer(db_online)
        st.markdown("</div>", unsafe_allow_html=True)