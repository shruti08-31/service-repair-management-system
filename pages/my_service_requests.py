from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from config.db_connection import execute_in_transaction, fetch_df
from logic.services import create_service_request
from utils.role_access import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_TECHNICIAN, get_current_user
from utils.shared_ui import badge, format_date_dd_mmm_yyyy, inject_css, render_sidebar


def _clean_text(val: Any) -> str:
    if val is None:
        return "—"
    s = str(val).strip()
    return "—" if not s or s.lower() in ("none", "nan", "nat") else s


def _request_status_badge(status_raw: Any) -> str:
    s = _clean_text(status_raw)
    low = s.lower()
    if "complet" in low or "resolv" in low or "clos" in low:
        return badge(s, "success")
    if "cancel" in low or "terminat" in low:
        return badge(s, "danger")
    if "progress" in low or "diagnos" in low or "repair" in low or "assign" in low:
        return badge(s, "info")
    return badge(s if s != "—" else "Open", "warning")


def _priority_badge(prio_raw: Any) -> str:
    p = _clean_text(prio_raw)
    low = p.lower()
    if "urgent" in low or "high" in low:
        return badge(p, "danger")
    if "normal" in low or "medium" in low:
        return badge(p, "warning")
    return badge(p if p != "—" else "Low", "neutral")


@st.cache_data(ttl=60, show_spinner=False)
def _check_db_status() -> bool:
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


@st.cache_data(ttl=60, show_spinner=False)
def _get_service_request_kpis(role: str, technician_id: int | None, customer_id: int | None) -> dict[str, int]:
    where_sql = "1=1"
    params: list[Any] = []

    if role == ROLE_CUSTOMER and customer_id is not None:
        where_sql = "p.[CustomerID] = ?"
        params.append(int(customer_id))
    elif role == ROLE_TECHNICIAN and technician_id is not None:
        where_sql = """
            sr.[RequestID] IN (
                SELECT DISTINCT rj.[RequestID]
                FROM [dbo].[RepairJobs] rj
                WHERE rj.[TechnicianID] = ?
            )
        """
        params.append(int(technician_id))

    df = fetch_df(
        f"""
        SELECT
            COUNT(DISTINCT sr.[RequestID]) AS TotalRequests,
            SUM(CASE WHEN sr.[RequestStatus] IN (N'Open', N'Pending') THEN 1 ELSE 0 END) AS OpenCount,
            SUM(CASE WHEN sr.[RequestStatus] IN (N'Assigned', N'In Progress', N'Diagnosing', N'Repairing') THEN 1 ELSE 0 END) AS InProgressCount,
            SUM(CASE
                WHEN sr.[RequestStatus] IN (N'Resolved', N'Closed', N'Completed')
                 AND YEAR(sr.[RequestedAt]) = YEAR(GETDATE())
                 AND MONTH(sr.[RequestedAt]) = MONTH(GETDATE())
                THEN 1 ELSE 0
            END) AS ResolvedThisMonth
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        WHERE {where_sql};
        """,
        params,
    )
    if df.empty:
        return {"TotalRequests": 0, "OpenCount": 0, "InProgressCount": 0, "ResolvedThisMonth": 0}
    r = df.iloc[0]
    return {
        "TotalRequests": int(r.get("TotalRequests") or 0),
        "OpenCount": int(r.get("OpenCount") or 0),
        "InProgressCount": int(r.get("InProgressCount") or 0),
        "ResolvedThisMonth": int(r.get("ResolvedThisMonth") or 0),
    }


@st.cache_data(ttl=60, show_spinner=False)
def _get_service_requests_list(role: str, technician_id: int | None, customer_id: int | None) -> pd.DataFrame:
    where_sql = "1=1"
    params: list[Any] = []

    if role == ROLE_CUSTOMER and customer_id is not None:
        where_sql = "p.[CustomerID] = ?"
        params.append(int(customer_id))
    elif role == ROLE_TECHNICIAN and technician_id is not None:
        where_sql = """
            sr.[RequestID] IN (
                SELECT DISTINCT rj.[RequestID]
                FROM [dbo].[RepairJobs] rj
                WHERE rj.[TechnicianID] = ?
            )
        """
        params.append(int(technician_id))

    return fetch_df(
        f"""
        SELECT
            sr.[RequestID],
            sr.[RequestedAt],
            sr.[RequestStatus],
            sr.[PriorityLevel],
            sr.[ComplaintDescription],
            p.[ProductID],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            c.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[City] AS CustomerCity
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE {where_sql}
        ORDER BY sr.[RequestedAt] DESC, sr.[RequestID] DESC;
        """,
        params,
    )


@st.cache_data(ttl=60, show_spinner=False)
def _get_unassigned_open_requests() -> pd.DataFrame:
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


def _pick_open_request_for_tech(request_id: int, technician_id: int) -> None:
    """Assigns an open service request to the technician by creating a Pending RepairJob."""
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


@st.dialog("New service request")
def _open_new_request_dialog(role: str, customer_id: int | None) -> None:
    if role == ROLE_CUSTOMER and customer_id is not None:
        prod_df = fetch_df(
            """
            SELECT p.[ProductID], p.[BrandName], p.[ModelName], p.[SerialNumber], c.[FullName] AS CustomerName
            FROM [dbo].[Products] p
            INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
            WHERE p.[CustomerID] = ?
            ORDER BY p.[ProductID] DESC;
            """,
            (int(customer_id),),
        )
    else:
        prod_df = fetch_df(
            """
            SELECT TOP 100 p.[ProductID], p.[BrandName], p.[ModelName], p.[SerialNumber], c.[FullName] AS CustomerName
            FROM [dbo].[Products] p
            INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
            ORDER BY p.[ProductID] DESC;
            """
        )

    if prod_df.empty:
        st.info("No registered products found to attach a service request.")
        return

    labels: list[str] = []
    prod_ids: dict[str, int] = {}
    default_idx = 0
    pre_cid = st.session_state.get("preselected_customer_id")

    for _, pr in prod_df.iterrows():
        pid = int(pr["ProductID"])
        lbl = f"#{pid} · {_clean_text(pr.get('BrandName'))} {_clean_text(pr.get('ModelName'))} · {_clean_text(pr.get('CustomerName'))}"
        labels.append(lbl)
        prod_ids[lbl] = pid
        if pre_cid is not None and int(pr.get("CustomerID") or -1) == int(pre_cid):
            default_idx = len(labels) - 1

    with st.form("sr_page_create_form", clear_on_submit=False):
        chosen_p = st.selectbox("Registered product*", options=labels, index=default_idx)
        priority = st.selectbox("Priority", options=["Low", "Normal", "High", "Urgent"], index=1)
        complaint = st.text_area("Complaint description*", placeholder="Describe the issue reported...")

        c1, c2 = st.columns(2)
        sub_btn = c1.form_submit_button("Submit request", type="primary", use_container_width=True)
        can_btn = c2.form_submit_button("Cancel", use_container_width=True)

    if can_btn:
        st.rerun()

    if sub_btn:
        if not complaint.strip():
            st.error("Please enter a complaint description.")
            return
        try:
            create_service_request(
                product_id=int(prod_ids[chosen_p]),
                complaint_description=complaint.strip(),
                priority_level=priority,
            )
            st.session_state.pop("preselected_customer_id", None)
            st.cache_data.clear()
            st.toast("Service request created")
            st.rerun()
        except Exception as exc:
            st.error(f"Could not create service request: {exc}")


def render() -> None:
    st.set_page_config(
        page_title="RepairDesk | Service Requests",
        page_icon="🛠️",
        layout="wide",
    )
    inject_css()
    db_ok = _check_db_status()
    render_sidebar(active_page="Service Requests", db_connected=db_ok, checkpoint="S30_Service_Request.png")

    user = get_current_user() or {}
    role = str(user.get("role", ROLE_ADMIN))
    tech_id = int(user["technician_id"]) if user.get("technician_id") is not None else None
    cust_id = int(user["customer_id"]) if user.get("customer_id") is not None else None

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please verify your SQL Server connection.")
        return

    st.session_state.setdefault("dismissed_sr_queue", [])
    dismissed_ids: list[int] = [int(x) for x in st.session_state.get("dismissed_sr_queue", [])]

    h_left, h_right = st.columns([2.6, 1.1], vertical_alignment="center")
    with h_left:
        st.markdown(
            '<h1 class="rd-page-title">Service Requests</h1>'
            '<p class="rd-page-subtitle">Customer complaints, request statuses and priority queue</p>',
            unsafe_allow_html=True,
        )
    with h_right:
        if role in (ROLE_ADMIN, ROLE_CUSTOMER):
            if st.button("+ New Request", type="primary", use_container_width=True, key="sr_page_new_btn"):
                _open_new_request_dialog(role, cust_id)

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    with st.spinner("Loading service requests..."):
        try:
            kpis = _get_service_request_kpis(role, tech_id, cust_id)
            req_df = _get_service_requests_list(role, tech_id, cust_id)
            avail_df = _get_unassigned_open_requests() if role == ROLE_TECHNICIAN else pd.DataFrame()
        except Exception as exc:
            st.error(f"Could not load service requests: {exc}")
            return

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">📝</div><div><div class="rd-stat-label">Service Requests</div><div class="rd-stat-value">{kpis["TotalRequests"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    c2.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🟡</div><div><div class="rd-stat-label">Open</div><div class="rd-stat-value">{kpis["OpenCount"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    c3.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🔵</div><div><div class="rd-stat-label">In Progress</div><div class="rd-stat-value">{kpis["InProgressCount"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )
    c4.markdown(
        f'<div class="rd-stat-card"><div class="rd-stat-icon">🟢</div><div><div class="rd-stat-label">Resolved This Month</div><div class="rd-stat-value">{kpis["ResolvedThisMonth"]:,}</div></div></div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    show_side_queue = role == ROLE_TECHNICIAN and tech_id is not None
    if show_side_queue:
        main_col, side_col = st.columns([2.2, 1.15], gap="large")
    else:
        main_col = st.container()
        side_col = None

    with main_col:
        st.subheader("Service Requests Log")
        if req_df.empty:
            st.info("No service requests found for your current view.")
        else:
            f1, f2, f3 = st.columns([1.1, 1.1, 1.8])
            st_opts = ["All"] + sorted(
                req_df["RequestStatus"].dropna().astype(str).str.strip().unique().tolist()
            )
            pr_opts = ["All"] + sorted(
                req_df["PriorityLevel"].dropna().astype(str).str.strip().unique().tolist()
            )
            sel_st = f1.selectbox("Status", options=st_opts, key="sr_page_status_sel")
            sel_pr = f2.selectbox("Priority", options=pr_opts, key="sr_page_prio_sel")
            q_txt = f3.text_input(
                "Search requests",
                placeholder="🔍 Search by request ID, device, serial, customer or complaint",
                key="sr_page_search_q",
            ).strip().lower()

            filtered = req_df.copy()
            if sel_st != "All":
                filtered = filtered[filtered["RequestStatus"].astype(str).str.strip() == sel_st]
            if sel_pr != "All":
                filtered = filtered[filtered["PriorityLevel"].astype(str).str.strip() == sel_pr]
            if q_txt:
                mask = (
                    filtered["RequestID"].astype(str).str.lower().str.contains(q_txt, na=False)
                    | filtered["BrandName"].astype(str).str.lower().str.contains(q_txt, na=False)
                    | filtered["ModelName"].astype(str).str.lower().str.contains(q_txt, na=False)
                    | filtered["SerialNumber"].astype(str).str.lower().str.contains(q_txt, na=False)
                    | filtered["CustomerName"].astype(str).str.lower().str.contains(q_txt, na=False)
                    | filtered["ComplaintDescription"].astype(str).str.lower().str.contains(q_txt, na=False)
                )
                filtered = filtered[mask]

            if filtered.empty:
                st.info("No service requests match your filter.")
            else:
                for _, rr in filtered.iterrows():
                    req_id = int(rr["RequestID"])
                    dev_str = f"{_clean_text(rr.get('BrandName'))} {_clean_text(rr.get('ModelName'))}".strip()
                    with st.container(border=True):
                        st.markdown(
                            f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                            f"<strong style='font-size:15px;color:#F8FAFC;'>Request #{req_id} · {dev_str}</strong>"
                            f"<div>{_priority_badge(rr.get('PriorityLevel'))} &nbsp; {_request_status_badge(rr.get('RequestStatus'))}</div></div>"
                            f"<div style='font-size:13px;color:#CBD5E1;margin-top:6px;'>{_clean_text(rr.get('ComplaintDescription'))}</div>"
                            f"<div style='font-size:12px;color:#94A3B8;margin-top:6px;'>"
                            f"Customer: <strong style='color:#CBD5E1;'>{_clean_text(rr.get('CustomerName'))}</strong> · "
                            f"City: <strong style='color:#CBD5E1;'>{_clean_text(rr.get('CustomerCity'))}</strong> · "
                            f"Serial: <strong style='color:#CBD5E1;'>{_clean_text(rr.get('SerialNumber'))}</strong> · "
                            f"Raised On: <strong style='color:#CBD5E1;'>{format_date_dd_mmm_yyyy(rr.get('RequestedAt'))}</strong>"
                            f"</div>",
                            unsafe_allow_html=True,
                        )

    if side_col is not None and tech_id is not None:
        with side_col:
            st.subheader("Available Jobs")
            st.caption("Other open service requests are available — pick one or terminate it from your queue.")

            open_items = []
            if not avail_df.empty:
                for _, ar in avail_df.iterrows():
                    arid = int(ar["RequestID"])
                    if arid not in dismissed_ids:
                        open_items.append(ar)

            if not open_items:
                st.info("No open requests available in the side queue.")
            else:
                for ar in open_items:
                    arid = int(ar["RequestID"])
                    adev = f"{_clean_text(ar.get('BrandName'))} {_clean_text(ar.get('ModelName'))}".strip()
                    with st.container(border=True):
                        st.markdown(
                            f"<div style='display:flex;justify-content:space-between;align-items:center;'>"
                            f"<strong style='font-size:14px;color:#F8FAFC;'>Request #{arid} · {adev}</strong>"
                            f"{_priority_badge(ar.get('PriorityLevel'))}</div>"
                            f"<div style='font-size:12.5px;color:#CBD5E1;margin-top:5px;'>{_clean_text(ar.get('ComplaintDescription'))}</div>"
                            f"<div style='font-size:11.5px;color:#94A3B8;margin-top:5px;'>"
                            f"City: {_clean_text(ar.get('CustomerCity'))} · {format_date_dd_mmm_yyyy(ar.get('RequestedAt'))}</div>",
                            unsafe_allow_html=True,
                        )
                        b_pick, b_term = st.columns(2)
                        if b_pick.button("Pick job", key=f"sr_side_pick_{arid}", type="primary", use_container_width=True):
                            try:
                                _pick_open_request_for_tech(arid, tech_id)
                                st.cache_data.clear()
                                st.toast(f"Picked request #{arid}")
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Could not pick request #{arid}: {exc}")
                        if b_term.button("Terminate", key=f"sr_side_term_{arid}", use_container_width=True):
                            dismissed_ids.append(arid)
                            st.session_state["dismissed_sr_queue"] = dismissed_ids
                            st.toast(f"Terminated request #{arid} from queue")
                            st.rerun()

            if dismissed_ids:
                if st.button("Restore terminated", key="sr_side_restore", use_container_width=True):
                    st.session_state["dismissed_sr_queue"] = []
                    st.rerun()


if __name__ == "__main__":
    render()