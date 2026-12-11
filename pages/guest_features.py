from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

CATALOG: dict[str, Any] = {
    "devices": [
        {
            "icon": "❄️",
            "title": "Air Conditioner",
            "subtitle": "Not cooling, gas leak, noisy compressor",
        },
        {
            "icon": "🧊",
            "title": "Refrigerator",
            "subtitle": "Weak cooling, frost buildup, compressor fault",
        },
        {
            "icon": "🫧",
            "title": "Washing Machine",
            "subtitle": "Drum not spinning, drainage issue, vibration",
        },
        {
            "icon": "📺",
            "title": "Television",
            "subtitle": "No display, sound without picture, power fault",
        },
        {
            "icon": "💻",
            "title": "Laptop",
            "subtitle": "Battery drain, charging port, display or board issue",
        },
        {
            "icon": "📡",
            "title": "Microwave",
            "subtitle": "Not heating, turntable stuck, keypad fault",
        },
        {
            "icon": "💧",
            "title": "Water Purifier",
            "subtitle": "Slow flow, filter replacement, leak or pump fault",
        },
        {
            "icon": "🔌",
            "title": "Other appliances",
            "subtitle": "Home & small electronics fault inspection",
        },
    ],
    "repair_services": [
        {
            "icon": "🔍",
            "title": "Diagnosis & inspection",
            "subtitle": "Fault isolation, testing, and clear repair estimate",
            "typical_time": "Same day",
        },
        {
            "icon": "🧩",
            "title": "Component replacement",
            "subtitle": "Swapping worn modules, boards, or mechanical parts",
            "typical_time": "1 to 3 days",
        },
        {
            "icon": "🌡️",
            "title": "Gas refill & servicing",
            "subtitle": "Leak check, vacuuming, and refrigerant charging",
            "typical_time": "Same day",
        },
        {
            "icon": "💻",
            "title": "Software / firmware fixes",
            "subtitle": "OS recovery, system updates, and driver cleanup",
            "typical_time": "Same day",
        },
        {
            "icon": "📐",
            "title": "Installation & uninstallation",
            "subtitle": "Safe mounting, hookup, or appliance removal",
            "typical_time": "Same day",
        },
        {
            "icon": "🛡️",
            "title": "Preventive maintenance",
            "subtitle": "Routine cleaning and performance tune-ups",
            "typical_time": "Same day",
        },
        {
            "icon": "📄",
            "title": "In-warranty repairs",
            "subtitle": "Eligible coverage verification and service handling",
            "typical_time": "1 to 3 days",
        },
    ],
    "technicians": [
        {
            "icon": "🔌",
            "title": "General Electronics",
            "subtitle": "Handles multi-category diagnostics and core home electronics.",
            "devices": ["Television", "Microwave", "Water Purifier", "Other appliances"],
        },
        {
            "icon": "❄️",
            "title": "Cooling & HVAC",
            "subtitle": "Handles thermal, airflow, and refrigeration diagnostics.",
            "devices": ["Air Conditioner", "Refrigerator"],
        },
        {
            "icon": "🫧",
            "title": "Washing Machine & Kitchen Appliances",
            "subtitle": "Handles drum, motor, sensor, and kitchen appliance repairs.",
            "devices": ["Washing Machine", "Microwave", "Water Purifier"],
        },
        {
            "icon": "💻",
            "title": "Laptop & Computing",
            "subtitle": "Handles power, display, storage, and system troubleshooting.",
            "devices": ["Laptop"],
        },
    ],
    "trust_points": [
        "✔ Skilled and verified",
        "✔ Jobs matched to specialization",
        "✔ Live repair status updates",
    ],
    "spare_parts": [
        {
            "icon": "⚙️",
            "title": "Compressors",
            "subtitle": "Cooling unit replacement for refrigeration systems.",
            "used_for": "Air Conditioner, Refrigerator",
        },
        {
            "icon": "circuit",
            "title": "Control boards (PCB)",
            "subtitle": "Electronic power and logic control assemblies.",
            "used_for": "Air Conditioner, Washing Machine, Television",
        },
        {
            "icon": "🔄",
            "title": "Motors",
            "subtitle": "Drive, fan, and circulation motor assemblies.",
            "used_for": "Washing Machine, Air Conditioner, Refrigerator",
        },
        {
            "icon": "🖥️",
            "title": "Display panels",
            "subtitle": "Screen and visual output assemblies.",
            "used_for": "Television, Laptop",
        },
        {
            "icon": "🧪",
            "title": "Filters & membranes",
            "subtitle": "Filtration media for clean water and air flow.",
            "used_for": "Water Purifier, Air Conditioner",
        },
        {
            "icon": "📡",
            "title": "Thermostats & sensors",
            "subtitle": "Temperature, level, and safety sensing parts.",
            "used_for": "Refrigerator, Air Conditioner, Washing Machine",
        },
        {
            "icon": "💨",
            "title": "Gas & refrigerants",
            "subtitle": "Approved cooling refrigerants for sealed systems.",
            "used_for": "Air Conditioner, Refrigerator",
        },
        {
            "icon": "🔗",
            "title": "Belts, hoses & seals",
            "subtitle": "Mechanical drive belts, inlet/drain hoses, and gaskets.",
            "used_for": "Washing Machine, Refrigerator, Water Purifier",
        },
        {
            "icon": "🔋",
            "title": "Batteries & adapters",
            "subtitle": "Replacement cells and regulated power adapters.",
            "used_for": "Laptop",
        },
    ],
    "parts_note": "We use quality-checked spare parts. Parts and charges are shown clearly in your invoice.",
    "customer_demo": {
        "categories": [
            "Air Conditioner",
            "Refrigerator",
            "Washing Machine",
            "Television",
            "Laptop",
            "Microwave",
            "Water Purifier",
            "Other appliances",
        ],
        "issue_types": [
            "Cooling / Heating Issue",
            "Power / No Display",
            "Noise or Vibration",
            "Water Leakage / Drainage",
            "Battery / Charging Fault",
            "Software / Sensor Error",
        ],
        "priorities": ["Low", "Normal", "Urgent"],
        "time_windows": [
            "09:00 AM – 12:00 PM",
            "12:00 PM – 03:00 PM",
            "03:00 PM – 06:00 PM",
            "06:00 PM – 08:30 PM",
        ],
        "stages": [
            "Requested",
            "Technician assigned",
            "Diagnosing",
            "Repairing",
            "Completed",
        ],
    },
    "technician_open_jobs": [
        {
            "job_id": "JOB-DEMO-201",
            "device": "Air Conditioner",
            "issue": "Not cooling, gas leak, noisy compressor",
            "area": "Alkapuri, Vadodara",
            "specialization": "Cooling & HVAC",
            "priority": "Urgent",
            "slot": "Today, 03:00 PM – 05:00 PM",
        },
        {
            "job_id": "JOB-DEMO-202",
            "device": "Laptop",
            "issue": "Battery drain, charging port, display or board issue",
            "area": "Navrangpura, Ahmedabad",
            "specialization": "Laptop & Computing",
            "priority": "Normal",
            "slot": "Today, 05:00 PM – 07:00 PM",
        },
        {
            "job_id": "JOB-DEMO-203",
            "device": "Washing Machine",
            "issue": "Drum not spinning, drainage issue, vibration",
            "area": "Adajan, Surat",
            "specialization": "Washing Machine & Kitchen Appliances",
            "priority": "High",
            "slot": "Tomorrow, 10:00 AM – 12:00 PM",
        },
        {
            "job_id": "JOB-DEMO-204",
            "device": "Television",
            "issue": "No display, sound without picture, power fault",
            "area": "Kothrud, Pune",
            "specialization": "General Electronics",
            "priority": "Normal",
            "slot": "Tomorrow, 01:00 PM – 03:00 PM",
        },
        {
            "job_id": "JOB-DEMO-205",
            "device": "Refrigerator",
            "issue": "Weak cooling, frost buildup, compressor fault",
            "area": "Vaishali Nagar, Jaipur",
            "specialization": "Cooling & HVAC",
            "priority": "Urgent",
            "slot": "Tomorrow, 04:00 PM – 06:00 PM",
        },
    ],
}

EXPLORE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
    --bg-canvas: #0F1117;
    --bg-surface: #1A1D27;
    --bg-elevated: #222634;
    --border-subtle: #2A2E3B;
    --accent: #4F8CFF;
    --accent-tint: rgba(79, 140, 255, 0.14);
    --amber: #F59E0B;
    --amber-tint: rgba(245, 158, 11, 0.16);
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

/* Main container top padding tuned so the guest bar sits cleanly at the top */
.block-container {
    padding-top: 0.45rem !important;
    padding-bottom: 2rem !important;
}

.guest-gap {
    margin-bottom: 24px;
}

.guest-title {
    font-size: 28px;
    font-weight: 600;
    color: var(--text-primary);
    letter-spacing: -0.02em;
    margin: 0;
    line-height: 1.2;
}

.guest-subtitle {
    font-size: 13.5px;
    color: var(--text-muted);
    margin: 4px 0 0 0;
}

.guest-section-title {
    font-size: 22px;
    font-weight: 600;
    color: var(--text-primary);
    margin: 0;
    line-height: 1.25;
}

.guest-topbar {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 8px 16px;
    margin-bottom: 16px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.28);
}

.offer-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.26);
    min-height: 148px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

.offer-icon {
    width: 34px;
    height: 34px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.35);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 15px;
    flex-shrink: 0;
}

