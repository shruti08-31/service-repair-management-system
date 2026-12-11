from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

try:
    from utils.shared_ui import format_inr as _shared_format_inr
except Exception:
    _shared_format_inr = None


def format_inr(amount: Any, decimals: int = 0) -> str:
    """Formats INR amounts using Indian grouping (e.g., ₹13,29,185)."""
    if _shared_format_inr is not None:
        return _shared_format_inr(amount, decimals=decimals)
    val = float(amount or 0)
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


def badge(text: str, tone: str = "neutral") -> str:
    """Renders an inline pill badge in HTML."""
    palette = {
        "info": ("rgba(79, 140, 255, 0.15)", "#93C5FD", "rgba(79, 140, 255, 0.35)"),
        "success": ("rgba(34, 197, 94, 0.15)", "#86EFAC", "rgba(34, 197, 94, 0.35)"),
        "warning": ("rgba(245, 158, 11, 0.16)", "#FCD34D", "rgba(245, 158, 11, 0.38)"),
        "danger": ("rgba(239, 68, 68, 0.15)", "#FCA5A5", "rgba(239, 68, 68, 0.35)"),
        "neutral": ("#222634", "#CBD5E1", "#2A2E3B"),
    }
    bg, fg, border = palette.get(tone, palette["neutral"])
    return (
        f'<span style="display:inline-block;padding:2px 9px;border-radius:999px;'
        f'font-size:11.5px;font-weight:600;background:{bg};color:{fg};border:1px solid {border};">'
        f"{text}</span>"
    )


