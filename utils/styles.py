import streamlit as st
from datetime import datetime


def inject_global_css() -> None:
    """Injects Inter font, dark SaaS theme variables, card styles, and hides Streamlit chrome."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        /* Global Font & Canvas */
        html, body, [class*="css"], .stApp {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
            background-color: #0F1117 !important;
            color: #F1F5F9 !important;
        }

        /* Hide Deploy button, Main Menu, and Footer */
        #MainMenu, footer, header[data-testid="stHeader"] .stDeployButton,
        [data-testid="stToolbar"] {
            display: none !important;
            visibility: hidden !important;
        }
        header[data-testid="stHeader"] {
            background: transparent !important;
            height: 0px !important;
        }

        /* Main container spacing & max-width for 1366px and wide screens */
        .block-container {
            padding-top: 1.5rem !important;
            padding-bottom: 2.5rem !important;
            padding-left: 2rem !important;
            padding-right: 2rem !important;
            max-width: 1480px !important;
        }

        /* Consistent 24px vertical rhythm */
        div[data-testid="stVerticalBlock"] > div {
            gap: 1.25rem;
        }

        /* Sidebar Styling */
        section[data-testid="stSidebar"] {
            background-color: #131620 !important;
            border-right: 1px solid #2A2E3B !important;
            width: 260px !important;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.25rem !important;
            padding-left: 1rem !important;
            padding-right: 1rem !important;
        }

        /* Sidebar Navigation Buttons */
        .nav-item {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 9px 12px;
            border-radius: 8px;
            font-size: 13.5px;
            font-weight: 500;
            color: #94A3B8;
            text-decoration: none;
            margin-bottom: 4px;
            transition: all 0.15s ease;
        }
        .nav-item:hover {
            background-color: #1A1D27;
            color: #F8FAFC;
        }
        .nav-item.active {
            background: linear-gradient(90deg, rgba(20, 184, 166, 0.16) 0%, rgba(79, 140, 255, 0.08) 100%);
            color: #14B8A6;
            border: 1px solid rgba(20, 184, 166, 0.35);
            font-weight: 600;
        }

        /* SaaS Card Surface */
        .saas-card {
            background-color: #1A1D27;
            border: 1px solid #2A2E3B;
            border-radius: 12px;
            padding: 18px 20px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.22);
        }

        /* KPI Card (Fixed equal height across rows) */
        .kpi-card {
            background-color: #1A1D27;
            border: 1px solid #2A2E3B;
            border-radius: 12px;
            padding: 16px 18px;
            height: 136px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            box-shadow: 0 4px 16px rgba(0, 0, 0, 0.18);
            transition: border-color 0.2s ease, transform 0.15s ease;
        }
        .kpi-card:hover {
            border-color: #3B4256;
            transform: translateY(-1px);
        }
        .kpi-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        .kpi-label {
            font-size: 12.5px;
            font-weight: 500;
            color: #94A3B8;
            letter-spacing: 0.01em;
        }
        .kpi-icon {
            width: 32px;
            height: 32px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 15px;
        }
        .kpi-value {
            font-size: 24px;
            font-weight: 700;
            color: #F8FAFC;
            letter-spacing: -0.02em;
            line-height: 1.15;
            margin: 4px 0;
        }
        .kpi-footer {
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 11.5px;
            color: #64748B;
            min-height: 16px;
        }
        .delta-up { color: #22C55E; font-weight: 600; }
        .delta-down { color: #EF4444; font-weight: 600; }
        .delta-neutral { color: #94A3B8; }

        /* Section Card Headers */
        .card-header {
            margin-bottom: 10px;
        }
        .card-title {
            font-size: 15.5px;
            font-weight: 600;
            color: #F8FAFC;
            margin: 0;
        }
        .card-subtitle {
            font-size: 12.5px;
            color: #64748B;
            margin: 2px 0 0 0;
        }

        /* Status Pills & Operational List Items */
        .badge {
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 600;
            white-space: nowrap;
        }
        .badge-amber { background: rgba(245, 158, 11, 0.15); color: #FBBF24; border: 1px solid rgba(245, 158, 11, 0.3); }
        .badge-blue  { background: rgba(59, 130, 246, 0.15); color: #60A5FA; border: 1px solid rgba(59, 130, 246, 0.3); }
        .badge-green { background: rgba(34, 197, 94, 0.15);  color: #4ADE80; border: 1px solid rgba(34, 197, 94, 0.3); }
        .badge-red   { background: rgba(239, 68, 68, 0.15);  color: #F87171; border: 1px solid rgba(239, 68, 68, 0.3); }

        .op-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 9px 0;
            border-bottom: 1px solid #242836;
            font-size: 12.5px;
        }
        .op-row:last-child { border-bottom: none; }

        /* Streamlit Input & Button Polish */
        div[data-testid="stDateInput"] input {
            background-color: #1A1D27 !important;
            border: 1px solid #2A2E3B !important;
            border-radius: 8px !important;
            color: #F8FAFC !important;
            font-size: 13px !important;
        }
        button[kind="secondary"] {
            background-color: #1A1D27 !important;
            border: 1px solid #2A2E3B !important;
            color: #E2E8F0 !important;
            border-radius: 8px !important;
            font-size: 13px !important;
            font-weight: 500 !important;
        }
        button[kind="secondary"]:hover {
            border-color: #14B8A6 !important;
            color: #14B8A6 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar(active_page: str = "Dashboard", db_connected: bool = True) -> None:
    """Renders the branded RepairDesk sidebar with active highlighting, DB status pill, and user block."""
    menu_items = [
        ("📊", "Dashboard"),
        ("👥", "Customers"),
        ("📦", "Products"),
        ("📝", "Service Requests"),
        ("🧑‍🔧", "Technicians"),
        ("🔧", "Repairs"),
        ("⚙️", "Spare Parts"),
        ("🧾", "Invoices"),
        ("📈", "Reports"),
    ]

    with st.sidebar:
        # App Logo & Tagline
        st.markdown(
            """
            <div style="display:flex; align-items:center; gap:11px; padding:4px 4px 18px 4px; border-bottom:1px solid #2A2E3B; margin-bottom:14px;">
                <div style="width:36px; height:36px; border-radius:10px; background:linear-gradient(135deg,#14B8A6,#4F8CFF);
                            display:flex; align-items:center; justify-content:center; font-size:18px; color:#fff; font-weight:700;">
                    🛠️
                </div>
                <div>
                    <div style="font-size:16px; font-weight:700; color:#F8FAFC; line-height:1.2;">RepairDesk</div>
                    <div style="font-size:11px; color:#64748B;">Service &amp; Repair Management</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Navigation Links (integrates cleanly with session_state page routing if used)
        for icon, label in menu_items:
            is_active = label == active_page
            active_cls = "active" if is_active else ""
            st.markdown(
                f'<div class="nav-item {active_cls}"><span>{icon}</span><span>{label}</span></div>',
                unsafe_allow_html=True,
            )

        st.markdown("<div style='height: 36px;'></div>", unsafe_allow_html=True)

        # Compact Database Connection Pill
        dot_color = "#22C55E" if db_connected else "#EF4444"
        status_text = "Database connected" if db_connected else "Disconnected"
        pill_border = "rgba(34, 197, 94, 0.28)" if db_connected else "rgba(239, 68, 68, 0.28)"
        st.markdown(
            f"""
            <div style="display:inline-flex; align-items:center; gap:8px; padding:6px 12px; border-radius:999px;
                        background:#1A1D27; border:1px solid {pill_border}; font-size:12px; color:#CBD5E1; margin-bottom:14px;">
                <span style="width:8px; height:8px; border-radius:50%; background:{dot_color}; display:inline-block;"></span>
                <span>{status_text}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Bottom Admin User Block
        st.markdown(
            """
            <div style="display:flex; align-items:center; gap:10px; padding:10px 12px; border-radius:10px;
                        background:#1A1D27; border:1px solid #2A2E3B;">
                <div style="width:32px; height:32px; border-radius:50%; background:rgba(79,140,255,0.2);
                            border:1px solid rgba(79,140,255,0.45); color:#60A5FA; font-size:12px; font-weight:700;
                            display:flex; align-items:center; justify-content:center;">
                    AD
                </div>
                <div>
                    <div style="font-size:13px; font-weight:600; color:#F8FAFC; line-height:1.2;">Admin</div>
                    <div style="font-size:11px; color:#64748B;">Operations Manager</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_kpi_card(
    label: str,
    value: str,
    icon: str,
    accent_hex: str = "#14B8A6",
    caption: str = "",
    delta_text: str = "",
    delta_positive: bool | None = None,
) -> None:
    """Renders a uniform-height SaaS KPI card with tinted circular icon, value, caption, and optional delta."""
    # Convert hex to soft RGBA tint for icon badge
    r, g, b = int(accent_hex[1:3], 16), int(accent_hex[3:5], 16), int(accent_hex[5:7], 16)
    bg_tint = f"rgba({r}, {g}, {b}, 0.16)"

    delta_html = ""
    if delta_text:
        cls = "delta-neutral"
        if delta_positive is True:
            cls = "delta-up"
        elif delta_positive is False:
            cls = "delta-down"
        delta_html = f'<span class="{cls}">{delta_text}</span>'

    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-top">
                <span class="kpi-label">{label}</span>
                <span class="kpi-icon" style="background:{bg_tint}; color:{accent_hex};">{icon}</span>
            </div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-footer">
                <span>{caption}</span>
                {delta_html}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )