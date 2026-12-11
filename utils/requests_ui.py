from datetime import date, datetime
import re
import streamlit as st

NAV_ITEMS = [
    ("Dashboard", "📊"),
    ("Customers", "👥"),
    ("Products", "📦"),
    ("Service Requests", "📝"),
    ("Technicians", "🧑‍🔧"),
    ("Repairs", "🔧"),
    ("Spare Parts", "⚙️"),
    ("Invoices", "🧾"),
    ("Reports", "📈"),
]


def inject_css() -> None:
    """Injects Google Inter font, dark SaaS theme, and hides default Streamlit chrome."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            background-color: #0F1117;
            color: #F8FAFC;
        }

        .stApp {
            background-color: #0F1117;
        }

        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1440px;
        }

        #MainMenu, footer, [data-testid="stToolbar"], .stDeployButton {
            display: none !important;
        }

        button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, [tabindex]:focus-visible {
            outline: 2px solid #4F8CFF !important;
            outline-offset: 2px !important;
        }

        .section-gap {
            margin-bottom: 24px;
        }

        .saas-card {
            background-color: #1A1D27;
            border: 1px solid #2A2E3B;
            border-radius: 12px;
            padding: 18px 20px;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
        }

        .kpi-card {
            background-color: #1A1D27;
            border: 1px solid #2A2E3B;
            border-radius: 12px;
            padding: 16px 18px;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.24);
            display: flex;
            align-items: flex-start;
            gap: 12px;
        }

        .kpi-icon {
            width: 40px;
            height: 40px;
            border-radius: 999px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 17px;
            flex-shrink: 0;
        }

        .kpi-label {
            font-size: 12.5px;
            font-weight: 500;
            color: #94A3B8;
        }

        .kpi-value {
            font-size: 22px;
            font-weight: 700;
            color: #F8FAFC;
            line-height: 1.2;
            margin-top: 2px;
        }

        .kpi-caption {
            font-size: 11.5px;
            color: #94A3B8;
            margin-top: 4px;
        }

        .mini-stat {
            background-color: #1A1D27;
            border: 1px solid #2A2E3B;
            border-radius: 12px;
            padding: 14px 16px;
        }

        .mini-stat-label {
            font-size: 12px;
            color: #94A3B8;
        }

        .mini-stat-val {
            font-size: 20px;
            font-weight: 700;
            color: #F8FAFC;
            margin-top: 4px;
        }

        .pill {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 10px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 500;
            border: 1px solid #2A2E3B;
            background-color: #131620;
            color: #E2E8F0;
        }

        .dot-green { width: 8px; height: 8px; border-radius: 50%; background: #22C55E; display: inline-block; }
        .dot-red { width: 8px; height: 8px; border-radius: 50%; background: #EF4444; display: inline-block; }

        .avatar-circle {
            width: 34px;
            height: 34px;
            border-radius: 999px;
            background: rgba(79, 140, 255, 0.18);
            border: 1px solid rgba(79, 140, 255, 0.45);
            color: #93C5FD;
            font-weight: 600;
            font-size: 13px;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .quote-box {
            background-color: #131620;
            border-left: 3px solid #4F8CFF;
            border-radius: 8px;
            padding: 14px 16px;
            color: #E2E8F0;
            font-size: 14px;
            line-height: 1.55;
            margin-bottom: 16px;
        }

        .stepper-wrap {
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
            margin: 12px 0 16px 0;
        }

        .step-item {
            flex: 1;
            min-width: 110px;
            padding: 10px 12px;
            border-radius: 10px;
            border: 1px solid #2A2E3B;
            background: #131620;
            color: #94A3B8;
            font-size: 12.5px;
            font-weight: 500;
            text-align: center;
        }

        .step-done {
            border-color: rgba(34, 197, 94, 0.4);
            background: rgba(34, 197, 94, 0.12);
            color: #4ADE80;
        }

        .step-current {
            border-color: #4F8CFF;
            background: rgba(79, 140, 255, 0.18);
            color: #F8FAFC;
            font-weight: 700;
        }

        .step-cancelled {
            border-color: rgba(239, 68, 68, 0.5);
            background: rgba(239, 68, 68, 0.15);
            color: #F87171;
            font-weight: 700;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_date_dd_mmm_yyyy(val) -> str:
    """Formats a date/datetime as 'DD MMM YYYY' or returns '—'."""
    if val is None or str(val).strip() == "" or str(val).lower() in ("nat", "none", "nan"):
        return "—"
    try:
        dt = val.date() if hasattr(val, "date") else date.fromisoformat(str(val)[:10])
        return dt.strftime("%d %b %Y")
    except Exception:
        return "—"


def format_age_label(val) -> str:
    """Formats elapsed age since request creation as e.g. '3 days ago' or 'Today'."""
    if val is None or str(val).strip() == "" or str(val).lower() in ("nat", "none", "nan"):
        return "—"
    try:
        if isinstance(val, datetime):
            d = val.date()
        elif hasattr(val, "date"):
            d = val.date()
        else:
            d = date.fromisoformat(str(val)[:10])
        days = max(0, (date.today() - d).days)
        if days == 0:
            return "Today"
        if days == 1:
            return "1 day ago"
        return f"{days} days ago"
    except Exception:
        return "—"


def format_inr(amount) -> str:
    """Formats a numeric amount in Indian numbering system (e.g., ₹13,29,185)."""
    if amount is None or str(amount).strip() == "" or str(amount).lower() in ("none", "nan"):
        return "—"
    try:
        num = float(amount)
    except (ValueError, TypeError):
        return "—"
    neg = num < 0
    num = abs(round(num))
    s = str(int(num))
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        parts.reverse()
        grouped = ",".join(parts) + "," + last3
    return f"{'-' if neg else ''}₹{grouped}"


def format_phone(phone) -> str:
    """Formats phone numbers cleanly as '+91 90011 87850' when possible."""
    if not phone or str(phone).strip().lower() in ("none", "nan", ""):
        return "—"
    digits = re.sub(r"\D", "", str(phone))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 10:
        return f"+91 {digits[:5]} {digits[5:]}"
    return str(phone).strip()


def badge(text: str, tone: str = "neutral") -> str:
    """Renders an accessible text + color pill badge."""
    styles = {
        "open": ("rgba(245,158,11,0.14)", "#FBBF24", "rgba(245,158,11,0.35)"),
        "assigned": ("rgba(139,92,246,0.14)", "#C4B5FD", "rgba(139,92,246,0.35)"),
        "progress": ("rgba(59,130,246,0.14)", "#93C5FD", "rgba(59,130,246,0.35)"),
        "resolved": ("rgba(34,197,94,0.14)", "#4ADE80", "rgba(34,197,94,0.35)"),
        "closed": ("rgba(107,114,128,0.16)", "#D1D5DB", "rgba(107,114,128,0.35)"),
        "cancelled": ("rgba(239,68,68,0.14)", "#F87171", "rgba(239,68,68,0.35)"),
        "urgent": ("rgba(239,68,68,0.14)", "#F87171", "rgba(239,68,68,0.35)"),
        "high": ("rgba(249,115,22,0.14)", "#FB923C", "rgba(249,115,22,0.35)"),
        "medium": ("rgba(59,130,246,0.14)", "#93C5FD", "rgba(59,130,246,0.35)"),
        "low": ("rgba(107,114,128,0.16)", "#D1D5DB", "rgba(107,114,128,0.35)"),
        "neutral": ("rgba(79,140,255,0.12)", "#93C5FD", "rgba(79,140,255,0.30)"),
        "muted": ("rgba(148,163,184,0.12)", "#CBD5E1", "rgba(148,163,184,0.25)"),
    }
    bg, fg, border = styles.get(tone, styles["neutral"])
    safe = str(text) if text else "—"
    return (
        f'<span style="background:{bg}; color:{fg}; border:1px solid {border}; '
        f'padding:3px 10px; border-radius:999px; font-size:12px; font-weight:500;">{safe}</span>'
    )


def render_sidebar(active_page: str = "Service Requests", db_connected: bool = True) -> None:
    """Renders the clean SaaS navigation sidebar while preserving session_state keys."""
    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 4px 0 14px 0; border-bottom: 1px solid #2A2E3B; margin-bottom: 14px;">
                <div style="font-size: 18px; font-weight: 700; color: #F8FAFC;">🛠️ RepairDesk</div>
                <div style="font-size: 12px; color: #94A3B8; margin-top: 2px;">Service &amp; Repair Suite</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        for label, icon in NAV_ITEMS:
            is_active = label == active_page
            btn_type = "primary" if is_active else "secondary"
            if st.button(f"{icon}  {label}", key=f"nav_{label}", use_container_width=True, type=btn_type):
                st.session_state["active_page"] = label
                st.rerun()

        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)

        if str(st.query_params.get("dev", "")).strip() == "1":
            st.markdown(
                "<div style='font-size:11px; color:#64748B; margin-bottom:8px;'>Screenshot Checkpoint: S_Requests.png</div>",
                unsafe_allow_html=True,
            )

        dot_cls = "dot-green" if db_connected else "dot-red"
        db_text = "Database connected" if db_connected else "Disconnected"
        st.markdown(
            f'<div class="pill" style="margin-bottom: 12px;"><span class="{dot_cls}"></span>{db_text}</div>',
            unsafe_allow_html=True,
        )

        user_name = (
            st.session_state.get("user_name")
            or st.session_state.get("full_name")
            or st.session_state.get("username")
            or "User"
        )
        role = st.session_state.get("role") or st.session_state.get("user_role") or "Member"
        parts = [p[0].upper() for p in str(user_name).split() if p]
        initials = "".join(parts[:2]) or "U"

        st.markdown(
            f"""
            <div style="background:#1A1D27; border:1px solid #2A2E3B; border-radius:12px; padding:10px 12px; margin-bottom:10px;">
                <div style="display:flex; align-items:center; gap:10px;">
                    <div class="avatar-circle">{initials}</div>
                    <div style="min-width:0; flex:1;">
                        <div style="font-size:13px; font-weight:600; color:#F8FAFC; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{user_name}</div>
                        <div style="margin-top:3px;">{badge(str(role), "neutral")}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("Sign out", key="sidebar_sign_out", use_container_width=True):
            for k in ("authenticated", "is_logged_in", "user_id", "role", "user_role", "user_name", "username"):
                if k in st.session_state:
                    st.session_state[k] = False if k in ("authenticated", "is_logged_in") else None
            st.rerun()