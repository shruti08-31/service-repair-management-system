from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import execute_in_transaction, fetch_df
from utils.role_access import ROLE_TECHNICIAN, get_current_user
from utils.shared_ui import badge, format_date_dd_mmm_yyyy, inject_css, render_sidebar


SERVICE_REQUESTS_CSS = """
<style>
:root {
    --sr-bg: #0E1117;
    --sr-surface: #161B22;
    --sr-elevated: #1C2128;
    --sr-border: rgba(255, 255, 255, 0.08);
    --sr-border-hover: rgba(59, 130, 246, 0.45);
    --sr-accent: #3B82F6;
    --sr-accent-soft: rgba(59, 130, 246, 0.14);
    --sr-red: #EF4444;
    --sr-red-soft: rgba(239, 68, 68, 0.14);
    --sr-green: #10B981;
    --sr-green-soft: rgba(16, 185, 129, 0.14);
    --sr-slate: #64748B;
    --sr-text: #F8FAFC;
    --sr-muted: #94A3B8;
}

.sr-kpi-card {
    background: var(--sr-surface);
    border: 1px solid var(--sr-border);
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
}

.sr-kpi-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--sr-muted);
    letter-spacing: 0.01em;
}

.sr-kpi-value {
    font-size: 24px;
    font-weight: 700;
    color: var(--sr-text);
    line-height: 1.2;
    margin-top: 4px;
}

.sr-kpi-sub {
    font-size: 11.5px;
    color: var(--sr-muted);
    margin-top: 3px;
}

.sr-kpi-icon {
    width: 40px;
    height: 40px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 18px;
    flex-shrink: 0;
}

.sr-toolbar-box {
    background: var(--sr-surface);
    border: 1px solid var(--sr-border);
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 14px;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22);
}

.sr-job-card {
    background: var(--sr-surface);
    border: 1px solid var(--sr-border);
    border-left-width: 4px;
    border-left-style: solid;
    border-radius: 12px;
    padding: 16px 18px;
    margin-bottom: 10px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
    transition: border-color 0.16s ease, background-color 0.16s ease, transform 0.16s ease;
}

.sr-job-card:hover {
    background: var(--sr-elevated);
    border-color: var(--sr-border-hover);
    transform: translateY(-1px);
}

.sr-dev-badge {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    background: var(--sr-accent-soft);
    border: 1px solid rgba(59, 130, 246, 0.28);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 18px;
    flex-shrink: 0;
}

.sr-meta-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(130px, 1fr));
    gap: 10px 14px;
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.sr-meta-item {
    font-size: 12px;
    color: var(--sr-muted);
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
}

.sr-meta-val {
    color: #E2E8F0;
    font-weight: 500;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}

.sr-serial-pill {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 11.5px;
    background: #0E1117;
    color: #CBD5E1;
    border: 1px solid rgba(255, 255, 255, 0.1);
    padding: 2px 7px;
    border-radius: 6px;
}

.sr-side-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 4px;
}

.sr-side-count {
    font-size: 11.5px;
    font-weight: 600;
    color: #93C5FD;
    background: var(--sr-accent-soft);
    border: 1px solid rgba(59, 130, 246, 0.35);
    padding: 2px 9px;
    border-radius: 999px;
}

.sr-queue-card {
    background: var(--sr-elevated);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 12px;
    padding: 14px 15px;
    margin-bottom: 10px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.3);
}

.sr-queue-desc {
    font-size: 12.5px;
    color: #CBD5E1;
    margin-top: 8px;
    line-height: 1.45;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
}

/* Style the "Terminate" button as a subtle outline danger action */
div[data-testid="stButton"] > button[kind="secondary"][data-testid*="sr_side_term_"] {
    background: transparent !important;
    border: 1px solid rgba(239, 68, 68, 0.3) !important;
    color: #FCA5A5 !important;
}

div[data-testid="stButton"] > button[kind="secondary"][data-testid*="sr_side_term_"]:hover {
    background: rgba(239, 68, 68, 0.12) !important;
    border-color: rgba(239, 68, 68, 0.65) !important;
    color: #FECACA !important;
}

@media (max-width: 1100px) {
    .sr-meta-grid {
        grid-template-columns: repeat(2, minmax(130px, 1fr));
    }
}
</style>
"""


def _inject_sr_css() -> None:
    """Injects shared RepairDesk styles plus the Service Requests dispatch UI theme."""
    inject_css()
    st.markdown(SERVICE_REQUESTS_CSS, unsafe_allow_html=True)


def _clean_text(val: Any) -> str:
    """Returns '—' for null/blank/sentinel strings and trimmed text otherwise."""
    if val is None:
        return "—"
    s = str(val).strip()
    return "—" if not s or s.lower() in ("none", "nan", "nat") else s


def _device_icon(category_raw: Any, brand_model_raw: Any = "") -> str:
    """Selects a clean icon based on device category or brand/model text."""
    text = f"{category_raw or ''} {brand_model_raw or ''}".lower()
    if any(k in text for k in ("laptop", "notebook", "macbook", "inspiron", "thinkpad", "vivobook")):
        return "💻"
    if any(k in text for k in ("tv", "television", "bravia", "oled", "monitor", "display")):
        return "📺"
    if any(k in text for k in ("ac", "air conditioner", "split", "inverter", "hvac", "cool")):
        return "❄️"
    if any(k in text for k in ("wash", "whirlpool", "stainwash", "laundry", "drum")):
        return "🫧"
    if any(k in text for k in ("fridge", "refrigerator", "freezer")):
        return "🧊"
    if any(k in text for k in ("phone", "mobile", "smartphone")):
        return "📱"
    return "🛠️"


def _priority_accent_hex(prio_raw: Any) -> str:
    """Returns left-border accent color by request priority."""
    p = _clean_text(prio_raw).lower()
    if "urgent" in p or "high" in p:
        return "#EF4444"
    if "normal" in p or "medium" in p:
        return "#3B82F6"
    return "#64748B"


def _req_status_badge(status_raw: Any) -> str:
    """Renders a semantic status pill for service requests."""
    s = _clean_text(status_raw)
    low = s.lower()
    if "complet" in low or "resolv" in low or "clos" in low:
        return badge(s, "success")
    if "cancel" in low or "terminat" in low:
        return badge(s, "danger")
    if "progress" in low or "diagnos" in low or "repair" in low or "assign" in low:
        return badge(s, "info")
    return badge(s if s != "—" else "Open", "warning")


def _prio_badge(prio_raw: Any) -> str:
    """Renders a semantic priority pill for service requests."""
    p = _clean_text(prio_raw)
    low = p.lower()
    if "urgent" in low or "high" in low:
        return badge(p, "danger")
    if "normal" in low or "medium" in low:
        return badge(p, "warning")
    return badge(p if p != "—" else "Low", "neutral")


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    """Checks connectivity to ServiceRepairDB."""
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_assigned_service_requests(technician_id: int) -> pd.DataFrame:
    """Fetches service requests linked to repair jobs assigned to the signed-in technician."""
    return fetch_df(
        """
        SELECT DISTINCT
            sr.[RequestID],
            sr.[RequestedAt],
            sr.[RequestStatus],
            sr.[PriorityLevel],
            sr.[ComplaintDescription],
            rj.[JobID],
            rj.[JobStatus],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            c.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[City] AS CustomerCity
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE rj.[TechnicianID] = ?
        ORDER BY sr.[RequestedAt] DESC, sr.[RequestID] DESC;
        """,
        (int(technician_id),),
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_open_unassigned_requests() -> pd.DataFrame:
    """Fetches open/pending service requests that do not yet have a repair job assigned."""
    return fetch_df(
        """
        SELECT TOP 8
            sr.[RequestID],
            sr.[RequestedAt],
            sr.[RequestStatus],
            sr.[PriorityLevel],
            sr.[ComplaintDescription],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            c.[City] AS CustomerCity
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        WHERE rj.[JobID] IS NULL
          AND sr.[RequestStatus] IN (N'Open', N'Pending')
        ORDER BY
            CASE sr.[PriorityLevel]
                WHEN N'Urgent' THEN 1
                WHEN N'High' THEN 2
                WHEN N'Normal' THEN 3
                ELSE 4
            END ASC,
            sr.[RequestedAt] ASC;
        """
    )


def _assign_request_to_technician(request_id: int, technician_id: int) -> None:
    """Assigns an open service request to the technician inside a single transaction."""
    def _tx(cursor):
        existing = cursor.execute(
            "SELECT TOP 1 [JobID] FROM [dbo].[RepairJobs] WHERE [RequestID] = ?;",
            (int(request_id),),
        ).fetchone()
        if existing is not None:
            raise ValueError(f"Request #{int(request_id)} is already assigned.")

        cursor.execute(
            """
            INSERT INTO [dbo].[RepairJobs]
                ([RequestID], [TechnicianID], [JobStatus], [AssignedAt], [LabourChargeINR])
            VALUES
                (?, ?, N'Pending', GETDATE(), 0.00);
            """,
            (int(request_id), int(technician_id)),
        )
        cursor.execute(
            """
            UPDATE [dbo].[ServiceRequests]
            SET [RequestStatus] = N'Assigned'
            WHERE [RequestID] = ?;
            """,
            (int(request_id),),
        )

    execute_in_transaction(_tx)


def render() -> None:
    """Renders the upgraded Service Requests page with KPIs, filters, request cards, and dispatch queue."""
    st.set_page_config(
        page_title="RepairDesk | Service Requests",
        page_icon="🛠️",
        layout="wide",
    )
    _inject_sr_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Service Requests", db_connected=db_ok, checkpoint="S30_Service_Request.png")

    user = get_current_user() or {}
    role = str(user.get("role", ""))
    tech_id = user.get("technician_id")

    if role != ROLE_TECHNICIAN or tech_id is None:
        st.warning("This view is only available for signed-in Technician accounts.")
        return

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please check your SQL Server connection.")
        return

    tid = int(tech_id)
    st.session_state.setdefault("sr_side_terminated_ids", [])
    st.session_state.setdefault("sr_quick_pill", "All")
    dismissed_ids: list[int] = [int(x) for x in st.session_state.get("sr_side_terminated_ids", [])]

    st.markdown(
        '<h1 class="rd-page-title">Service Requests</h1>'
        '<p class="rd-page-subtitle">Complaints linked to your requests, with open requests available on the side</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    with st.spinner("Loading service requests..."):
        try:
            req_df = _get_assigned_service_requests(tid)
            open_df = _get_open_unassigned_requests()
        except Exception as exc:
            st.error(f"Could not load service requests: {exc}")
            return

    open_candidates = []
    if not open_df.empty:
        for _, orow in open_df.iterrows():
            if int(orow["RequestID"]) not in dismissed_ids:
                open_candidates.append(orow)

    active_assigned_cnt = int(len(req_df)) if not req_df.empty else 0
    high_prio_cnt = (
        int(req_df["PriorityLevel"].astype(str).str.strip().str.lower().isin(["high", "urgent"]).sum())
        if not req_df.empty and "PriorityLevel" in req_df.columns
        else 0
    )
    avail_open_cnt = len(open_candidates)
    closed_cnt = (
        int(
            req_df["RequestStatus"]
            .astype(str)
            .str.strip()
            .str.lower()
            .isin(["closed", "completed", "resolved"])
            .sum()
        )
        if not req_df.empty and "RequestStatus" in req_df.columns
        else 0
    )

    k1, k2, k3, k4 = st.columns(4, gap="medium")
    k1.markdown(
        f"""
        <div class="sr-kpi-card">
            <div>
                <div class="sr-kpi-label">Active Assigned Jobs</div>
                <div class="sr-kpi-value">{active_assigned_cnt:,}</div>
                <div class="sr-kpi-sub">Linked to your account</div>
            </div>
            <div class="sr-kpi-icon" style="background:rgba(59,130,246,0.14);border:1px solid rgba(59,130,246,0.35);color:#60A5FA;">🔧</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"""
        <div class="sr-kpi-card">
            <div>
                <div class="sr-kpi-label">High Priority Alerts</div>
                <div class="sr-kpi-value" style="color:#F87171;">{high_prio_cnt:,}</div>
                <div class="sr-kpi-sub">Urgent &amp; high tickets</div>
            </div>
            <div class="sr-kpi-icon" style="background:rgba(239,68,68,0.14);border:1px solid rgba(239,68,68,0.35);color:#F87171;">🚨</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"""
        <div class="sr-kpi-card">
            <div>
                <div class="sr-kpi-label">Available Open Jobs</div>
                <div class="sr-kpi-value">{avail_open_cnt:,}</div>
                <div class="sr-kpi-sub">Ready to pick or skip</div>
            </div>
            <div class="sr-kpi-icon" style="background:rgba(245,158,11,0.14);border:1px solid rgba(245,158,11,0.35);color:#FBBF24;">📥</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    k4.markdown(
        f"""
        <div class="sr-kpi-card">
            <div>
                <div class="sr-kpi-label">Completed / Closed</div>
                <div class="sr-kpi-value" style="color:#34D399;">{closed_cnt:,}</div>
                <div class="sr-kpi-sub">Resolved requests</div>
            </div>
            <div class="sr-kpi-icon" style="background:rgba(16,185,129,0.14);border:1px solid rgba(16,185,129,0.35);color:#34D399;">✅</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    left_main, right_side = st.columns([2.25, 1.15], gap="large")

    with left_main:
        st.subheader("My Service Requests")

        st.markdown('<div class="sr-toolbar-box">', unsafe_allow_html=True)
        f1, f2 = st.columns([1.15, 2.05], gap="medium")
        st_opts = ["All"] + (
            sorted(req_df["RequestStatus"].dropna().astype(str).str.strip().unique().tolist())
            if not req_df.empty and "RequestStatus" in req_df.columns
            else []
        )
        sel_st = f1.selectbox("Request status", options=st_opts, key="sr_tab_status_filter")
        q_str = f2.text_input(
            "Search service requests",
            placeholder="🔍 Search by request ID, device, serial or complaint",
            key="sr_tab_search_q",
        ).strip().lower()

        pill_cols = st.columns([1, 1.2, 1.1, 1.1, 2.6], gap="small")
        for idx_p, p_lbl in enumerate(["All", "High Priority", "Assigned", "Closed"]):
            is_cur_pill = st.session_state.get("sr_quick_pill") == p_lbl
            if pill_cols[idx_p].button(
                p_lbl,
                key=f"sr_pill_{p_lbl}",
                type="primary" if is_cur_pill else "secondary",
                use_container_width=True,
            ):
                st.session_state["sr_quick_pill"] = p_lbl
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

        if req_df.empty:
            st.info("No service requests are linked to your assigned jobs yet. Pick one from the side panel.")
        else:
            filtered = req_df.copy()
            active_pill = str(st.session_state.get("sr_quick_pill", "All"))
            if active_pill == "High Priority":
                filtered = filtered[filtered["PriorityLevel"].astype(str).str.strip().str.lower().isin(["high", "urgent"])]
            elif active_pill == "Assigned":
                filtered = filtered[filtered["RequestStatus"].astype(str).str.strip().str.lower() == "assigned"]
            elif active_pill == "Closed":
                filtered = filtered[filtered["RequestStatus"].astype(str).str.strip().str.lower().isin(["closed", "completed", "resolved"])]

            if sel_st != "All":
                filtered = filtered[filtered["RequestStatus"].astype(str).str.strip() == sel_st]
            if q_str:
                mask = (
                    filtered["RequestID"].astype(str).str.lower().str.contains(q_str, na=False)
                    | filtered["BrandName"].astype(str).str.lower().str.contains(q_str, na=False)
                    | filtered["ModelName"].astype(str).str.lower().str.contains(q_str, na=False)
                    | filtered["SerialNumber"].astype(str).str.lower().str.contains(q_str, na=False)
                    | filtered["ComplaintDescription"].astype(str).str.lower().str.contains(q_str, na=False)
                    | filtered["CustomerName"].astype(str).str.lower().str.contains(q_str, na=False)
                )
                filtered = filtered[mask]

            if filtered.empty:
                st.info("No service requests match your current filter.")
            else:
                for _, rr in filtered.iterrows():
                    req_id = int(rr["RequestID"])
                    dev_str = f"{_clean_text(rr.get('BrandName'))} {_clean_text(rr.get('ModelName'))}".strip()
                    accent_hex = _priority_accent_hex(rr.get("PriorityLevel"))
                    ico = _device_icon(rr.get("DeviceCategory"), dev_str)
                    cust_disp = _clean_text(rr.get("CustomerName"))
                    cust_id_val = rr.get("CustomerID")
                    cust_lbl = f"{cust_disp} #{int(cust_id_val)}" if cust_disp != "—" and pd.notna(cust_id_val) else cust_disp

                    card_col, det_col = st.columns([4.6, 1.15], vertical_alignment="center")
                    with card_col:
                        st.markdown(
                            f"""
                            <div class="sr-job-card" style="border-left-color:{accent_hex};">
                                <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                                    <div style="display:flex;align-items:center;gap:12px;">
                                        <div class="sr-dev-badge">{ico}</div>
                                        <div>
                                            <div style="font-size:15px;font-weight:600;color:#F8FAFC;">Request #{req_id} · {dev_str}</div>
                                            <div style="font-size:13px;color:#CBD5E1;margin-top:3px;">{_clean_text(rr.get('ComplaintDescription'))}</div>
                                        </div>
                                    </div>
                                    <div style="display:flex;align-items:center;gap:6px;">
                                        {_prio_badge(rr.get('PriorityLevel'))}
                                        {_req_status_badge(rr.get('RequestStatus'))}
                                    </div>
                                </div>
                                <div class="sr-meta-grid">
                                    <div class="sr-meta-item">👤 <span class="sr-meta-val">{cust_lbl}</span></div>
                                    <div class="sr-meta-item">📍 <span class="sr-meta-val">{_clean_text(rr.get('CustomerCity'))}</span></div>
                                    <div class="sr-meta-item">🏷️ <span class="sr-serial-pill">{_clean_text(rr.get('SerialNumber'))}</span></div>
                                    <div class="sr-meta-item">📅 <span class="sr-meta-val">{format_date_dd_mmm_yyyy(rr.get('RequestedAt'))}</span></div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with det_col:
                        with st.popover("Details →", use_container_width=True):
                            st.markdown(f"**Request #{req_id}**")
                            st.write(f"**Device:** {dev_str} ({_clean_text(rr.get('DeviceCategory'))})")
                            st.write(f"**Serial:** {_clean_text(rr.get('SerialNumber'))}")
                            st.write(f"**Customer:** {cust_lbl}")
                            st.write(f"**City:** {_clean_text(rr.get('CustomerCity'))}")
                            st.write(f"**Job Status:** {_clean_text(rr.get('JobStatus'))}")
                            st.write(f"**Complaint:** {_clean_text(rr.get('ComplaintDescription'))}")

    with right_side:
        st.markdown(
            f"""
            <div class="sr-side-header">
                <div style="font-size:18px;font-weight:600;color:#F8FAFC;margin:0;">Open Jobs Available</div>
                <span class="sr-side-count">{avail_open_cnt} Available</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.caption("Do you want to pick one of these open requests, or terminate it from your side list?")

        if not open_candidates:
            st.info("No open requests available in the side queue.")
        else:
            for orow in open_candidates:
                oid = int(orow["RequestID"])
                odev = f"{_clean_text(orow.get('BrandName'))} {_clean_text(orow.get('ModelName'))}".strip()
                o_ico = _device_icon(orow.get("DeviceCategory"), odev)
                st.markdown(
                    f"""
                    <div class="sr-queue-card">
                        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                            <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                                <span style="font-size:15px;">{o_ico}</span>
                                <strong style="font-size:13.5px;color:#F8FAFC;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Request #{oid} · {odev}</strong>
                            </div>
                            {_prio_badge(orow.get('PriorityLevel'))}
                        </div>
                        <div class="sr-queue-desc">{_clean_text(orow.get('ComplaintDescription'))}</div>
                        <div style="font-size:11.5px;color:#94A3B8;margin-top:8px;">
                            📍 {_clean_text(orow.get('CustomerCity'))} &nbsp;•&nbsp; 📅 {format_date_dd_mmm_yyyy(orow.get('RequestedAt'))}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                b1, b2 = st.columns(2, gap="small")
                if b1.button("+ Pick job", key=f"tsr_pick_{oid}", type="primary", use_container_width=True):
                    try:
                        _assign_request_to_technician(oid, tid)
                        st.cache_data.clear()
                        st.toast(f"Picked request #{oid}")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not pick request #{oid}: {exc}")
                if b2.button("Terminate", key=f"tsr_term_{oid}", use_container_width=True):
                    dismissed_ids.append(oid)
                    st.session_state["sr_side_terminated_ids"] = dismissed_ids
                    st.toast(f"Terminated request #{oid} from side list")
                    st.rerun()

        if dismissed_ids:
            if st.button("Restore terminated", key="tsr_restore_btn", use_container_width=True):
                st.session_state["sr_side_terminated_ids"] = []
                st.rerun()


if __name__ == "__main__":
    render()