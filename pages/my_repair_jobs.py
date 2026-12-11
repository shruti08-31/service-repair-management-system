from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import fetch_df
from data.queries import get_technician_jobs
from logic.services import update_repair_job
from utils.role_access import ROLE_TECHNICIAN, get_current_user
from utils.shared_ui import (
    badge,
    format_date_dd_mmm_yyyy,
    format_inr,
    inject_css,
    render_sidebar,
)

MY_REPAIR_JOBS_CSS = """
<style>
:root {
    --rj-bg: #0E1117;
    --rj-surface: #161B22;
    --rj-elevated: #1C2128;
    --rj-border: rgba(255, 255, 255, 0.08);
    --rj-border-hover: rgba(59, 130, 246, 0.45);
    --rj-accent: #3B82F6;
    --rj-accent-soft: rgba(59, 130, 246, 0.14);
    --rj-amber: #F59E0B;
    --rj-amber-soft: rgba(245, 158, 11, 0.15);
    --rj-green: #10B981;
    --rj-green-soft: rgba(16, 185, 129, 0.15);
    --rj-slate: #64748B;
    --rj-text: #F8FAFC;
    --rj-muted: #94A3B8;
}

.rj-kpi-card {
    background: var(--rj-surface);
    border: 1px solid var(--rj-border);
    border-top-width: 3px;
    border-top-style: solid;
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    display: flex;
    align-items: center;
    gap: 14px;
}

.rj-kpi-icon {
    width: 42px;
    height: 42px;
    border-radius: 999px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 18px;
    flex-shrink: 0;
}

.rj-kpi-label {
    font-size: 12px;
    font-weight: 500;
    color: var(--rj-muted);
    letter-spacing: 0.01em;
}

.rj-kpi-value {
    font-size: 28px;
    font-weight: 700;
    color: var(--rj-text);
    line-height: 1.15;
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
}

.rj-kpi-sub {
    font-size: 11.5px;
    color: var(--rj-muted);
    margin-top: 3px;
}

.rj-toolbar-box {
    background: var(--rj-surface);
    border: 1px solid var(--rj-border);
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 14px;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.22);
}

.rj-job-card {
    background: var(--rj-surface);
    border: 1px solid var(--rj-border);
    border-left-width: 3px;
    border-left-style: solid;
    border-radius: 12px;
    padding: 16px 18px;
    margin-bottom: 10px;
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.26);
    transition: border-color 0.16s ease, background-color 0.16s ease, transform 0.16s ease;
}

.rj-job-card:hover {
    background: var(--rj-elevated);
    border-color: var(--rj-border-hover);
    transform: translateY(-1px);
}

.rj-dev-box {
    width: 40px;
    height: 40px;
    border-radius: 10px;
    background: var(--rj-elevated);
    border: 1px solid rgba(255, 255, 255, 0.1);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 18px;
    flex-shrink: 0;
}

.rj-issue-line {
    font-size: 13px;
    color: #CBD5E1;
    margin-top: 6px;
    line-height: 1.45;
}

.rj-chips-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.rj-meta-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12px;
    color: #CBD5E1;
    background: var(--rj-elevated);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 8px;
    padding: 4px 9px;
}

.rj-serial-chip {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 11.5px;
    color: #E2E8F0;
    background: #0E1117;
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 8px;
    padding: 4px 9px;
}

.rj-labour-chip {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12px;
    font-weight: 600;
    color: #93C5FD;
    background: rgba(59, 130, 246, 0.14);
    border: 1px solid rgba(59, 130, 246, 0.35);
    border-radius: 8px;
    padding: 4px 10px;
}
</style>
"""


def _inject_rj_css() -> None:
    """Injects shared RepairDesk styles plus the My Repair Jobs card & KPI styling."""
    inject_css()
    st.markdown(MY_REPAIR_JOBS_CSS, unsafe_allow_html=True)


def _clean_text(val: Any) -> str:
    """Returns '—' for null/blank/sentinel strings and trimmed text otherwise."""
    if val is None:
        return "—"
    s = str(val).strip()
    return "—" if not s or s.lower() in ("none", "nan", "nat") else s


def _clean_optional_notes(val: Any) -> str:
    """Converts None/NaN/empty values to an empty string for text areas."""
    if val is None:
        return ""
    try:
        if pd.isna(val):
            return ""
    except Exception:
        pass
    s = str(val).strip()
    if not s or s.lower() in ("none", "nan", "nat"):
        return ""
    return s


def _to_safe_float(val: Any, default: float = 0.0) -> float:
    """Safely converts numeric values (including strings or NaN) to float."""
    if val is None:
        return default
    try:
        if pd.isna(val):
            return default
    except Exception:
        pass
    try:
        cleaned = str(val).replace("₹", "").replace(",", "").strip()
        return float(cleaned) if cleaned else default
    except (ValueError, TypeError):
        return default


def _device_icon(category_raw: Any, brand_model_raw: Any = "") -> str:
    """Maps device category or brand/model text to a clean icon."""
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


def _job_status_accent_hex(status_raw: Any) -> str:
    """Returns the 3px left accent strip hex color matching the job status."""
    s = _clean_text(status_raw).lower()
    if "complet" in s:
        return "#10B981"
    if "repair" in s or "diagnos" in s or "progress" in s:
        return "#3B82F6"
    return "#F59E0B"


def _job_status_badge(status_raw: Any) -> str:
    """Renders a semantic status pill for Pending, In Progress/Diagnosing/Repairing, and Completed."""
    s = _clean_text(status_raw)
    low = s.lower()
    if "complet" in low:
        return badge(s, "success")
    if "repair" in low or "diagnos" in low or "progress" in low:
        return badge(s, "info")
    return badge(s if s != "—" else "Pending", "warning")


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    """Checks connectivity to ServiceRepairDB."""
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_my_job_kpis(technician_id: int) -> dict[str, int]:
    """Loads KPI counts strictly for repair jobs assigned to technician_id."""
    df = fetch_df(
        """
        SELECT
            COUNT(*) AS TotalJobs,
            SUM(CASE WHEN [JobStatus] = N'Pending' THEN 1 ELSE 0 END) AS PendingCount,
            SUM(CASE WHEN [JobStatus] IN (N'Diagnosing', N'Repairing') THEN 1 ELSE 0 END) AS InProgressCount,
            SUM(CASE WHEN [JobStatus] = N'Completed' THEN 1 ELSE 0 END) AS CompletedCount
        FROM [dbo].[RepairJobs]
        WHERE [TechnicianID] = ?;
        """,
        (int(technician_id),),
    )
    if df.empty:
        return {"TotalJobs": 0, "PendingCount": 0, "InProgressCount": 0, "CompletedCount": 0}
    r = df.iloc[0]
    return {
        "TotalJobs": int(r.get("TotalJobs") or 0),
        "PendingCount": int(r.get("PendingCount") or 0),
        "InProgressCount": int(r.get("InProgressCount") or 0),
        "CompletedCount": int(r.get("CompletedCount") or 0),
    }


@st.dialog("Update repair job")
def _open_update_job_dialog(job_row: dict[str, Any], technician_id: int) -> None:
    """Updates a repair job in SQL Server with strictly typed arguments."""
    jid = int(job_row["JobID"])
    tid = int(technician_id)
    status_options = ["Pending", "Diagnosing", "Repairing", "Completed"]
    cur_st = _clean_text(job_row.get("JobStatus"))
    st_idx = status_options.index(cur_st) if cur_st in status_options else 0

    default_diag = _clean_optional_notes(job_row.get("DiagnosisNotes"))
    default_rep = _clean_optional_notes(job_row.get("RepairNotes"))
    default_labour = _to_safe_float(job_row.get("LabourChargeINR"), 0.0)

    with st.form(f"my_job_upd_form_{jid}", clear_on_submit=False):
        st.caption(f"Job #{jid} · {_clean_text(job_row.get('BrandName'))} {_clean_text(job_row.get('ModelName'))}")
        new_status = st.selectbox("Job status", options=status_options, index=st_idx)
        diag_notes = st.text_area("Diagnosis notes", value=default_diag)
        rep_notes = st.text_area("Repair notes", value=default_rep)
        labour_val = st.number_input(
            "Labour charge (₹)",
            min_value=0.0,
            value=max(0.0, default_labour),
            step=50.0,
            format="%.2f",
        )

        c1, c2 = st.columns(2)
        save_btn = c1.form_submit_button("Save update", type="primary", use_container_width=True)
        can_btn = c2.form_submit_button("Cancel", use_container_width=True)

    if can_btn:
        st.rerun()

    if save_btn:
        try:
            clean_diag = diag_notes.strip() or None
            clean_rep = rep_notes.strip() or None
            clean_labour = float(_to_safe_float(labour_val, 0.0))

            update_repair_job(
                int(jid),
                str(new_status),
                clean_diag,
                clean_rep,
                clean_labour,
                int(tid),
            )
            st.cache_data.clear()
            st.toast(f"Job #{jid} updated in database")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not update job #{jid}: {exc}")


def render() -> None:
    """Renders the full-width My Repair Jobs workspace for the signed-in technician."""
    st.set_page_config(
        page_title="RepairDesk | My Repair Jobs",
        page_icon="🛠️",
        layout="wide",
    )
    _inject_rj_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Repairs", db_connected=db_ok, checkpoint="S32_Repair_Management.png")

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
    st.session_state.setdefault("rj_quick_filter", "All")

    st.markdown(
        '<h1 class="rd-page-title">My Repair Jobs</h1>'
        '<p class="rd-page-subtitle">Repair jobs assigned to your technician account</p>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    with st.spinner("Loading your assigned repair jobs..."):
        try:
            kpis = _get_my_job_kpis(tid)
            jobs_df = get_technician_jobs(tid)
        except Exception as exc:
            st.error(f"Could not load your repair jobs: {exc}")
            return

    if not jobs_df.empty and "TechnicianID" in jobs_df.columns:
        jobs_df = jobs_df[jobs_df["TechnicianID"] == tid].copy()

    tot_j = int(kpis.get("TotalJobs") or 0)
    pen_j = int(kpis.get("PendingCount") or 0)
    inp_j = int(kpis.get("InProgressCount") or 0)
    com_j = int(kpis.get("CompletedCount") or 0)

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    c1.markdown(
        f"""
        <div class="rj-kpi-card" style="border-top-color:#3B82F6;">
            <div class="rj-kpi-icon" style="background:rgba(59,130,246,0.14);border:1px solid rgba(59,130,246,0.35);color:#60A5FA;">🔧</div>
            <div>
                <div class="rj-kpi-label">My Jobs</div>
                <div class="rj-kpi-value">{tot_j:,}</div>
                <div class="rj-kpi-sub">Assigned to you</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c2.markdown(
        f"""
        <div class="rj-kpi-card" style="border-top-color:#F59E0B;">
            <div class="rj-kpi-icon" style="background:rgba(245,158,11,0.15);border:1px solid rgba(245,158,11,0.35);color:#FBBF24;">⏳</div>
            <div>
                <div class="rj-kpi-label">Pending</div>
                <div class="rj-kpi-value" style="color:#FBBF24;">{pen_j:,}</div>
                <div class="rj-kpi-sub">Awaiting action</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c3.markdown(
        f"""
        <div class="rj-kpi-card" style="border-top-color:#3B82F6;">
            <div class="rj-kpi-icon" style="background:rgba(59,130,246,0.14);border:1px solid rgba(59,130,246,0.35);color:#60A5FA;">🛠️</div>
            <div>
                <div class="rj-kpi-label">In Progress</div>
                <div class="rj-kpi-value" style="color:#60A5FA;">{inp_j:,}</div>
                <div class="rj-kpi-sub">Active repairs</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c4.markdown(
        f"""
        <div class="rj-kpi-card" style="border-top-color:#10B981;">
            <div class="rj-kpi-icon" style="background:rgba(16,185,129,0.15);border:1px solid rgba(16,185,129,0.35);color:#34D399;">✅</div>
            <div>
                <div class="rj-kpi-label">Completed</div>
                <div class="rj-kpi-value" style="color:#34D399;">{com_j:,}</div>
                <div class="rj-kpi-sub">Resolved tickets</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    if jobs_df.empty:
        st.info("No repair jobs are currently assigned to you.")
        return

    st.markdown('<div class="rj-toolbar-box">', unsafe_allow_html=True)
    f1, f2 = st.columns([1.15, 2.15], gap="medium")
    status_opts = ["All", "Pending", "Diagnosing", "Repairing", "Completed"]
    sel_status = f1.selectbox("Job status", options=status_opts, key="my_jobs_status_filter")
    search_q = f2.text_input(
        "Search my jobs",
        placeholder="🔍 Search by job ID, device, serial number or city",
        key="my_jobs_search_q",
    ).strip().lower()

    pill_defs = [
        ("All", f"All ({tot_j})"),
        ("Pending", f"Pending ({pen_j})"),
        ("In Progress", f"In Progress ({inp_j})"),
        ("Completed", f"Completed ({com_j})"),
    ]
    pill_cols = st.columns([1.0, 1.2, 1.35, 1.25, 3.2], gap="small")
    for idx_p, (p_key, p_text) in enumerate(pill_defs):
        is_sel = st.session_state.get("rj_quick_filter") == p_key
        if pill_cols[idx_p].button(
            p_text,
            key=f"rj_pill_{p_key}",
            type="primary" if is_sel else "secondary",
            use_container_width=True,
        ):
            st.session_state["rj_quick_filter"] = p_key
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    filtered = jobs_df.copy()
    active_pill = str(st.session_state.get("rj_quick_filter", "All"))
    if active_pill == "Pending":
        filtered = filtered[filtered["JobStatus"].astype(str).str.strip().str.lower() == "pending"]
    elif active_pill == "In Progress":
        filtered = filtered[
            filtered["JobStatus"].astype(str).str.strip().str.lower().isin(["in progress", "diagnosing", "repairing"])
        ]
    elif active_pill == "Completed":
        filtered = filtered[filtered["JobStatus"].astype(str).str.strip().str.lower() == "completed"]

    if sel_status != "All":
        filtered = filtered[filtered["JobStatus"].astype(str).str.strip() == sel_status]
    if search_q:
        mask = (
            filtered["JobID"].astype(str).str.lower().str.contains(search_q, na=False)
            | filtered["BrandName"].astype(str).str.lower().str.contains(search_q, na=False)
            | filtered["ModelName"].astype(str).str.lower().str.contains(search_q, na=False)
            | filtered["SerialNumber"].astype(str).str.lower().str.contains(search_q, na=False)
            | filtered["CustomerCity"].astype(str).str.lower().str.contains(search_q, na=False)
        )
        filtered = filtered[mask]

    if filtered.empty:
        st.info("No assigned jobs match your filter.")
        return

    for _, jr in filtered.iterrows():
        jid = int(jr["JobID"])
        dev_str = f"{_clean_text(jr.get('BrandName'))} {_clean_text(jr.get('ModelName'))}".strip()
        d_ico = _device_icon(jr.get("DeviceCategory"), dev_str)
        left_col_hex = _job_status_accent_hex(jr.get("JobStatus"))
        req_id_val = jr.get("RequestID")
        req_lbl = f"Request #{int(req_id_val)}" if pd.notna(req_id_val) else "Request —"
        req_short = f"Req #{int(req_id_val)}" if pd.notna(req_id_val) else "Req —"
        issue_summary = _clean_text(
            jr.get("ComplaintDescription") or jr.get("DiagnosisNotes") or jr.get("RepairNotes")
        )
        if issue_summary == "—":
            issue_summary = "Fault inspection and repair scheduled"

        serial_s = _clean_text(jr.get("SerialNumber"))
        city_s = _clean_text(jr.get("CustomerCity"))
        assigned_s = format_date_dd_mmm_yyyy(jr.get("AssignedAt"))
        labour_s = format_inr(jr.get("LabourChargeINR"), 0)

        with st.container(border=True):
            main_c, act_c = st.columns([4.6, 1.15], vertical_alignment="center")
            with main_c:
                st.markdown(
                    f"""
                    <div class="rj-job-card" style="border-left-color:{left_col_hex};margin-bottom:0;">
                        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
                            <div style="display:flex;align-items:center;gap:12px;">
                                <div class="rj-dev-box">{d_ico}</div>
                                <div>
                                    <div style="font-size:15.5px;font-weight:700;color:#F8FAFC;">Job #{jid} • {dev_str}</div>
                                    <div style="font-size:12px;color:#94A3B8;margin-top:2px;">{req_lbl}</div>
                                </div>
                            </div>
                            <div>{_job_status_badge(jr.get('JobStatus'))}</div>
                        </div>
                        <div class="rj-issue-line">{issue_summary}</div>
                        <div class="rj-chips-row">
                            <span class="rj-meta-chip">🔗 {req_short}</span>
                            <span class="rj-serial-chip">🏷️ {serial_s}</span>
                            <span class="rj-meta-chip">📍 {city_s}</span>
                            <span class="rj-meta-chip">📅 Assigned: {assigned_s}</span>
                            <span class="rj-labour-chip">💰 Labour: {labour_s}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with act_c:
                if st.button("🔧 Update job", key=f"my_job_upd_{jid}", type="primary", use_container_width=True):
                    _open_update_job_dialog(jr.to_dict(), technician_id=tid)


if __name__ == "__main__":
    render()