GUEST_CSS = """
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
    --amber-tint: rgba(245, 158, 11, 0.15);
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
    padding-top: 1.15rem !important;
    padding-bottom: 2.2rem !important;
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

.guest-topbar {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 10px 16px;
    margin-bottom: 18px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.28);
}

.guest-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 20px;
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.32);
    height: 100%;
}

.guest-icon-circle {
    width: 38px;
    height: 38px;
    border-radius: 999px;
    background: var(--accent-tint);
    border: 1px solid rgba(79, 140, 255, 0.38);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    flex-shrink: 0;
}

.guest-lock-pill {
    display: inline-block;
    padding: 2px 9px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    background: var(--amber-tint);
    color: #FCD34D;
    border: 1px solid rgba(245, 158, 11, 0.4);
}

.guest-sample-pill {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    background: rgba(79, 140, 255, 0.14);
    color: #93C5FD;
    border: 1px solid rgba(79, 140, 255, 0.35);
    vertical-align: middle;
    margin-left: 8px;
}

.guest-blurred-preview {
    opacity: 0.32;
    filter: blur(2px);
    pointer-events: none;
    user-select: none;
}

.guest-lock-overlay-card {
    background: var(--bg-surface);
    border: 1px solid var(--amber);
    border-radius: 12px;
    padding: 24px;
    max-width: 520px;
    margin: 16px auto;
    text-align: center;
    box-shadow: 0 16px 36px rgba(0, 0, 0, 0.5);
}

.guest-cta-band {
    background: linear-gradient(135deg, #161B2B 0%, #1C233B 100%);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 20px 24px;
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.3);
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
    """Injects the RepairDesk dark stylesheet for Guest mode."""
    st.markdown(GUEST_CSS, unsafe_allow_html=True)


# Single source of truth for all sample guest data (never touches SQL Server)
SAMPLE_DATA: dict[str, Any] = {
    "kpis": {
        "customers": 150,
        "products": 150,
        "requests": 200,
        "pending_repairs": 48,
        "completed_repairs": 102,
        "revenue_inr": 890954,
        "outstanding_inr": 273563,
    },
    "masked_customers": [
        {"ID": "#101", "Customer": "Customer ••••", "Phone": "+91 •••••• ••123", "Email": "c•••@••••.com", "City": "Vadodara", "Type": "Individual"},
        {"ID": "#102", "Customer": "Customer ••••", "Phone": "+91 •••••• ••456", "Email": "c•••@••••.com", "City": "Ahmedabad", "Type": "Business"},
        {"ID": "#103", "Customer": "Customer ••••", "Phone": "+91 •••••• ••789", "Email": "c•••@••••.com", "City": "Surat", "Type": "Individual"},
    ],
    "masked_products": [
        {"Product ID": "#201", "Device": "Air Conditioner", "Brand & Model": "Sample Split 1.5T", "Customer": "Customer ••••", "Warranty": "Active"},
        {"Product ID": "#202", "Device": "Laptop", "Brand & Model": "Sample Book Pro 15", "Customer": "Customer ••••", "Warranty": "Expired"},
        {"Product ID": "#203", "Device": "Washing Machine", "Brand & Model": "Sample FrontLoad 8kg", "Customer": "Customer ••••", "Warranty": "Active"},
    ],
    "masked_requests": [
        {"Request ID": "#301", "Customer": "Customer ••••", "Device": "Refrigerator", "Priority": "Urgent", "Status": "In Progress"},
        {"Request ID": "#302", "Customer": "Customer ••••", "Device": "Television", "Priority": "High", "Status": "Pending"},
        {"Request ID": "#303", "Customer": "Customer ••••", "Device": "Mobile Phone", "Priority": "Normal", "Status": "Completed"},
    ],
    "masked_technicians": [
        {"Tech ID": "#11", "Technician": "Tech ••••", "Specialization": "Refrigeration & AC", "Open Jobs": 3, "Completed": 24},
        {"Tech ID": "#12", "Technician": "Tech ••••", "Specialization": "Laptop & Mobile", "Open Jobs": 2, "Completed": 31},
        {"Tech ID": "#13", "Technician": "Tech ••••", "Specialization": "Washing Machine & Kitchen", "Open Jobs": 4, "Completed": 19},
    ],
    "masked_repairs": [
        {"Job ID": "#401", "Technician": "Tech ••••", "Customer": "Customer ••••", "Device": "Air Conditioner", "Status": "In Progress", "Labour": 850},
        {"Job ID": "#402", "Technician": "Tech ••••", "Customer": "Customer ••••", "Device": "Laptop", "Status": "Completed", "Labour": 650},
        {"Job ID": "#403", "Technician": "Tech ••••", "Customer": "Customer ••••", "Device": "Washing Machine", "Status": "Pending", "Labour": 900},
    ],
    "spare_parts": [
        {"Part Code": "SMP-AC-01", "Part Name": "Sample Inverter PCB", "Category": "Air Conditioner", "Stock": 3, "Unit Price INR": 4200},
        {"Part Code": "SMP-LP-02", "Part Name": "Sample 512GB NVMe SSD", "Category": "Laptop", "Stock": 14, "Unit Price INR": 3400},
        {"Part Code": "SMP-WM-03", "Part Name": "Sample Drum Drive Motor", "Category": "Washing Machine", "Stock": 2, "Unit Price INR": 4500},
    ],
    "masked_invoices": [
        {"Invoice No.": "SMP-INV-01", "Customer": "Customer ••••", "Phone": "+91 •••••• ••123", "Total INR": 6265, "Status": "Paid"},
        {"Invoice No.": "SMP-INV-02", "Customer": "Customer ••••", "Phone": "+91 •••••• ••456", "Total INR": 8342, "Status": "Partially Paid"},
        {"Invoice No.": "SMP-INV-03", "Customer": "Customer ••••", "Phone": "+91 •••••• ••789", "Total INR": 5841, "Status": "Unpaid"},
    ],
    "monthly_sample": pd.DataFrame(
        {
            "Month": ["Jul", "Aug", "Sep", "Oct"],
            "RevenueINR": [195000, 224000, 248000, 223954],
        }
    ),
    "customer_demo": {
        "categories": ["Air Conditioner", "Refrigerator", "Washing Machine", "TV", "Laptop", "Other"],
        "issue_types": [
            "Cooling / Heating Issue",
            "Power / No Display",
            "Noise or Vibration",
            "Water Leakage / Drainage",
            "Battery / Charging Fault",
            "Software / Sensor Error",
        ],
        "priorities": ["Low", "Normal", "Urgent"],
        "time_windows": ["09:00 AM – 12:00 PM", "12:00 PM – 03:00 PM", "03:00 PM – 06:00 PM", "06:00 PM – 08:30 PM"],
        "stages": ["Requested", "Technician assigned", "Diagnosing", "Repairing", "Completed"],
    },
    "technician_open_jobs": [
        {
            "job_id": "JOB-DEMO-201",
            "device": "Split AC 1.5T",
            "issue": "Low cooling and indoor coil frost buildup",
            "area": "Alkapuri, Vadodara",
            "specialization": "Refrigeration & AC",
            "priority": "Urgent",
            "slot": "Today, 03:00 PM – 05:00 PM",
            "labour_inr": 750,
        },
        {
            "job_id": "JOB-DEMO-202",
            "device": "15-inch Laptop",
            "issue": "Battery drains rapidly and charger disconnects",
            "area": "Navrangpura, Ahmedabad",
            "specialization": "Laptop & Mobile",
            "priority": "Normal",
            "slot": "Today, 05:00 PM – 07:00 PM",
            "labour_inr": 600,
        },
        {
            "job_id": "JOB-DEMO-203",
            "device": "Front-Load Washing Machine",
            "issue": "Drum stops spinning during rinse cycle",
            "area": "Adajan, Surat",
            "specialization": "Washing Machine & Kitchen",
            "priority": "High",
            "slot": "Tomorrow, 10:00 AM – 12:00 PM",
            "labour_inr": 850,
        },
        {
            "job_id": "JOB-DEMO-204",
            "device": "55-inch Smart TV",
            "issue": "Audio plays normally but screen stays dark",
            "area": "Kothrud, Pune",
            "specialization": "Television & Display",
            "priority": "Normal",
            "slot": "Tomorrow, 01:00 PM – 03:00 PM",
            "labour_inr": 700,
        },
        {
            "job_id": "JOB-DEMO-205",
            "device": "Double-Door Refrigerator",
            "issue": "Compressor clicks repeatedly without chilling",
            "area": "Vaishali Nagar, Jaipur",
            "specialization": "Refrigeration & AC",
            "priority": "Urgent",
            "slot": "Tomorrow, 04:00 PM – 06:00 PM",
            "labour_inr": 900,
        },
    ],
    "locked_modules": {
        "Dashboard": ("Operational KPIs, repair workload breakdown, monthly INR revenue, and performance charts.", "kpi"),
        "Customers": ("Customer directory, contact profiles, and linked product and service histories.", "customers"),
        "Products": ("Registered appliances, serial number lookup, warranty tracking, and service logs.", "products"),
        "Service Requests": ("Customer complaint intake, priority assignment, and live request status tracking.", "requests"),
        "Technicians": ("Technician roster, skill specializations, availability, and workload allocation.", "technicians"),
        "Repairs": ("Repair job execution, fault diagnosis, repair notes, labour charges, and job status.", "repairs"),
        "Spare Parts": ("Spare-parts stock levels, reorder alerts, pricing, and job-level part consumption.", "parts"),
        "Invoices": ("Itemised INR billing with GST calculation and Paid, Partially Paid, and Unpaid tracking.", "invoices"),
        "Reports": ("Analytical summaries across customers, technicians, monthly revenue, parts, and dues.", "reports"),
    },
}


def ensure_guest_session() -> bool:
    """Ensures the current session has role == 'Guest' and initializes ephemeral demo state."""
    if st.session_state.get("auth_user") is None:
        st.session_state["auth_user"] = {
            "role": "Guest",
            "display_name": "Guest",
            "customer_id": None,
            "technician_id": None,
        }
    role = str((st.session_state.get("auth_user") or {}).get("role", ""))
    if role != "Guest":
        return False

    st.session_state.setdefault("guest_view", "explore")
    st.session_state.setdefault("guest_locked_module", "Dashboard")
    st.session_state.setdefault("guest_demo_step", 1)
    st.session_state.setdefault("guest_demo_draft", {})
    st.session_state.setdefault("guest_demo_requests", [])
    st.session_state.setdefault("guest_demo_jobs", [])
    return True


def reset_guest_demo_state() -> None:
    """Clears all session-only guest demo requests and picked demo jobs."""
    st.session_state["guest_demo_step"] = 1
    st.session_state["guest_demo_draft"] = {}
    st.session_state["guest_demo_requests"] = []
    st.session_state["guest_demo_jobs"] = []
    st.toast("Demo state reset")


def go_to_sign_in(preselect_role: str | None = None) -> None:
    """Clears guest session state and returns to the Sign In screen."""
    if preselect_role:
        st.session_state["signin_role_preselect"] = preselect_role
    st.session_state["auth_user"] = None
    st.session_state.pop("guest_view", None)
    st.session_state.pop("guest_locked_module", None)
    st.rerun()


def render_guest_sidebar() -> None:
    """Renders the Guest sidebar with Explore, all 9 locked modules, and Guest footer."""
    if not ensure_guest_session():
        return

    active_view = st.session_state.get("guest_view", "explore")
    active_locked = st.session_state.get("guest_locked_module", "")

    with st.sidebar:
        st.markdown(
            """
            <div style="padding:4px 0 12px 0;border-bottom:1px solid #2A2E3B;margin-bottom:12px;">
                <div style="font-size:16px;font-weight:700;color:#F8FAFC;">🛠️ RepairDesk</div>
                <div style="font-size:12px;color:#94A3B8;">Service &amp; Repair Management</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        is_explore_active = active_view == "explore"
        if st.button(
            "🏠  Explore",
            key="guest_nav_explore",
            type="primary" if is_explore_active else "secondary",
            use_container_width=True,
        ):
            st.session_state["guest_view"] = "explore"
            st.rerun()

        modules_order = [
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

        for icon, mod_name in modules_order:
            is_mod_active = active_view == "locked" and active_locked == mod_name
            if st.button(
                f"{icon}  {mod_name}  🔒",
                key=f"guest_nav_{mod_name}",
                type="primary" if is_mod_active else "secondary",
                use_container_width=True,
            ):
                st.session_state["guest_view"] = "locked"
                st.session_state["guest_locked_module"] = mod_name
                st.rerun()

        if st.query_params.get("dev") == "1":
            st.caption("Checkpoint: `Guest_Explore_Mode`")

        st.divider()

        st.markdown(
            f"""
            <div style="background:#1A1D27;border:1px solid #2A2E3B;border-radius:10px;padding:10px 12px;margin-bottom:10px;">
                <div style="display:flex;align-items:center;gap:10px;">
                    <div style="width:34px;height:34px;border-radius:999px;background:#222634;border:1px solid #2A2E3B;color:#E2E8F0;font-weight:700;font-size:13px;display:flex;align-items:center;justify-content:center;">G</div>
                    <div>
                        <div style="font-size:13px;font-weight:600;color:#F8FAFC;">Guest</div>
                        <div style="margin-top:3px;">{badge("Preview mode", "warning")}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("Sign in", key="guest_sidebar_signin_btn", type="primary", use_container_width=True):
            go_to_sign_in()


def render_guest_topbar() -> None:
    """Renders the compact top preview bar across Guest screens."""
    st.markdown('<div class="guest-topbar">', unsafe_allow_html=True)
    left_c, right_c = st.columns([3.0, 1.4], vertical_alignment="center")
    with left_c:
        st.markdown(
            '<span style="font-size:13.5px;font-weight:500;color:#E2E8F0;">👀 You\'re previewing RepairDesk as a guest</span>',
            unsafe_allow_html=True,
        )
    with right_c:
        b1, b2 = st.columns(2)
        if b1.button("Sign in", key="guest_top_signin_btn", use_container_width=True):
            go_to_sign_in()
        if b2.button("Create account", key="guest_top_create_btn", type="primary", use_container_width=True):
            go_to_sign_in(preselect_role="Customer")
    st.markdown("</div>", unsafe_allow_html=True)


def render_locked_module_preview(module_name: str) -> None:
    """Renders a blurred sample preview with a centered lock card for any of the 9 modules."""
    if not ensure_guest_session():
        return

    desc, kind = SAMPLE_DATA["locked_modules"].get(
        module_name, ("Sign in to access full module workflows and records.", "kpi")
    )

    st.markdown(
        f'<h1 class="guest-title">{module_name}<span class="guest-sample-pill">Sample data</span></h1>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    st.markdown('<div class="guest-blurred-preview">', unsafe_allow_html=True)
    k1, k2, k3 = st.columns(3)
    k1.metric("Sample Customers", f"{SAMPLE_DATA['kpis']['customers']}")
    k2.metric("Sample Requests", f"{SAMPLE_DATA['kpis']['requests']}")
    k3.metric("Sample Revenue (INR)", f"{format_inr(SAMPLE_DATA['kpis']['revenue_inr'])} (Sample data)")

    sample_map = {
        "customers": SAMPLE_DATA["masked_customers"],
        "products": SAMPLE_DATA["masked_products"],
        "requests": SAMPLE_DATA["masked_requests"],
        "technicians": SAMPLE_DATA["masked_technicians"],
        "repairs": SAMPLE_DATA["masked_repairs"],
        "parts": SAMPLE_DATA["spare_parts"],
        "invoices": SAMPLE_DATA["masked_invoices"],
        "reports": SAMPLE_DATA["masked_invoices"],
    }
    if kind in sample_map:
        st.dataframe(pd.DataFrame(sample_map[kind]), use_container_width=True, hide_index=True)
    else:
        st.bar_chart(SAMPLE_DATA["monthly_sample"].set_index("Month"))
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        f"""
        <div class="guest-lock-overlay-card">
            <div style="margin-bottom:8px;">{badge("🔒 Available after sign in", "warning")}</div>
            <div style="font-size:18px;font-weight:700;color:#F8FAFC;margin-bottom:6px;">{module_name}</div>
            <div style="font-size:13.5px;color:#94A3B8;margin-bottom:14px;">{desc}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    lc1, lc2, lc3 = st.columns([1.2, 1.0, 1.2])
    with lc2:
        act1, act2 = st.columns(2)
        if act1.button("Sign in", key=f"lock_signin_{module_name}", use_container_width=True):
            go_to_sign_in()
        if act2.button("Create account", key=f"lock_create_{module_name}", type="primary", use_container_width=True):
            go_to_sign_in(preselect_role="Customer")


def render_customer_demo() -> None:
    """Interactive 3-step guest demo for placing a simulated service request in session_state."""
    if not ensure_guest_session():
        return

    st.markdown(
        '<h1 class="guest-title">Try as Customer: Place a Service Request<span class="guest-sample-pill">Sample data</span></h1>'
        '<p class="guest-subtitle">Interactive demo only — requests stay in your current browser session</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    top_a, top_b, _ = st.columns([1.2, 1.0, 3.0], vertical_alignment="center")
    if top_a.button("← Back to Explore", key="cust_demo_back"):
        st.session_state["guest_view"] = "explore"
        st.rerun()
    if top_b.button("Reset demo", key="cust_demo_reset"):
        reset_guest_demo_state()
        st.rerun()

    step = int(st.session_state.get("guest_demo_step", 1))
    draft: dict[str, Any] = dict(st.session_state.get("guest_demo_draft", {}))
    demo_cfg = SAMPLE_DATA["customer_demo"]

    st.progress(step / 3, text=f"Step {step} of 3")

    if step == 1:
        with st.form("guest_step1_form"):
            st.subheader("Step 1 of 3 — Device Details")
            cat = st.selectbox(
                "Device category",
                options=demo_cfg["categories"],
                index=demo_cfg["categories"].index(draft["category"]) if draft.get("category") in demo_cfg["categories"] else 0,
            )
            brand = st.text_input("Brand", value=draft.get("brand", ""), placeholder="e.g., LG, Samsung, Dell")
            model = st.text_input("Model", value=draft.get("model", ""), placeholder="e.g., Dual Inverter 1.5T")
            next_1 = st.form_submit_button("Next: Issue details", type="primary")

        if next_1:
            if not brand.strip() or not model.strip():
                st.error("Please enter both brand and model to continue.")
            else:
                draft.update({"category": cat, "brand": brand.strip(), "model": model.strip()})
                st.session_state["guest_demo_draft"] = draft
                st.session_state["guest_demo_step"] = 2
                st.rerun()

    elif step == 2:
        with st.form("guest_step2_form"):
            st.subheader("Step 2 of 3 — Issue & Slot")
            issue_type = st.selectbox(
                "Issue type",
                options=demo_cfg["issue_types"],
                index=demo_cfg["issue_types"].index(draft["issue_type"]) if draft.get("issue_type") in demo_cfg["issue_types"] else 0,
            )
            description = st.text_area("Description", value=draft.get("description", ""), placeholder="Describe the problem briefly...")
            priority = st.selectbox(
                "Priority",
                options=demo_cfg["priorities"],
                index=demo_cfg["priorities"].index(draft["priority"]) if draft.get("priority") in demo_cfg["priorities"] else 1,
            )
            d_col, t_col = st.columns(2)
            pref_date = d_col.date_input("Preferred date", value=date.today() + timedelta(days=1))
            pref_slot = t_col.selectbox(
                "Time window",
                options=demo_cfg["time_windows"],
                index=demo_cfg["time_windows"].index(draft["pref_slot"]) if draft.get("pref_slot") in demo_cfg["time_windows"] else 0,
            )
            b_col, n_col = st.columns(2)
            back_2 = b_col.form_submit_button("Back")
            next_2 = n_col.form_submit_button("Next: Review & submit", type="primary")

        if back_2:
            st.session_state["guest_demo_step"] = 1
            st.rerun()
        if next_2:
            if not description.strip():
                st.error("Please enter a short issue description.")
            else:
                draft.update(
                    {
                        "issue_type": issue_type,
                        "description": description.strip(),
                        "priority": priority,
                        "pref_date": pref_date.isoformat(),
                        "pref_slot": pref_slot,
                    }
                )
                st.session_state["guest_demo_draft"] = draft
                st.session_state["guest_demo_step"] = 3
                st.rerun()

    else:
        st.subheader("Step 3 of 3 — Review & Submit")
        st.markdown(
            f"""
            <div class="guest-card">
                <div style="font-size:15px;font-weight:700;color:#F8FAFC;margin-bottom:8px;">Request Summary (Demo Preview)</div>
                <div style="font-size:13.5px;color:#CBD5E1;line-height:1.7;">
                    <strong>Device:</strong> {draft.get('category', '—')} — {draft.get('brand', '—')} {draft.get('model', '—')}<br/>
                    <strong>Issue:</strong> {draft.get('issue_type', '—')} ({draft.get('priority', 'Normal')})<br/>
                    <strong>Details:</strong> {draft.get('description', '—')}<br/>
                    <strong>Preferred Slot:</strong> {draft.get('pref_date', '—')} • {draft.get('pref_slot', '—')}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

        rev_back, rev_submit = st.columns([1, 1.5])
        if rev_back.button("Back to issue", key="step3_back_btn"):
            st.session_state["guest_demo_step"] = 2
            st.rerun()
        if rev_submit.button("Place request", key="step3_place_btn", type="primary", use_container_width=True):
            req_list: list[dict[str, Any]] = list(st.session_state.get("guest_demo_requests", []))
            demo_num = 1042 + len(req_list)
            new_req = {
                "request_id": f"DEMO-{demo_num}",
                "device": f"{draft.get('category', 'Device')} • {draft.get('brand', '')} {draft.get('model', '')}".strip(),
                "issue": draft.get("issue_type", "General Issue"),
                "priority": draft.get("priority", "Normal"),
                "slot": f"{draft.get('pref_date', '')} ({draft.get('pref_slot', '')})",
                "stage_index": 0,
            }
            req_list.insert(0, new_req)
            st.session_state["guest_demo_requests"] = req_list
            st.session_state["guest_demo_step"] = 1
            st.session_state["guest_demo_draft"] = {}
            st.toast("Demo request placed")
            st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    reqs = st.session_state.get("guest_demo_requests", [])
    if reqs:
        latest = reqs[0]
        st.success(f"Demo request **{latest['request_id']}** created — Estimated visit: **{latest['slot']}**")
        stages = demo_cfg["stages"]
        tracker_line = "  →  ".join(
            f"✅ **{s}**" if idx == 0 else f"○ {s}" for idx, s in enumerate(stages)
        )
        st.markdown(f"**Status tracker:** {tracker_line}")

    st.subheader("My demo requests")
    if not reqs:
        st.info("You haven't placed a demo request yet")
    else:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Request ID": r["request_id"],
                        "Device": r["device"],
                        "Issue": r["issue"],
                        "Priority": r["priority"],
                        "Estimated Visit": r["slot"],
                        "Status": "Requested",
                    }
                    for r in reqs
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.warning("This was a demo, nothing was saved. Sign in as a Customer to place a real request.")
    if st.button("Sign in as Customer", key="cust_demo_cta_btn", type="primary"):
        go_to_sign_in(preselect_role="Customer")


def render_technician_demo() -> None:
    """Interactive guest job board & workflow stepper stored solely in st.session_state."""
    if not ensure_guest_session():
        return

    st.markdown(
        '<h1 class="guest-title">Try as Technician: Open Job Board<span class="guest-sample-pill">Sample data</span></h1>'
        '<p class="guest-subtitle">Pick sample open jobs and step through repair progress in your browser session</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    t_back, t_reset, _ = st.columns([1.2, 1.0, 3.0], vertical_alignment="center")
    if t_back.button("← Back to Explore", key="tech_demo_back"):
        st.session_state["guest_view"] = "explore"
        st.rerun()
    if t_reset.button("Reset demo", key="tech_demo_reset"):
        reset_guest_demo_state()
        st.rerun()

    open_jobs: list[dict[str, Any]] = SAMPLE_DATA["technician_open_jobs"]
    picked_jobs: list[dict[str, Any]] = list(st.session_state.get("guest_demo_jobs", []))
    picked_ids = {j["job_id"] for j in picked_jobs}

    tab_board, tab_my = st.tabs(["Job board", f"My jobs ({len(picked_jobs)})"])

    with tab_board:
        specs = ["All"] + sorted({j["specialization"] for j in open_jobs})
        prios = ["All", "Low", "Normal", "High", "Urgent"]
        f1, f2 = st.columns(2)
        sel_spec = f1.selectbox("Specialization", specs, key="tech_demo_spec_filter")
        sel_prio = f2.selectbox("Priority", prios, key="tech_demo_prio_filter")

        available = [
            j for j in open_jobs
            if j["job_id"] not in picked_ids
            and (sel_spec == "All" or j["specialization"] == sel_spec)
            and (sel_prio == "All" or j["priority"] == sel_prio)
        ]

        if not available:
            st.info("No matching open demo jobs left in the job board.")
        else:
            for job in available:
                with st.container(border=True):
                    c_info, c_act = st.columns([3.5, 1.1], vertical_alignment="center")
                    with c_info:
                        st.markdown(
                            f"**{job['job_id']} • {job['device']}** &nbsp; {badge(job['priority'], 'warning' if job['priority'] in ('High', 'Urgent') else 'info')}"
                            f"<br/><span style='color:#CBD5E1;font-size:13px;'>{job['issue']}</span>"
                            f"<br/><span style='color:#94A3B8;font-size:12px;'>📍 {job['area']} • 🕒 {job['slot']} • Est. Labour: <strong>{format_inr(job['labour_inr'])}</strong> (Sample data)</span>",
                            unsafe_allow_html=True,
                        )
                    with c_act:
                        if st.button("Pick this job", key=f"pick_{job['job_id']}", type="primary", use_container_width=True):
                            picked_jobs.append({**job, "demo_status": "🟡 Assigned"})
                            st.session_state["guest_demo_jobs"] = picked_jobs
                            st.toast("Job picked")
                            st.rerun()

    with tab_my:
        if not picked_jobs:
            st.info("You haven't picked any demo jobs yet.")
        else:
            for idx, pjob in enumerate(picked_jobs):
                cur_status = pjob.get("demo_status", "🟡 Assigned")
                with st.container(border=True):
                    st.markdown(
                        f"**{pjob['job_id']} — {pjob['device']}** &nbsp; {badge(cur_status, 'success' if 'Completed' in cur_status else ('info' if 'In Progress' in cur_status else 'warning'))}"
                        f"<br/><span style='color:#94A3B8;font-size:12.5px;'>📍 {pjob['area']} • {pjob['issue']} • {format_inr(pjob['labour_inr'])}</span>",
                        unsafe_allow_html=True,
                    )
                    b1, b2, b3 = st.columns(3)
                    if b1.button("Start diagnosis", key=f"diag_{pjob['job_id']}_{idx}", use_container_width=True):
                        picked_jobs[idx]["demo_status"] = "🔵 In Progress"
                        st.session_state["guest_demo_jobs"] = picked_jobs
                        st.rerun()
                    if b2.button("Start repair", key=f"rep_{pjob['job_id']}_{idx}", use_container_width=True):
                        picked_jobs[idx]["demo_status"] = "🔵 In Progress"
                        st.session_state["guest_demo_jobs"] = picked_jobs
                        st.rerun()
                    if b3.button("Mark completed", key=f"comp_{pjob['job_id']}_{idx}", type="primary", use_container_width=True):
                        picked_jobs[idx]["demo_status"] = "🟢 Completed"
                        st.session_state["guest_demo_jobs"] = picked_jobs
                        st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)
    st.warning("This was a demo, nothing was saved. Sign in as a Technician to pick real jobs.")
    if st.button("Sign in as Technician", key="tech_demo_cta_btn", type="primary"):
        go_to_sign_in(preselect_role="Technician")


def render() -> None:
    """Main entry point for the Guest experience."""
    st.set_page_config(
        page_title="RepairDesk | Explore",
        page_icon="🛠️",
        layout="wide",
    )
    inject_css()

    if not ensure_guest_session():
        st.warning("Guest view is only available when signed in as Guest.")
        return

    render_guest_sidebar()
    render_guest_topbar()

    view = st.session_state.get("guest_view", "explore")
    if view == "customer_demo":
        render_customer_demo()
        return
    if view == "technician_demo":
        render_technician_demo()
        return
    if view == "locked":
        render_locked_module_preview(str(st.session_state.get("guest_locked_module", "Dashboard")))
        return

    # Explore (home) page
    h_left, h_right = st.columns([3.5, 1.0], vertical_alignment="center")
    with h_left:
        st.markdown(
            '<h1 class="guest-title">Explore RepairDesk<span class="guest-sample-pill">Sample data</span></h1>'
            '<p class="guest-subtitle">See what you can do with each role. Try it free, no account needed.</p>',
            unsafe_allow_html=True,
        )
    with h_right:
        if st.button("Reset demo", key="explore_reset_demo_btn", use_container_width=True):
            reset_guest_demo_state()
            st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    # HERO: Two side-by-side role cards (50/50)
    hero_l, hero_r = st.columns(2, gap="medium")
    with hero_l:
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
            if st.button("Try placing a request", key="hero_try_customer_btn", type="primary", use_container_width=True):
                st.session_state["guest_view"] = "customer_demo"
                st.session_state["guest_demo_step"] = 1
                st.rerun()

    with hero_r:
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
            if st.button("Try picking a job", key="hero_try_technician_btn", type="primary", use_container_width=True):
                st.session_state["guest_view"] = "technician_demo"
                st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    # What's inside grid: 6 cards (3 per row)
    st.subheader("What's inside")
    inside_cards = [
        ("📊", "Operations Dashboard", "Live repair counts, workload charts, and INR revenue.", "Dashboard"),
        ("👥", "Customers & Products", "Customer profiles, devices, and service history.", "Customers"),
        ("📝", "Service Requests", "Complaint intake, priorities, and request tracking.", "Service Requests"),
        ("🧑‍🔧", "Technicians & Repairs", "Skill-based job assignment, diagnosis, and status.", "Repairs"),
        ("⚙️", "Spare Parts Inventory", "Stock levels, reorder alerts, and job part usage.", "Spare Parts"),
        ("🧾", "Invoices & GST Billing (INR)", "INR billing with GST and payment status tracking.", "Invoices"),
    ]

    for row_start in range(0, 6, 3):
        cols = st.columns(3, gap="medium")
        for idx, col in enumerate(cols):
            icon, title, one_line, target_mod = inside_cards[row_start + idx]
            with col:
                with st.container(border=True):
                    st.markdown(
                        f"""
                        <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">
                            <div class="guest-icon-circle">{icon}</div>
                            <div style="font-size:15px;font-weight:700;color:#F8FAFC;">{title}</div>
                        </div>
                        <div style="font-size:13px;color:#94A3B8;margin-bottom:10px;">{one_line}</div>
                        <div style="margin-bottom:10px;"><span class="guest-lock-pill">🔒 Sign in to use</span></div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(f"Preview {target_mod}", key=f"inside_prev_{target_mod}", use_container_width=True):
                        st.session_state["guest_view"] = "locked"
                        st.session_state["guest_locked_module"] = target_mod
                        st.rerun()

    st.markdown('<div class="guest-gap"></div>', unsafe_allow_html=True)

    # Bottom CTA band
    st.markdown('<div class="guest-cta-band">', unsafe_allow_html=True)
    cta_l, cta_r = st.columns([2.2, 1.6], vertical_alignment="center")
    with cta_l:
        st.markdown(
            '<div style="font-size:18px;font-weight:700;color:#F8FAFC;">Ready to get started?</div>'
            '<div style="font-size:13px;color:#94A3B8;">Sign in with your role to work with live records and billing.</div>',
            unsafe_allow_html=True,
        )
    with cta_r:
        c_b1, c_b2 = st.columns(2)
        if c_b1.button("Sign in as Customer", key="cta_signin_customer", type="primary", use_container_width=True):
            go_to_sign_in(preselect_role="Customer")
        if c_b2.button("Sign in as Technician", key="cta_signin_technician", use_container_width=True):
            go_to_sign_in(preselect_role="Technician")
    st.markdown("</div>", unsafe_allow_html=True)