.offer-title {
    font-size: 15px;
    font-weight: 600;
    color: var(--text-primary);
    margin: 0;
}

.offer-line {
    font-size: 13px;
    color: var(--text-muted);
    margin-top: 6px;
    line-height: 1.45;
}

.offer-meta {
    font-size: 12px;
    color: var(--text-secondary);
    margin-top: 8px;
}

.offer-chip {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 500;
    background: var(--bg-elevated);
    border: 1px solid var(--border-subtle);
    color: var(--text-secondary);
    margin-right: 5px;
    margin-top: 6px;
}

.guest-cta-band {
    background: linear-gradient(135deg, #161B2B 0%, #1C233B 100%);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 20px 24px;
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.3);
}

/* Guest sidebar tuned to fit cleanly at 1366x768 without scrolling */
[data-testid="stSidebar"] {
    background-color: #131620 !important;
    border-right: 1px solid var(--border-subtle) !important;
}

[data-testid="stSidebar"] .block-container {
    padding-top: 0.75rem !important;
    padding-bottom: 0.75rem !important;
}

[data-testid="stSidebar"] hr {
    margin: 0.65rem 0 !important;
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


def _inject_explore_css() -> None:
    """Injects the dark stylesheet and layout spacing for the Guest Explore experience."""
    st.markdown(EXPLORE_CSS, unsafe_allow_html=True)


def _ensure_guest_session() -> bool:
    """Verifies the active session role is Guest and initializes session-only demo state."""
    if st.session_state.get("auth_user") is None:
        st.session_state["auth_user"] = {
            "role": "Guest",
            "display_name": "Guest",
            "customer_id": None,
            "technician_id": None,
        }
    if str((st.session_state.get("auth_user") or {}).get("role", "")) != "Guest":
        return False

    st.session_state.setdefault("guest_view", "explore")
    st.session_state.setdefault("guest_demo_step", 1)
    st.session_state.setdefault("guest_demo_draft", {})
    st.session_state.setdefault("guest_demo_requests", [])
    st.session_state.setdefault("guest_demo_jobs", [])
    return True


def _reset_guest_demo() -> None:
    """Resets ephemeral session-only guest demo requests and picked demo jobs."""
    st.session_state["guest_demo_step"] = 1
    st.session_state["guest_demo_draft"] = {}
    st.session_state["guest_demo_requests"] = []
    st.session_state["guest_demo_jobs"] = []
    st.toast("Demo state reset")


def _sign_in_redirect(preselect_role: str | None = None) -> None:
    """Clears the Guest session and returns to the Sign In page."""
    if preselect_role:
        st.session_state["signin_role_preselect"] = preselect_role
    st.session_state["auth_user"] = None
    st.session_state["guest_view"] = "explore"
    st.rerun()


def render_guest_sidebar() -> None:
    """Renders a single Guest sidebar with Explore, Guest badge, and Sign in button."""
    if not _ensure_guest_session():
        return

    with st.sidebar:
        st.markdown(
            """
            <div style="padding:2px 0 10px 0;border-bottom:1px solid #2A2E3B;margin-bottom:10px;">
                <div style="font-size:16px;font-weight:700;color:#F8FAFC;">🛠️ RepairDesk</div>
                <div style="font-size:12px;color:#94A3B8;">Service &amp; Repair Management</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button(
            "🏠  Explore",
            key="guest_sidebar_explore",
            type="primary",
            use_container_width=True,
        ):
            st.session_state["guest_view"] = "explore"
            st.rerun()

        if st.query_params.get("dev") == "1":
            st.caption("Checkpoint: `Guest_Explore`")

        st.divider()

        st.markdown(
            """
            <div style="background:#1A1D27;border:1px solid #2A2E3B;border-radius:10px;padding:10px 12px;margin-bottom:10px;">
                <div style="display:flex;align-items:center;gap:10px;">
                    <div style="width:34px;height:34px;border-radius:999px;background:#222634;border:1px solid #2A2E3B;color:#E2E8F0;font-weight:700;font-size:13px;display:flex;align-items:center;justify-content:center;">G</div>
                    <div>
                        <div style="font-size:13px;font-weight:600;color:#F8FAFC;">Guest</div>
                        <span style="display:inline-block;margin-top:3px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:rgba(245,158,11,0.16);color:#FCD34D;border:1px solid rgba(245,158,11,0.38);">Preview mode</span>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("Sign in", key="guest_sidebar_signin", type="primary", use_container_width=True):
            _sign_in_redirect()


def _render_guest_topbar() -> None:
    """Renders the top preview bar with Sign in and Create account actions."""
    st.markdown('<div class="guest-topbar">', unsafe_allow_html=True)
    left_c, right_c = st.columns([3.2, 1.35], vertical_alignment="center")
    with left_c:
        st.markdown(
            '<span style="font-size:13.5px;font-weight:500;color:#E2E8F0;">👀 You\'re previewing RepairDesk as a guest</span>',
            unsafe_allow_html=True,
        )
    with right_c:
        b1, b2 = st.columns(2)
        if b1.button("Sign in", key="guest_bar_signin", use_container_width=True):
            _sign_in_redirect()
        if b2.button("Create account", key="guest_bar_create", type="primary", use_container_width=True):
            _sign_in_redirect(preselect_role="Customer")
    st.markdown("</div>", unsafe_allow_html=True)


def _render_what_we_offer() -> None:
    """Renders the 4-tab 'What we offer' catalog grid from CATALOG."""
    st.markdown(
        '<h2 class="guest-section-title">What we offer</h2>'
        '<p class="guest-subtitle">Everything RepairDesk covers, from the devices we fix to the parts we use.</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "📦 Devices we repair",
            "🔧 Repair services",
            "🧑‍🔧 Our technicians",
            "⚙️ Spare parts we use",
        ]
    )

    with tab1:
        devices = CATALOG["devices"]
        for i in range(0, len(devices), 3):
            cols = st.columns(3, gap="medium")
            for idx, col in enumerate(cols):
                if i + idx >= len(devices):
                    continue
                item = devices[i + idx]
                with col:
                    st.markdown(
                        f"""
                        <div class="offer-card">
                            <div>
                                <div style="display:flex;align-items:center;gap:10px;">
                                    <div class="offer-icon">{item['icon']}</div>
                                    <div class="offer-title">{item['title']}</div>
                                </div>
                                <div class="offer-line">{item['subtitle']}</div>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    with tab2:
        services = CATALOG["repair_services"]
        for i in range(0, len(services), 3):
            cols = st.columns(3, gap="medium")
            for idx, col in enumerate(cols):
                if i + idx >= len(services):
                    continue
                item = services[i + idx]
                with col:
                    st.markdown(
                        f"""
                        <div class="offer-card">
                            <div>
                                <div style="display:flex;align-items:center;gap:10px;">
                                    <div class="offer-icon">{item['icon']}</div>
                                    <div class="offer-title">{item['title']}</div>
                                </div>
                                <div class="offer-line">{item['subtitle']}</div>
                            </div>
                            <div class="offer-meta">Typical time: <strong>{item['typical_time']}</strong></div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    with tab3:
        tech_types = CATALOG["technicians"]
        for i in range(0, len(tech_types), 3):
            cols = st.columns(3, gap="medium")
            for idx, col in enumerate(cols):
                if i + idx >= len(tech_types):
                    continue
                item = tech_types[i + idx]
                chips_html = "".join(f'<span class="offer-chip">{d}</span>' for d in item["devices"])
                with col:
                    st.markdown(
                        f"""
                        <div class="offer-card">
                            <div>
                                <div style="display:flex;align-items:center;gap:10px;">
                                    <div class="offer-icon">{item['icon']}</div>
                                    <div class="offer-title">{item['title']}</div>
                                </div>
                                <div class="offer-line">{item['subtitle']}</div>
                            </div>
                            <div>{chips_html}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
        t_cols = st.columns(3, gap="medium")
        for idx, tp in enumerate(CATALOG["trust_points"]):
            t_cols[idx].markdown(
                f'<div style="font-size:13px;font-weight:600;color:#CBD5E1;padding:8px 12px;background:#1A1D27;border:1px solid #2A2E3B;border-radius:10px;">{tp}</div>',
                unsafe_allow_html=True,
            )

    with tab4:
        parts = CATALOG["spare_parts"]
        for i in range(0, len(parts), 3):
            cols = st.columns(3, gap="medium")
            for idx, col in enumerate(cols):
                if i + idx >= len(parts):
                    continue
                item = parts[i + idx]
                icon_display = "⚡" if item["icon"] == "circuit" else item["icon"]
                with col:
                    st.markdown(
                        f"""
                        <div class="offer-card">
                            <div>
                                <div style="display:flex;align-items:center;gap:10px;">
                                    <div class="offer-icon">{icon_display}</div>
                                    <div class="offer-title">{item['title']}</div>
                                </div>
                                <div class="offer-line">{item['subtitle']}</div>
                            </div>
                            <div class="offer-meta">Used for: <strong>{item['used_for']}</strong></div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
        st.caption(CATALOG["parts_note"])


def _render_customer_demo() -> None:
    """3-step interactive customer request demo stored strictly in st.session_state."""
    st.markdown(
        '<h1 class="guest-title">Try as Customer: Place a Request</h1>'
        '<p class="guest-subtitle">Demo only — requests stay in your current session</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    c_back, c_rst, _ = st.columns([1.2, 1.0, 3.0], vertical_alignment="center")
    if c_back.button("← Back to Explore", key="demo_c_back"):
        st.session_state["guest_view"] = "explore"
        st.rerun()
    if c_rst.button("Reset demo", key="demo_c_reset"):
        _reset_guest_demo()
        st.rerun()

    step = int(st.session_state.get("guest_demo_step", 1))
    draft: dict[str, Any] = dict(st.session_state.get("guest_demo_draft", {}))
    cfg = CATALOG["customer_demo"]

    st.progress(step / 3, text=f"Step {step} of 3")

    if step == 1:
        with st.form("guest_step1_form"):
            st.subheader("Step 1 of 3 — Device")
            cat = st.selectbox(
                "Category",
                options=cfg["categories"],
                index=cfg["categories"].index(draft["category"]) if draft.get("category") in cfg["categories"] else 0,
            )
            brand = st.text_input("Brand", value=draft.get("brand", ""), placeholder="e.g., LG, Samsung, Dell")
            model = st.text_input("Model", value=draft.get("model", ""), placeholder="e.g., Inverter Split 1.5T")
            if st.form_submit_button("Next", type="primary"):
                if not brand.strip() or not model.strip():
                    st.error("Please enter both brand and model.")
                else:
                    draft.update({"category": cat, "brand": brand.strip(), "model": model.strip()})
                    st.session_state["guest_demo_draft"] = draft
                    st.session_state["guest_demo_step"] = 2
                    st.rerun()

    elif step == 2:
        with st.form("guest_step2_form"):
            st.subheader("Step 2 of 3 — Issue")
            issue_type = st.selectbox(
                "Issue type",
                options=cfg["issue_types"],
                index=cfg["issue_types"].index(draft["issue_type"]) if draft.get("issue_type") in cfg["issue_types"] else 0,
            )
            description = st.text_area("Description", value=draft.get("description", ""), placeholder="Describe the issue...")
            priority = st.selectbox(
                "Priority",
                options=cfg["priorities"],
                index=cfg["priorities"].index(draft["priority"]) if draft.get("priority") in cfg["priorities"] else 1,
            )
            d_c, t_c = st.columns(2)
            p_date = d_c.date_input("Preferred date", value=date.today() + timedelta(days=1))
            p_slot = t_c.selectbox(
                "Time window",
                options=cfg["time_windows"],
                index=cfg["time_windows"].index(draft["pref_slot"]) if draft.get("pref_slot") in cfg["time_windows"] else 0,
            )
            b1, b2 = st.columns(2)
            if b1.form_submit_button("Back"):
                st.session_state["guest_demo_step"] = 1
                st.rerun()
            if b2.form_submit_button("Next", type="primary"):
                if not description.strip():
                    st.error("Please enter a description.")
                else:
                    draft.update(
                        {
                            "issue_type": issue_type,
                            "description": description.strip(),
                            "priority": priority,
                            "pref_date": p_date.isoformat(),
                            "pref_slot": p_slot,
                        }
                    )
                    st.session_state["guest_demo_draft"] = draft
                    st.session_state["guest_demo_step"] = 3
                    st.rerun()

    else:
        st.subheader("Step 3 of 3 — Review & submit")
        with st.container(border=True):
            st.markdown(
                f"**Device:** {draft.get('category', '—')} • {draft.get('brand', '—')} {draft.get('model', '—')}<br/>"
                f"**Issue:** {draft.get('issue_type', '—')} ({draft.get('priority', 'Normal')})<br/>"
                f"**Description:** {draft.get('description', '—')}<br/>"
                f"**Preferred Slot:** {draft.get('pref_date', '—')} • {draft.get('pref_slot', '—')}",
                unsafe_allow_html=True,
            )
        st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
        b_back, b_place = st.columns([1, 1.5])
        if b_back.button("Back", key="demo_step3_back"):
            st.session_state["guest_demo_step"] = 2
            st.rerun()
        if b_place.button("Place request", key="demo_place_req", type="primary", use_container_width=True):
            reqs = list(st.session_state.get("guest_demo_requests", []))
            req_id = f"DEMO-{1042 + len(reqs)}"
            reqs.insert(
                0,
                {
                    "Request ID": req_id,
                    "Device": f"{draft.get('category', 'Device')} • {draft.get('brand', '')} {draft.get('model', '')}".strip(),
                    "Issue": draft.get("issue_type", "General Issue"),
                    "Priority": draft.get("priority", "Normal"),
                    "Estimated Visit": f"{draft.get('pref_date', '')} • {draft.get('pref_slot', '')}",
                    "Status": "Requested",
                },
            )
            st.session_state["guest_demo_requests"] = reqs
            st.session_state["guest_demo_step"] = 1
            st.session_state["guest_demo_draft"] = {}
            st.toast("Demo request placed")
            st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
    reqs = st.session_state.get("guest_demo_requests", [])
    if reqs:
        latest = reqs[0]
        st.success(f"Request **{latest['Request ID']}** created — Estimated visit: **{latest['Estimated Visit']}**")
        tracker = "  →  ".join(
            f"✅ **{st_name}**" if i == 0 else f"○ {st_name}"
            for i, st_name in enumerate(cfg["stages"])
        )
        st.markdown(f"**Status tracker:** {tracker}")

    st.subheader("My demo requests")
    if not reqs:
        st.info("You haven't placed a demo request yet")
    else:
        st.dataframe(pd.DataFrame(reqs), use_container_width=True, hide_index=True)

    st.warning("This was a demo, nothing was saved. Sign in as a Customer to place a real request.")
    if st.button("Sign in as Customer", key="demo_c_signin_cta", type="primary"):
        _sign_in_redirect(preselect_role="Customer")


def _render_technician_demo() -> None:
    """Interactive technician demo job board & workflow stepper stored strictly in st.session_state."""
    st.markdown(
        '<h1 class="guest-title">Try as Technician: Job Board</h1>'
        '<p class="guest-subtitle">Demo only — picked jobs stay in your current session</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    t_back, t_rst, _ = st.columns([1.2, 1.0, 3.0], vertical_alignment="center")
    if t_back.button("← Back to Explore", key="demo_t_back"):
        st.session_state["guest_view"] = "explore"
        st.rerun()
    if t_rst.button("Reset demo", key="demo_t_reset"):
        _reset_guest_demo()
        st.rerun()

    board_jobs = CATALOG["technician_open_jobs"]
    my_jobs = list(st.session_state.get("guest_demo_jobs", []))
    picked_ids = {j["job_id"] for j in my_jobs}

    tab_board, tab_my = st.tabs(["Job board", f"My jobs ({len(my_jobs)})"])

    with tab_board:
        specs = ["All"] + sorted({j["specialization"] for j in board_jobs})
        prios = ["All", "Low", "Normal", "High", "Urgent"]
        f1, f2 = st.columns(2)
        s_val = f1.selectbox("Specialization", specs, key="demo_t_spec")
        p_val = f2.selectbox("Priority", prios, key="demo_t_prio")

        available = [
            j for j in board_jobs
            if j["job_id"] not in picked_ids
            and (s_val == "All" or j["specialization"] == s_val)
            and (p_val == "All" or j["priority"] == p_val)
        ]

        if not available:
            st.info("No open demo jobs match the current filter.")
        else:
            for job in available:
                with st.container(border=True):
                    c1, c2 = st.columns([3.5, 1.1], vertical_alignment="center")
                    with c1:
                        st.markdown(
                            f"**{job['job_id']} • {job['device']}** • Priority: **{job['priority']}**<br/>"
                            f"<span style='color:#CBD5E1;font-size:13px;'>{job['issue']}</span><br/>"
                            f"<span style='color:#94A3B8;font-size:12px;'>Area: {job['area']} • Slot: {job['slot']}</span>",
                            unsafe_allow_html=True,
                        )
                    with c2:
                        if st.button("Pick this job", key=f"pick_{job['job_id']}", type="primary", use_container_width=True):
                            my_jobs.append({**job, "status": "🟡 Assigned"})
                            st.session_state["guest_demo_jobs"] = my_jobs
                            st.toast("Job picked")
                            st.rerun()

    with tab_my:
        if not my_jobs:
            st.info("You haven't picked any demo jobs yet.")
        else:
            for idx, job in enumerate(my_jobs):
                cur_st = job.get("status", "🟡 Assigned")
                with st.container(border=True):
                    st.markdown(
                        f"**{job['job_id']} • {job['device']}** • Status: **{cur_st}**<br/>"
                        f"<span style='color:#94A3B8;font-size:12.5px;'>Area: {job['area']} • {job['issue']}</span>",
                        unsafe_allow_html=True,
                    )
                    b1, b2, b3 = st.columns(3)
                    if b1.button("Start diagnosis", key=f"t_diag_{idx}", use_container_width=True):
                        my_jobs[idx]["status"] = "🔵 In Progress"
                        st.session_state["guest_demo_jobs"] = my_jobs
                        st.rerun()
                    if b2.button("Start repair", key=f"t_rep_{idx}", use_container_width=True):
                        my_jobs[idx]["status"] = "🔵 In Progress"
                        st.session_state["guest_demo_jobs"] = my_jobs
                        st.rerun()
                    if b3.button("Mark completed", key=f"t_comp_{idx}", type="primary", use_container_width=True):
                        my_jobs[idx]["status"] = "🟢 Completed"
                        st.session_state["guest_demo_jobs"] = my_jobs
                        st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
    st.warning("This was a demo, nothing was saved. Sign in as a Technician to pick real jobs.")
    if st.button("Sign in as Technician", key="demo_t_signin_cta", type="primary"):
        _sign_in_redirect(preselect_role="Technician")


def render() -> None:
    """Main entry point for the Guest Explore view."""
    st.set_page_config(
        page_title="RepairDesk | Explore",
        page_icon="🛠️",
        layout="wide",
    )
    _inject_explore_css()

    if not _ensure_guest_session():
        st.warning("Guest view is only available when signed in as Guest.")
        return

    render_guest_sidebar()
    _render_guest_topbar()

    view = st.session_state.get("guest_view", "explore")
    if view == "customer_demo":
        _render_customer_demo()
        return
    if view == "technician_demo":
        _render_technician_demo()
        return

    h_l, h_r = st.columns([3.6, 1.0], vertical_alignment="center")
    with h_l:
        st.markdown(
            '<h1 class="guest-title">Explore RepairDesk</h1>'
            '<p class="guest-subtitle">See what you can do with each role. Try it free, no account needed.</p>',
            unsafe_allow_html=True,
        )
    with h_r:
        if st.button("Reset demo", key="explore_reset_demo", use_container_width=True):
            _reset_guest_demo()
            st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    r_left, r_right = st.columns(2, gap="medium")
    with r_left:
        with st.container(border=True):
            st.markdown(
                """
                <div style="font-size:18px;font-weight:700;color:#F8FAFC;margin-bottom:8px;">👤 I need a repair</div>
                <ul style="color:#CBD5E1;font-size:13.5px;line-height:1.7;padding-left:18px;margin-bottom:14px;">
                    <li>Book a repair in a minute</li>
                    <li>Track status live</li>
                    <li>Get GST invoices</li>
                </ul>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Try placing a request", key="explore_try_customer", type="primary", use_container_width=True):
                st.session_state["guest_view"] = "customer_demo"
                st.session_state["guest_demo_step"] = 1
                st.rerun()

    with r_right:
        with st.container(border=True):
            st.markdown(
                """
                <div style="font-size:18px;font-weight:700;color:#F8FAFC;margin-bottom:8px;">🧑‍🔧 I'm a technician</div>
                <ul style="color:#CBD5E1;font-size:13.5px;line-height:1.7;padding-left:18px;margin-bottom:14px;">
                    <li>See open jobs</li>
                    <li>Pick jobs that match your skills</li>
                    <li>Update repair status</li>
                </ul>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Try picking a job", key="explore_try_technician", type="primary", use_container_width=True):
                st.session_state["guest_view"] = "technician_demo"
                st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
    _render_what_we_offer()
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    st.markdown('<div class="guest-cta-band">', unsafe_allow_html=True)
    cta_l, cta_r = st.columns([2.2, 1.6], vertical_alignment="center")
    with cta_l:
        st.markdown(
            '<div style="font-size:18px;font-weight:700;color:#F8FAFC;">Ready to get started?</div>'
            '<div style="font-size:13px;color:#94A3B8;">Sign in with your role to manage live records and repairs.</div>',
            unsafe_allow_html=True,
        )
    with cta_r:
        b_c, b_t = st.columns(2)
        if b_c.button("Sign in as Customer", key="explore_cta_cust", type="primary", use_container_width=True):
            _sign_in_redirect(preselect_role="Customer")
        if b_t.button("Sign in as Technician", key="explore_cta_tech", type="primary", use_container_width=True):
            _sign_in_redirect(preselect_role="Technician")
    st.markdown("</div>", unsafe_allow_html=True)