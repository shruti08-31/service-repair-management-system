from datetime import date, datetime, timedelta
import io
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.queries import (
    check_db_connection,
    get_customer_products,
    get_customers,
    get_request_linked_jobs_and_invoices,
    get_service_requests,
)
from logic.services import create_service_request, update_service_request_status
from utils.requests_ui import (
    badge,
    format_age_label,
    format_date_dd_mmm_yyyy,
    format_inr,
    format_phone,
    inject_css,
    render_sidebar,
)

st.set_page_config(
    page_title="RepairDesk | Service Requests",
    page_icon="🛠️",
    layout="wide",
)

PRIORITIES = ["Low", "Medium", "High", "Urgent"]
WORKFLOW_STATUSES = ["Open", "Assigned", "In Progress", "Resolved", "Closed"]
REQUEST_STATUSES = ["Open", "Assigned", "In Progress", "Resolved", "Closed", "Cancelled"]

STATUS_HEX = {
    "Open": "#F59E0B",
    "Assigned": "#8B5CF6",
    "In Progress": "#3B82F6",
    "Resolved": "#22C55E",
    "Closed": "#6B7280",
    "Cancelled": "#EF4444",
}

PRIORITY_COLOR_MAP = {
    "Urgent": "#EF4444",
    "High": "#F97316",
    "Medium": "#3B82F6",
    "Low": "#6B7280",
}

DEVICE_CATEGORIES = [
    "Air Conditioner",
    "Refrigerator",
    "Washing Machine",
    "Television",
    "Microwave",
    "Laptop",
    "Mobile Phone",
    "Other",
]

PLOTLY_CFG = {"displayModeBar": False}


def _get_db_conn():
    """Resolves the active SQL Server pyodbc connection from project modules."""
    for mod_name, fn_name in (
        ("data.db", "get_connection"),
        ("data.db", "get_db_connection"),
        ("data.db", "connect_db"),
        ("data.queries", "get_connection"),
        ("data.queries", "get_db_connection"),
        ("db.connection", "get_connection"),
        ("config.db", "get_connection"),
    ):
        try:
            mod = __import__(mod_name, fromlist=[fn_name])
            fn = getattr(mod, fn_name, None)
            if callable(fn):
                conn = fn()
                if conn is not None:
                    return conn
        except Exception:
            continue
    return None


def _current_role_and_user() -> tuple[str, int | str | None]:
    role = str(st.session_state.get("role") or st.session_state.get("user_role") or "Admin").strip()
    uid = st.session_state.get("user_id") or st.session_state.get("customer_id") or st.session_state.get("technician_id")
    return role, uid


def _role_where_sr(role: str, uid) -> tuple[str, list]:
    """Role filter on ServiceRequests (aliased as sr)."""
    r = role.lower()
    if r == "customer" and uid is not None:
        return " AND sr.CustomerID = ? ", [uid]
    if r == "technician" and uid is not None:
        return (
            " AND EXISTS (SELECT 1 FROM RepairJobs rj WHERE rj.RequestID = sr.RequestID AND rj.TechnicianID = ?) ",
            [uid],
        )
    return "", []


def _can_create_request(role: str) -> bool:
    return role.lower() in ("admin", "staff", "manager", "operator", "customer")


def _can_update_status(role: str) -> bool:
    return role.lower() in ("admin", "staff", "manager", "operator", "technician")


def _can_view_phone(role: str) -> bool:
    return role.lower() in ("admin", "staff", "manager", "customer")


def _priority_badge_str(p: str) -> str:
    val = str(p or "Medium").strip()
    icons = {"Urgent": "🔴 Urgent", "High": "🟠 High", "Medium": "🔵 Medium", "Low": "⚪ Low"}
    return icons.get(val, f"🔵 {val}") if val != "—" else "—"


def _status_badge_str(s: str) -> str:
    val = str(s or "Open").strip()
    icons = {
        "Open": "🟡 Open",
        "Assigned": "🟣 Assigned",
        "In Progress": "🔵 In Progress",
        "Resolved": "🟢 Resolved",
        "Closed": "⚫ Closed",
        "Cancelled": "🔴 Cancelled",
    }
    return icons.get(val, val)


def _status_tone(s: str) -> str:
    return {
        "Open": "open",
        "Assigned": "assigned",
        "In Progress": "progress",
        "Resolved": "resolved",
        "Closed": "closed",
        "Cancelled": "cancelled",
    }.get(str(s or "Open"), "neutral")


def _priority_tone(p: str) -> str:
    return {
        "Urgent": "urgent",
        "High": "high",
        "Medium": "medium",
        "Low": "low",
    }.get(str(p or "Medium"), "neutral")


def _fallback_all_requests_df(role: str, uid) -> pd.DataFrame:
    """Fallback using existing get_service_requests() if direct pyodbc connection isn't exposed."""
    df = get_service_requests("All", "All")
    if df is None or df.empty:
        return pd.DataFrame()
    if role.lower() == "customer" and uid is not None and "CustomerID" in df.columns:
        df = df[df["CustomerID"] == uid]
    return df.copy()


@st.cache_data(ttl=60, show_spinner=False)
def _load_summary_pipeline_and_charts(role: str, uid) -> dict:
    """Loads aggregate counts, status pipeline counts, trend, and priority breakdown."""
    empty = {
        "total": 0,
        "open_cnt": 0,
        "in_progress_cnt": 0,
        "resolved_month_cnt": 0,
        "urgent_open_cnt": 0,
        "status_counts": {k: 0 for k in REQUEST_STATUSES},
        "trend_df": pd.DataFrame(columns=["MonthLabel", "Count"]),
        "prio_df": pd.DataFrame(columns=["Priority", "Count"]),
    }
    conn = _get_db_conn()
    today = date.today()
    month_start = date(today.year, today.month, 1)

    if conn is None:
        df = _fallback_all_requests_df(role, uid)
        if df.empty:
            return empty
        st_col = df["RequestStatus"].fillna("Open").astype(str) if "RequestStatus" in df.columns else pd.Series(["Open"] * len(df))
        pr_col = df["Priority"].fillna("Medium").astype(str) if "Priority" in df.columns else pd.Series(["Medium"] * len(df))
        dt_col = pd.to_datetime(df["RequestedAt"], errors="coerce") if "RequestedAt" in df.columns else pd.Series([pd.NaT] * len(df))

        st_map = {k: int((st_col == k).sum()) for k in REQUEST_STATUSES}
        resolved_m = int(((st_col.isin(["Resolved", "Closed"])) & (dt_col.dt.date >= month_start)).sum())
        urgent_open = int(((st_col == "Open") & (pr_col == "Urgent")).sum())

        valid_dt = dt_col.dropna()
        if not valid_dt.empty:
            m_series = valid_dt.dt.to_period("M").value_counts().sort_index()
            trend_df = pd.DataFrame(
                [{"MonthLabel": p.to_timestamp().strftime("%b %Y"), "Count": int(c)} for p, c in m_series.items()]
            )
        else:
            trend_df = pd.DataFrame(columns=["MonthLabel", "Count"])

        prio_order = ["Urgent", "High", "Medium", "Low"]
        prio_df = pd.DataFrame([{"Priority": p, "Count": int((pr_col == p).sum())} for p in prio_order])
        return {
            "total": int(len(df)),
            "open_cnt": st_map.get("Open", 0),
            "in_progress_cnt": st_map.get("In Progress", 0),
            "resolved_month_cnt": resolved_m,
            "urgent_open_cnt": urgent_open,
            "status_counts": st_map,
            "trend_df": trend_df,
            "prio_df": prio_df,
        }

    role_sql, r_params = _role_where_sr(role, uid)
    next_month = date(today.year + (1 if today.month == 12 else 0), 1 if today.month == 12 else today.month + 1, 1)

    sql_kpis = f"""
        SELECT
            COUNT(*) AS TotalRequests,
            SUM(CASE WHEN sr.RequestStatus = 'Open' THEN 1 ELSE 0 END) AS OpenCount,
            SUM(CASE WHEN sr.RequestStatus = 'In Progress' THEN 1 ELSE 0 END) AS InProgressCount,
            SUM(CASE WHEN sr.RequestStatus IN ('Resolved', 'Closed') AND sr.RequestedAt >= ? AND sr.RequestedAt < ? THEN 1 ELSE 0 END) AS ResolvedMonthCount,
            SUM(CASE WHEN sr.RequestStatus = 'Open' AND sr.Priority = 'Urgent' THEN 1 ELSE 0 END) AS UrgentOpenCount
        FROM ServiceRequests sr
        WHERE 1=1 {role_sql}
    """
    sql_status = f"""
        SELECT COALESCE(sr.RequestStatus, 'Open') AS St, COUNT(*) AS Cnt
        FROM ServiceRequests sr
        WHERE 1=1 {role_sql}
        GROUP BY COALESCE(sr.RequestStatus, 'Open')
    """
    sql_trend = f"""
        SELECT
            YEAR(sr.RequestedAt) AS Yr,
            MONTH(sr.RequestedAt) AS Mo,
            COUNT(*) AS Cnt
        FROM ServiceRequests sr
        WHERE sr.RequestedAt IS NOT NULL {role_sql}
        GROUP BY YEAR(sr.RequestedAt), MONTH(sr.RequestedAt)
        ORDER BY YEAR(sr.RequestedAt), MONTH(sr.RequestedAt)
    """
    sql_prio = f"""
        SELECT COALESCE(sr.Priority, 'Medium') AS Prio, COUNT(*) AS Cnt
        FROM ServiceRequests sr
        WHERE 1=1 {role_sql}
        GROUP BY COALESCE(sr.Priority, 'Medium')
    """

    with conn:
        cur = conn.cursor()
        cur.execute(sql_kpis, [month_start, next_month] + r_params)
        k_row = cur.fetchone()

        cur.execute(sql_status, r_params)
        st_map = {k: 0 for k in REQUEST_STATUSES}
        for r in cur.fetchall():
            st_map[str(r[0])] = int(r[1] or 0)

        cur.execute(sql_trend, r_params)
        t_rows = []
        for yr, mo, cnt in cur.fetchall():
            if yr and mo:
                lbl = date(int(yr), int(mo), 1).strftime("%b %Y")
                t_rows.append({"MonthLabel": lbl, "Count": int(cnt or 0)})

        cur.execute(sql_prio, r_params)
        p_raw = {str(r[0]): int(r[1] or 0) for r in cur.fetchall()}

    prio_order = ["Urgent", "High", "Medium", "Low"]
    prio_df = pd.DataFrame([{"Priority": p, "Count": p_raw.get(p, 0)} for p in prio_order])
    trend_df = pd.DataFrame(t_rows) if t_rows else pd.DataFrame(columns=["MonthLabel", "Count"])

    return {
        "total": int(k_row[0] or 0) if k_row else 0,
        "open_cnt": int(k_row[1] or 0) if k_row else 0,
        "in_progress_cnt": int(k_row[2] or 0) if k_row else 0,
        "resolved_month_cnt": int(k_row[3] or 0) if k_row else 0,
        "urgent_open_cnt": int(k_row[4] or 0) if k_row else 0,
        "status_counts": st_map,
        "trend_df": trend_df,
        "prio_df": prio_df,
    }


@st.cache_data(ttl=60, show_spinner=False)
def _load_city_options(role: str, uid) -> list[str]:
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_all_requests_df(role, uid)
        if df.empty or "City" not in df.columns:
            return []
        return sorted([str(x).strip() for x in df["City"].dropna().unique() if str(x).strip()])
    role_sql, r_params = _role_where_sr(role, uid)
    sql = f"""
        SELECT DISTINCT c.City
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        WHERE 1=1 {role_sql} AND c.City IS NOT NULL AND LTRIM(RTRIM(c.City)) <> ''
        ORDER BY c.City
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, r_params)
        return [str(r[0]).strip() for r in cur.fetchall() if r[0]]


def _build_where(filters: dict, role: str, uid) -> tuple[str, list]:
    role_sql, params = _role_where_sr(role, uid)
    clause = f" WHERE 1=1 {role_sql} "

    q = (filters.get("q") or "").strip()
    if q:
        like_s = f"%{q}%"
        if q.isdigit():
            clause += (
                " AND (sr.RequestID = ? OR c.FullName LIKE ? OR c.PhoneNumber LIKE ? "
                "OR p.SerialNumber LIKE ? OR sr.ComplaintDescription LIKE ?) "
            )
            params.extend([int(q), like_s, like_s, like_s, like_s])
        else:
            clause += (
                " AND (c.FullName LIKE ? OR c.PhoneNumber LIKE ? OR p.SerialNumber LIKE ? "
                "OR sr.ComplaintDescription LIKE ?) "
            )
            params.extend([like_s, like_s, like_s, like_s])

    st_val = filters.get("status")
    if st_val and st_val != "All":
        clause += " AND sr.RequestStatus = ? "
        params.append(st_val)

    pr_val = filters.get("priority")
    if pr_val and pr_val != "All":
        clause += " AND sr.Priority = ? "
        params.append(pr_val)

    cat_val = filters.get("category")
    if cat_val and cat_val != "All":
        clause += " AND p.DeviceCategory = ? "
        params.append(cat_val)

    city_val = filters.get("city")
    if city_val and city_val != "All":
        clause += " AND c.City = ? "
        params.append(city_val)

    d_range = filters.get("date_range")
    if isinstance(d_range, (tuple, list)) and len(d_range) == 2 and d_range[0] and d_range[1]:
        start_dt = datetime.combine(d_range[0], datetime.min.time())
        end_dt = datetime.combine(d_range[1], datetime.max.time())
        clause += " AND sr.RequestedAt >= ? AND sr.RequestedAt <= ? "
        params.extend([start_dt, end_dt])

    return clause, params


def _order_by_sql(sort_opt: str) -> str:
    return {
        "Newest first": "sr.RequestedAt DESC, sr.RequestID DESC",
        "Oldest first": "sr.RequestedAt ASC, sr.RequestID ASC",
        "Highest priority first": (
            "CASE sr.Priority WHEN 'Urgent' THEN 1 WHEN 'High' THEN 2 WHEN 'Medium' THEN 3 WHEN 'Low' THEN 4 ELSE 5 END, "
            "sr.RequestedAt DESC"
        ),
        "Longest waiting": (
            "CASE WHEN sr.RequestStatus IN ('Closed', 'Cancelled', 'Resolved') THEN 1 ELSE 0 END, "
            "sr.RequestedAt ASC"
        ),
    }.get(sort_opt, "sr.RequestedAt DESC, sr.RequestID DESC")


@st.cache_data(ttl=60, show_spinner=False)
def _query_requests_page(filters: dict, sort_by: str, page: int, page_size: int, role: str, uid) -> tuple[pd.DataFrame, int]:
    """Queries one page of service requests via OFFSET / FETCH NEXT."""
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_all_requests_df(role, uid)
        if df.empty:
            return pd.DataFrame(), 0
        st_val = filters.get("status")
        if st_val and st_val != "All" and "RequestStatus" in df.columns:
            df = df[df["RequestStatus"] == st_val]
        pr_val = filters.get("priority")
        if pr_val and pr_val != "All" and "Priority" in df.columns:
            df = df[df["Priority"] == pr_val]
        cat_val = filters.get("category")
        if cat_val and cat_val != "All" and "DeviceCategory" in df.columns:
            df = df[df["DeviceCategory"] == cat_val]
        city_val = filters.get("city")
        if city_val and city_val != "All" and "City" in df.columns:
            df = df[df["City"] == city_val]
        q = (filters.get("q") or "").strip().lower()
        if q:
            mask = pd.Series(False, index=df.index)
            for col in ("RequestID", "CustomerName", "FullName", "PhoneNumber", "SerialNumber", "ComplaintDescription"):
                if col in df.columns:
                    mask = mask | df[col].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            df = df[mask]
        total_cnt = int(len(df))
        offset = max(0, (page - 1) * page_size)
        return df.iloc[offset : offset + page_size].copy(), total_cnt

    where_sql, params = _build_where(filters, role, uid)
    order_sql = _order_by_sql(sort_by)
    offset = max(0, (page - 1) * page_size)

    count_sql = f"""
        SELECT COUNT(*)
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        {where_sql}
    """
    data_sql = f"""
        SELECT
            sr.RequestID,
            sr.RequestedAt,
            c.FullName AS CustomerName,
            p.BrandName,
            p.ModelName,
            sr.ComplaintDescription,
            sr.Priority,
            sr.RequestStatus
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        {where_sql}
        ORDER BY {order_sql}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """

    with conn:
        cur = conn.cursor()
        cur.execute(count_sql, params)
        total_cnt = int(cur.fetchone()[0] or 0)
        cur.execute(data_sql, params + [offset, page_size])
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()

    df = pd.DataFrame.from_records(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    return df, total_cnt


@st.cache_data(ttl=60, show_spinner=False)
def _query_all_filtered_requests(filters: dict, sort_by: str, role: str, uid) -> pd.DataFrame:
    conn = _get_db_conn()
    if conn is None:
        df, _ = _query_requests_page(filters, sort_by, 1, 100000, role, uid)
        return df
    where_sql, params = _build_where(filters, role, uid)
    order_sql = _order_by_sql(sort_by)
    sql = f"""
        SELECT
            sr.RequestID,
            sr.RequestedAt,
            c.FullName AS CustomerName,
            p.BrandName,
            p.ModelName,
            p.DeviceCategory,
            p.SerialNumber,
            sr.ComplaintDescription,
            sr.Priority,
            sr.RequestStatus
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        {where_sql}
        ORDER BY {order_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
    return pd.DataFrame.from_records(rows, columns=cols) if rows else pd.DataFrame(columns=cols)


@st.cache_data(ttl=60, show_spinner=False)
def _check_single_match_id(filters: dict, role: str, uid) -> int | None:
    """If search text is a request number or yields a single match, returns RequestID."""
    q = (filters.get("q") or "").strip()
    if not q:
        return None
    conn = _get_db_conn()
    if conn is None:
        return None
    role_sql, r_params = _role_where_sr(role, uid)
    if q.isdigit():
        sql = f"SELECT sr.RequestID FROM ServiceRequests sr WHERE sr.RequestID = ? {role_sql}"
        with conn:
            cur = conn.cursor()
            cur.execute(sql, [int(q)] + r_params)
            rows = [int(r[0]) for r in cur.fetchall()]
        return rows[0] if len(rows) == 1 else None

    where_sql, params = _build_where(filters, role, uid)
    sql = f"""
        SELECT TOP 2 sr.RequestID
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        {where_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = [int(r[0]) for r in cur.fetchall()]
    return rows[0] if len(rows) == 1 else None


@st.cache_data(ttl=60, show_spinner=False)
def _check_existing_open_request(product_id: int) -> int | None:
    conn = _get_db_conn()
    if conn is None:
        return None
    sql = """
        SELECT TOP 1 RequestID
        FROM ServiceRequests
        WHERE ProductID = ? AND RequestStatus IN ('Open', 'Assigned', 'In Progress')
        ORDER BY RequestID DESC
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [int(product_id)])
        row = cur.fetchone()
    return int(row[0]) if row else None


@st.cache_data(ttl=60, show_spinner=False)
def _load_request_detail(request_id: int, role: str, uid) -> dict | None:
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_all_requests_df(role, uid)
        if df.empty or "RequestID" not in df.columns:
            return None
        match = df[df["RequestID"] == int(request_id)]
        return match.iloc[0].to_dict() if not match.empty else None
    role_sql, params = _role_where_sr(role, uid)
    sql = f"""
        SELECT
            sr.RequestID,
            sr.CustomerID,
            sr.ProductID,
            sr.ComplaintDescription,
            sr.Priority,
            sr.RequestStatus,
            sr.RequestedAt,
            c.FullName AS CustomerName,
            c.PhoneNumber,
            c.Email,
            c.City,
            c.State,
            c.Address,
            p.DeviceCategory,
            p.BrandName,
            p.ModelName,
            p.SerialNumber,
            p.PurchaseDate,
            p.WarrantyExpiryDate
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        WHERE sr.RequestID = ? {role_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [int(request_id)] + params)
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


@st.cache_data(ttl=60, show_spinner=False)
def _load_request_stats_and_tabs(request_id: int) -> dict:
    """Loads stat card figures and linked jobs/invoices rows for a request."""
    conn = _get_db_conn()
    out = {
        "jobs_count": 0,
        "tech_name": "Unassigned",
        "total_billed": 0.0,
        "balance_due": 0.0,
        "jobs_df": pd.DataFrame(),
        "invoices_df": pd.DataFrame(),
    }
    if conn is None:
        linked = get_request_linked_jobs_and_invoices(request_id)
        if linked is not None and not linked.empty:
            out["jobs_df"] = linked
            out["jobs_count"] = int(len(linked))
        return out

    with conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                rj.JobID,
                t.FullName AS TechnicianName,
                t.Specialization,
                rj.DiagnosisNotes,
                rj.LabourCharge,
                rj.JobStatus
            FROM RepairJobs rj
            LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
            WHERE rj.RequestID = ?
            ORDER BY rj.JobID DESC
            """,
            [int(request_id)],
        )
        j_cols = [d[0] for d in cur.description]
        j_rows = cur.fetchall()
        j_df = pd.DataFrame.from_records(j_rows, columns=j_cols) if j_rows else pd.DataFrame(columns=j_cols)
        out["jobs_df"] = j_df
        out["jobs_count"] = int(len(j_df))

        if not j_df.empty:
            techs = [str(x).strip() for x in j_df["TechnicianName"].dropna().unique() if str(x).strip()]
            if techs:
                out["tech_name"] = techs[0]

        cur.execute(
            """
            SELECT
                i.InvoiceID,
                i.InvoiceDate,
                sp.PartName,
                rp.QuantityUsed,
                i.TotalAmount,
                i.PaymentStatus
            FROM Invoices i
            LEFT JOIN RepairJobs rj ON i.RequestID = rj.RequestID
            LEFT JOIN RepairParts rp ON rj.JobID = rp.JobID
            LEFT JOIN SpareParts sp ON rp.PartID = sp.PartID
            WHERE i.RequestID = ?
            ORDER BY i.InvoiceID DESC
            """,
            [int(request_id)],
        )
        i_cols = [d[0] for d in cur.description]
        i_rows = cur.fetchall()
        i_df = pd.DataFrame.from_records(i_rows, columns=i_cols) if i_rows else pd.DataFrame(columns=i_cols)
        out["invoices_df"] = i_df

        cur.execute(
            """
            SELECT
                COALESCE(SUM(TotalAmount), 0) AS TotalBilled,
                COALESCE(SUM(CASE WHEN LOWER(COALESCE(PaymentStatus, '')) <> 'paid' THEN TotalAmount ELSE 0 END), 0) AS BalanceDue
            FROM Invoices
            WHERE RequestID = ?
            """,
            [int(request_id)],
        )
        b_row = cur.fetchone()
        if b_row:
            out["total_billed"] = float(b_row[0] or 0.0)
            out["balance_due"] = float(b_row[1] or 0.0)

    return out


@st.cache_data(ttl=60, show_spinner=False)
def _load_technicians(category: str | None = None) -> list[dict]:
    conn = _get_db_conn()
    if conn is None:
        return []
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT TechnicianID, FullName, Specialization FROM Technicians ORDER BY FullName")
        rows = cur.fetchall()
    all_techs = [{"id": int(r[0]), "name": str(r[1]), "spec": str(r[2] or "General")} for r in rows]
    if category:
        cat_l = category.lower()
        matched = [t for t in all_techs if cat_l in t["spec"].lower() or t["spec"].lower() in cat_l]
        if matched:
            return matched
    return all_techs


def _transition_request_transactional(
    request_id: int,
    new_status: str,
    technician_id: int | None = None,
) -> None:
    """Runs status transition (and optional technician assignment) in a SQL Server transaction."""
    conn = _get_db_conn()
    if conn is None:
        update_service_request_status(request_id, new_status)
        return

    with conn:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION")
        try:
            cur.execute(
                "UPDATE ServiceRequests SET RequestStatus = ? WHERE RequestID = ?",
                [new_status, int(request_id)],
            )
            if new_status == "Assigned" and technician_id is not None:
                cur.execute(
                    "SELECT COUNT(*) FROM RepairJobs WHERE RequestID = ?",
                    [int(request_id)],
                )
                has_job = int(cur.fetchone()[0] or 0) > 0
                if has_job:
                    cur.execute(
                        "UPDATE RepairJobs SET TechnicianID = ?, JobStatus = 'Assigned' WHERE RequestID = ?",
                        [int(technician_id), int(request_id)],
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO RepairJobs (RequestID, TechnicianID, JobStatus, LabourCharge)
                        VALUES (?, ?, 'Assigned', 0)
                        """,
                        [int(request_id), int(technician_id)],
                    )
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise


def _reset_search_to_overview() -> None:
    st.session_state["sr_filters"] = {
        "q": "",
        "status": "All",
        "priority": "All",
        "category": "All",
        "city": "All",
        "date_range": None,
    }
    st.session_state["sr_page"] = 1
    st.session_state["request_search_active"] = False
    st.session_state["selected_request_id"] = None


@st.dialog("New service request")
def _open_create_request_dialog(role: str, uid) -> None:
    if not _can_create_request(role):
        st.error("Your current role does not have permission to create service requests.")
        return

    try:
        cust_df = get_customers("")
    except Exception as exc:
        st.error(f"Could not load customers: {exc}")
        return

    if role.lower() == "customer" and uid is not None and not cust_df.empty and "CustomerID" in cust_df.columns:
        cust_df = cust_df[cust_df["CustomerID"] == uid]

    if cust_df is None or cust_df.empty:
        st.warning("No customers found.")
        return

    cust_labels = []
    cust_map = {}
    for _, r in cust_df.iterrows():
        cid = int(r["CustomerID"])
        lbl = f"{r.get('FullName') or 'Customer'} · {format_phone(r.get('PhoneNumber'))} · {r.get('City') or '—'}"
        cust_labels.append(lbl)
        cust_map[lbl] = cid

    st.markdown("**Customer**")
    chosen_cust = st.selectbox("Customer *", cust_labels, key="dlg_sr_cust")
    cid = cust_map[chosen_cust]

    try:
        prods_df = get_customer_products(cid)
    except Exception as exc:
        st.error(f"Could not load customer products: {exc}")
        return

    if prods_df is None or prods_df.empty:
        st.info("No products yet")
        if st.button("Register a product", key="dlg_go_products"):
            st.session_state["active_page"] = "Products"
            st.rerun()
        return

    prod_labels = []
    prod_map = {}
    for _, p in prods_df.iterrows():
        pid = int(p["ProductID"])
        lbl = f"{p.get('BrandName') or ''} {p.get('ModelName') or ''} · {p.get('SerialNumber') or '—'}".strip()
        prod_labels.append(lbl)
        prod_map[lbl] = pid

    chosen_prod = st.selectbox("Product *", prod_labels, key="dlg_sr_prod")
    selected_pid = prod_map[chosen_prod]

    existing_open_id = _check_existing_open_request(selected_pid)
    if existing_open_id is not None:
        st.warning(f"This product already has an open request #{existing_open_id}.")

    st.markdown("**Issue**")
    prio = st.selectbox("Priority", PRIORITIES, index=1, key="dlg_sr_prio")
    complaint = st.text_area(
        "Complaint description *",
        placeholder="Describe the issue in at least 10 characters...",
        key="dlg_sr_complaint",
    )
    st.caption(f"{len(complaint or '')} characters (minimum 10 characters)")

    err_slot = st.empty()
    b1, b2 = st.columns(2)
    submit_btn = b1.button("Create request", type="primary", use_container_width=True)
    cancel_btn = b2.button("Cancel", use_container_width=True)

    if cancel_btn:
        st.rerun()

    if submit_btn:
        clean_desc = (complaint or "").strip()
        if len(clean_desc) < 10:
            err_slot.error("Please enter at least 10 characters for the complaint description.")
            return
        try:
            with st.spinner("Creating service request..."):
                new_id = create_service_request(selected_pid, clean_desc, prio, "Open")
            st.cache_data.clear()
            st.toast(f"Request #{new_id} created")
            if new_id:
                st.session_state["selected_request_id"] = int(new_id)
            st.rerun()
        except Exception as exc:
            err_slot.error(f"Could not create service request: {exc}")


@st.dialog("Assign technician")
def _open_assign_tech_dialog(request_id: int, category: str | None) -> None:
    techs = _load_technicians(category)
    if not techs:
        st.warning("No technicians available.")
        return

    labels = [f"{t['name']} · {t['spec']}" for t in techs]
    id_map = {f"{t['name']} · {t['spec']}": t["id"] for t in techs}
    picked = st.selectbox("Technician *", labels, key="dlg_assign_tech_pick")
    confirm_chk = st.checkbox("Confirm technician assignment and set status to Assigned", value=True)

    c1, c2 = st.columns(2)
    if c1.button("Confirm assignment", type="primary", use_container_width=True, disabled=not confirm_chk):
        try:
            with st.spinner("Assigning technician..."):
                _transition_request_transactional(request_id, "Assigned", technician_id=id_map[picked])
            st.cache_data.clear()
            st.toast(f"Request #{request_id} assigned")
            st.rerun()
        except Exception as exc:
            st.error(f"Assignment failed: {exc}")
    if c2.button("Cancel", use_container_width=True):
        st.rerun()


def _render_status_action_dialog(request_id: int, target_status: str, title: str, prompt_msg: str) -> None:
    @st.dialog(title)
    def _dlg():
        st.write(prompt_msg)
        ok = st.checkbox("Confirm action", value=True, key=f"chk_{target_status}_{request_id}")
        c1, c2 = st.columns(2)
        if c1.button("Confirm", type="primary", use_container_width=True, disabled=not ok):
            try:
                with st.spinner("Updating status..."):
                    _transition_request_transactional(request_id, target_status)
                st.cache_data.clear()
                st.toast(f"Request #{request_id} updated to {target_status}")
                st.rerun()
            except Exception as exc:
                st.error(f"Status update failed: {exc}")
        if c2.button("Cancel", use_container_width=True):
            st.rerun()

    _dlg()


def _render_detail_page(request_id: int, role: str, uid) -> None:
    if st.button("← Back to results", key="sr_detail_back"):
        st.session_state["selected_request_id"] = None
        st.rerun()

    try:
        with st.spinner("Loading request details..."):
            req = _load_request_detail(request_id, role, uid)
    except Exception as exc:
        st.error(f"Could not load request details: {exc}")
        return

    if not req:
        st.warning("Service request not found or not accessible under your current role.")
        return

    cur_status = str(req.get("RequestStatus") or "Open")
    cur_prio = str(req.get("Priority") or "Medium")
    raised_raw = req.get("RequestedAt")
    raised_fmt = format_date_dd_mmm_yyyy(raised_raw)
    age_fmt = format_age_label(raised_raw)
    dev_line = f"{str(req.get('BrandName') or '').strip()} {str(req.get('ModelName') or '').strip()}".strip() or "—"

    st.markdown(
        f'<div style="font-size:12.5px; color:#94A3B8; margin:8px 0 14px 0;">'
        f'Service Requests / <span style="color:#F8FAFC;">#{request_id}</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="saas-card section-gap">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px;">
                <div>
                    <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
                        <span style="font-size:24px; font-weight:700; color:#F8FAFC;">Request #{request_id}</span>
                        {badge(_status_badge_str(cur_status), _status_tone(cur_status))}
                        {badge(_priority_badge_str(cur_prio), _priority_tone(cur_prio))}
                    </div>
                    <div style="color:#94A3B8; font-size:13px; margin-top:6px;">
                        Raised {raised_fmt} · {age_fmt}
                    </div>
                    <div style="color:#E2E8F0; font-size:14px; font-weight:500; margin-top:6px;">
                        {dev_line}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
    st.markdown('<div style="font-size:13px; font-weight:600; color:#CBD5E1;">Status Tracker</div>', unsafe_allow_html=True)
    if cur_status == "Cancelled":
        st.markdown('<div class="stepper-wrap"><div class="step-item step-cancelled">🔴 Cancelled</div></div>', unsafe_allow_html=True)
    else:
        cur_idx = WORKFLOW_STATUSES.index(cur_status) if cur_status in WORKFLOW_STATUSES else 0
        steps_html = []
        for idx, step_name in enumerate(WORKFLOW_STATUSES):
            cls = "step-item"
            if idx < cur_idx:
                cls += " step-done"
            elif idx == cur_idx:
                cls += " step-current"
            steps_html.append(f'<div class="{cls}">{step_name}</div>')
        st.markdown(f'<div class="stepper-wrap">{"".join(steps_html)}</div>', unsafe_allow_html=True)

    if _can_update_status(role):
        act_cols = st.columns(4)
        if cur_status == "Open":
            if act_cols[0].button("Assign technician", type="primary", key="act_assign_tech"):
                _open_assign_tech_dialog(request_id, req.get("DeviceCategory"))
            if act_cols[1].button("Cancel request", key="act_cancel_open"):
                _render_status_action_dialog(request_id, "Cancelled", "Cancel request", f"Cancel Request #{request_id}?")
        elif cur_status == "Assigned":
            if act_cols[0].button("Start work", type="primary", key="act_start_work"):
                _render_status_action_dialog(request_id, "In Progress", "Start work", f"Move Request #{request_id} to In Progress?")
            if act_cols[1].button("Cancel request", key="act_cancel_assigned"):
                _render_status_action_dialog(request_id, "Cancelled", "Cancel request", f"Cancel Request #{request_id}?")
        elif cur_status == "In Progress":
            if act_cols[0].button("Mark resolved", type="primary", key="act_mark_resolved"):
                _render_status_action_dialog(request_id, "Resolved", "Mark resolved", f"Mark Request #{request_id} as Resolved?")
        elif cur_status == "Resolved":
            if act_cols[0].button("Close request", type="primary", key="act_close_req"):
                _render_status_action_dialog(request_id, "Closed", "Close request", f"Close Request #{request_id}?")
            if act_cols[1].button("Reopen", key="act_reopen_req"):
                _render_status_action_dialog(request_id, "Open", "Reopen request", f"Reopen Request #{request_id} to Open?")
    st.markdown("</div>", unsafe_allow_html=True)

    try:
        info = _load_request_stats_and_tabs(request_id)
    except Exception as exc:
        st.error(f"Could not load linked records: {exc}")
        info = {"jobs_count": 0, "tech_name": "Unassigned", "total_billed": 0.0, "balance_due": 0.0, "jobs_df": pd.DataFrame(), "invoices_df": pd.DataFrame()}

    bal_due = float(info["balance_due"])
    bal_style = "color:#F87171;" if bal_due > 0 else "color:#F8FAFC;"

    st1, st2, st3, st4 = st.columns(4)
    st1.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Repair Jobs</div><div class="mini-stat-val">{info["jobs_count"]:,}</div></div>',
        unsafe_allow_html=True,
    )
    st2.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Technician</div><div class="mini-stat-val">{info["tech_name"]}</div></div>',
        unsafe_allow_html=True,
    )
    st3.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Total Billed</div><div class="mini-stat-val">{format_inr(info["total_billed"])}</div></div>',
        unsafe_allow_html=True,
    )
    st4.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Balance Due</div><div class="mini-stat-val" style="{bal_style}">{format_inr(bal_due)}</div></div>',
        unsafe_allow_html=True,
    )

    t_comp, t_jobs, t_inv = st.tabs(["Complaint & Device", "Repair Jobs & Technician", "Invoices & Parts"])

    with t_comp:
        complaint_txt = str(req.get("ComplaintDescription") or "—")
        st.markdown(f'<div class="quote-box">“{complaint_txt}”</div>', unsafe_allow_html=True)

        exp_raw = req.get("WarrantyExpiryDate")
        w_label = "—"
        if exp_raw:
            try:
                ed = exp_raw.date() if hasattr(exp_raw, "date") else date.fromisoformat(str(exp_raw)[:10])
                diff = (ed - date.today()).days
                w_label = f"🟢 Active · {diff} days left" if diff >= 0 else "🔴 Expired"
            except Exception:
                w_label = "—"

        phone_str = format_phone(req.get("PhoneNumber")) if _can_view_phone(role) else "—"
        pairs = [
            ("Priority", cur_prio),
            ("Category", str(req.get("DeviceCategory") or "—")),
            ("Brand", str(req.get("BrandName") or "—")),
            ("Model", str(req.get("ModelName") or "—")),
            ("Serial Number", str(req.get("SerialNumber") or "—")),
            ("Purchase Date", format_date_dd_mmm_yyyy(req.get("PurchaseDate"))),
            ("Warranty Status", w_label),
            ("Customer Name", str(req.get("CustomerName") or "—")),
            ("Phone", phone_str),
            ("City", str(req.get("City") or "—")),
            ("Address", str(req.get("Address") or "—")),
        ]
        st.markdown('<div class="saas-card">', unsafe_allow_html=True)
        for k, v in pairs:
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid #2A2E3B;">'
                f'<span style="color:#94A3B8; font-size:13px;">{k}</span>'
                f'<span style="color:#F8FAFC; font-weight:500; font-size:13px;">{v}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with t_jobs:
        j_df = info["jobs_df"]
        if j_df is None or j_df.empty:
            st.markdown('<div class="saas-card">', unsafe_allow_html=True)
            st.markdown("No repair job yet. Assign a technician to get started.")
            if cur_status == "Open" and _can_update_status(role):
                if st.button("Assign technician", type="primary", key="empty_job_assign_btn"):
                    _open_assign_tech_dialog(request_id, req.get("DeviceCategory"))
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            formatted_jobs = []
            for _, r in j_df.iterrows():
                jid = r.get("JobID")
                formatted_jobs.append(
                    {
                        "Job ID": f"#{int(jid)}" if pd.notna(jid) else "—",
                        "Technician": str(r.get("TechnicianName") or "Unassigned"),
                        "Specialization": str(r.get("Specialization") or "—"),
                        "Diagnosis Notes": str(r.get("DiagnosisNotes") or "—"),
                        "Labour Charge": format_inr(r.get("LabourCharge")),
                        "Status": _status_badge_str(str(r.get("JobStatus") or "Pending")),
                    }
                )
            st.dataframe(pd.DataFrame(formatted_jobs), use_container_width=True, hide_index=True)

    with t_inv:
        i_df = info["invoices_df"]
        if i_df is None or i_df.empty:
            st.markdown('<div class="saas-card">', unsafe_allow_html=True)
            st.markdown("No invoices or spare parts recorded for this request yet.")
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            formatted_inv = []
            for _, r in i_df.iterrows():
                iid = r.get("InvoiceID")
                part_n = str(r.get("PartName") or "").strip()
                qty_v = r.get("QuantityUsed")
                if part_n and pd.notna(qty_v):
                    parts_lbl = f"{part_n} × {int(qty_v)}"
                elif part_n:
                    parts_lbl = part_n
                else:
                    parts_lbl = "—"

                p_stat = str(r.get("PaymentStatus") or "Unpaid").strip().lower()
                if "paid" in p_stat and "un" not in p_stat and "part" not in p_stat:
                    pay_lbl = "🟢 Paid"
                elif "part" in p_stat:
                    pay_lbl = "🟠 Partial"
                else:
                    pay_lbl = "🔴 Unpaid"

                formatted_inv.append(
                    {
                        "Invoice No.": f"INV-{int(iid)}" if pd.notna(iid) else "—",
                        "Date": format_date_dd_mmm_yyyy(r.get("InvoiceDate")),
                        "Parts Used": parts_lbl,
                        "Amount": format_inr(r.get("TotalAmount")),
                        "Payment Status": pay_lbl,
                    }
                )
            st.dataframe(pd.DataFrame(formatted_inv), use_container_width=True, hide_index=True)


def render() -> None:
    inject_css()

    st.session_state.setdefault("request_search_active", False)
    st.session_state.setdefault("selected_request_id", None)
    st.session_state.setdefault("sr_page", 1)
    st.session_state.setdefault("sr_page_size", 15)
    st.session_state.setdefault("sr_sort", "Newest first")
    st.session_state.setdefault(
        "sr_filters",
        {
            "q": "",
            "status": "All",
            "priority": "All",
            "category": "All",
            "city": "All",
            "date_range": None,
        },
    )

    role, uid = _current_role_and_user()
    try:
        db_ok = bool(check_db_connection())
    except Exception:
        db_ok = _get_db_conn() is not None

    render_sidebar(active_page="Service Requests", db_connected=db_ok)

    if st.session_state.get("selected_request_id") is not None:
        _render_detail_page(int(st.session_state["selected_request_id"]), role, uid)
        return

    filters = st.session_state["sr_filters"]
    search_active = bool(st.session_state.get("request_search_active", False))

    h_l, h_r = st.columns([2.6, 1.4], vertical_alignment="center")
    with h_l:
        st.markdown(
            """
            <div class="section-gap">
                <h1 style="font-size:28px; font-weight:600; color:#F8FAFC; margin:0; letter-spacing:-0.02em;">Service Requests</h1>
                <p style="font-size:13.5px; color:#94A3B8; margin:4px 0 0 0;">Track complaints from request to resolution</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h_r:
        c_new, c_exp = st.columns(2)
        if c_new.button("+ New Request", type="primary", use_container_width=True, disabled=not _can_create_request(role)):
            _open_create_request_dialog(role, uid)

        csv_bytes = b""
        if search_active:
            try:
                all_filt = _query_all_filtered_requests(filters, st.session_state["sr_sort"], role, uid)
                if not all_filt.empty:
                    buf = io.StringIO()
                    all_filt.to_csv(buf, index=False)
                    csv_bytes = buf.getvalue().encode("utf-8")
            except Exception as exc:
                st.error(f"Could not export CSV: {exc}")

        c_exp.download_button(
            "Export CSV",
            data=csv_bytes,
            file_name="service_requests_filtered.csv",
            mime="text/csv",
            use_container_width=True,
            disabled=not search_active or len(csv_bytes) == 0,
        )

    try:
        with st.spinner("Loading request metrics..."):
            agg = _load_summary_pipeline_and_charts(role, uid)
    except Exception as exc:
        st.error(f"Could not load request summary: {exc}")
        agg = {
            "total": 0,
            "open_cnt": 0,
            "in_progress_cnt": 0,
            "resolved_month_cnt": 0,
            "urgent_open_cnt": 0,
            "status_counts": {k: 0 for k in REQUEST_STATUSES},
            "trend_df": pd.DataFrame(),
            "prio_df": pd.DataFrame(),
        }

    k1, k2, k3, k4 = st.columns(4)
    kpi_items = [
        (k1, "📝", "rgba(79,140,255,0.15)", "Total Requests", f"{agg['total']:,}", "All recorded tickets"),
        (k2, "🟡", "rgba(245,158,11,0.15)", "Open", f"{agg['open_cnt']:,}", "Needs assignment"),
        (k3, "🔵", "rgba(59,130,246,0.15)", "In Progress", f"{agg['in_progress_cnt']:,}", "Actively being repaired"),
        (k4, "🟢", "rgba(34,197,94,0.15)", "Resolved This Month", f"{agg['resolved_month_cnt']:,}", "Resolved or closed this month"),
    ]
    for col, ic, bg, lbl, val, cap in kpi_items:
        col.markdown(
            f"""
            <div class="kpi-card section-gap">
                <div class="kpi-icon" style="background:{bg};">{ic}</div>
                <div>
                    <div class="kpi-label">{lbl}</div>
                    <div class="kpi-value">{val}</div>
                    <div class="kpi-caption">{cap}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st_counts = agg["status_counts"]
    st.markdown('<div style="font-size:14px; font-weight:600; color:#CBD5E1; margin-bottom:10px;">Status Pipeline</div>', unsafe_allow_html=True)
    pipe_cols = st.columns(len(REQUEST_STATUSES))
    for idx, st_name in enumerate(REQUEST_STATUSES):
        hex_c = STATUS_HEX.get(st_name, "#64748B")
        cnt = int(st_counts.get(st_name, 0))
        with pipe_cols[idx]:
            st.markdown(
                f"""
                <div style="background:#1A1D27; border:1px solid #2A2E3B; border-top:3px solid {hex_c}; border-radius:12px; padding:12px 12px 8px 12px; margin-bottom:6px;">
                    <div style="font-size:12px; color:#94A3B8; font-weight:500;">{st_name}</div>
                    <div style="font-size:20px; font-weight:700; color:#F8FAFC; margin-top:2px;">{cnt:,}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(f"Filter {st_name}", key=f"pipe_btn_{st_name}", use_container_width=True):
                st.session_state["sr_filters"] = {
                    "q": "",
                    "status": st_name,
                    "priority": "All",
                    "category": "All",
                    "city": "All",
                    "date_range": None,
                }
                st.session_state["sr_page"] = 1
                st.session_state["request_search_active"] = True
                st.rerun()

    st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)

    city_opts = ["All"] + _load_city_options(role, uid)
    cat_opts = ["All"] + DEVICE_CATEGORIES

    st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
    with st.form("sr_search_form", clear_on_submit=False):
        q_input = st.text_input(
            "🔍 Search service requests",
            value=filters.get("q", ""),
            placeholder="Search by request ID, customer name, phone, serial number or complaint",
            help="Search across request ID, customer name, phone number, serial number, and complaint description.",
        )
        st.caption("Tip: type a request number like 200 to open it directly.")

        f1, f2, f3, f4, f5 = st.columns([1.2, 1.1, 1.3, 1.1, 1.4])
        st_all_opts = ["All"] + REQUEST_STATUSES
        s_idx = st_all_opts.index(filters.get("status")) if filters.get("status") in st_all_opts else 0
        sel_status = f1.selectbox("Status", st_all_opts, index=s_idx, help="Filter by workflow status.")

        pr_all_opts = ["All"] + PRIORITIES
        p_idx = pr_all_opts.index(filters.get("priority")) if filters.get("priority") in pr_all_opts else 0
        sel_prio = f2.selectbox("Priority", pr_all_opts, index=p_idx, help="Filter by ticket priority.")

        c_idx = cat_opts.index(filters.get("category")) if filters.get("category") in cat_opts else 0
        sel_cat = f3.selectbox("Device category", cat_opts, index=c_idx, help="Filter by product category.")

        ci_idx = city_opts.index(filters.get("city")) if filters.get("city") in city_opts else 0
        sel_city = f4.selectbox("City", city_opts, index=ci_idx, help="Filter by customer city.")

        sel_dates = f5.date_input(
            "Date range",
            value=filters.get("date_range") or (),
            help="Filter by request creation date range.",
        )

        b_s, b_all, b_clr = st.columns([1.1, 1.4, 0.8])
        do_search = b_s.form_submit_button("Search", type="primary")
        show_all_txt = "Show my requests" if role.lower() == "customer" else "Show all requests"
        do_all = b_all.form_submit_button(show_all_txt)
        do_clr = b_clr.form_submit_button("Clear")

    st.markdown("</div>", unsafe_allow_html=True)

    if do_clr:
        st.cache_data.clear()
        _reset_search_to_overview()
        st.rerun()

    if do_all:
        st.session_state["sr_filters"] = {
            "q": "",
            "status": "All",
            "priority": "All",
            "category": "All",
            "city": "All",
            "date_range": None,
        }
        st.session_state["sr_page"] = 1
        st.session_state["request_search_active"] = True
        st.rerun()

    if do_search:
        candidate_filters = {
            "q": (q_input or "").strip(),
            "status": sel_status,
            "priority": sel_prio,
            "category": sel_cat,
            "city": sel_city,
            "date_range": sel_dates if isinstance(sel_dates, (tuple, list)) and len(sel_dates) == 2 else None,
        }
        has_any = bool(
            candidate_filters["q"]
            or sel_status != "All"
            or sel_prio != "All"
            or sel_cat != "All"
            or sel_city != "All"
            or candidate_filters["date_range"] is not None
        )
        if not has_any:
            st.info("Enter a search term or select a filter, or click 'Show all requests'.")
        else:
            single_id = _check_single_match_id(candidate_filters, role, uid)
            if single_id is not None:
                st.session_state["selected_request_id"] = single_id
                st.rerun()

            st.session_state["sr_filters"] = candidate_filters
            st.session_state["sr_page"] = 1
            st.session_state["request_search_active"] = True
            st.rerun()

    filters = st.session_state["sr_filters"]
    search_active = bool(st.session_state.get("request_search_active", False))

    if not search_active:
        c_trend, c_prio = st.columns([0.60, 0.40])

        with c_trend:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Requests Trend</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Monthly volume of service requests raised</div>
                """,
                unsafe_allow_html=True,
            )
            t_df = agg.get("trend_df")
            if t_df is not None and not t_df.empty:
                fig_t = px.area(t_df, x="MonthLabel", y="Count", markers=True)
                fig_t.update_traces(
                    line=dict(color="#4F8CFF", width=2.5),
                    fillcolor="rgba(79, 140, 255, 0.16)",
                    marker=dict(size=7, color="#4F8CFF"),
                    hovertemplate="<b>%{x}</b>: %{y:,} requests<extra></extra>",
                )
                fig_t.update_layout(
                    height=270,
                    margin=dict(t=8, b=24, l=8, r=12),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title=None, tickfont=dict(color="#94A3B8")),
                    yaxis=dict(title=None, tickformat=",d", gridcolor="rgba(42,46,59,0.5)", tickfont=dict(color="#94A3B8")),
                )
                st.plotly_chart(fig_t, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No monthly trend data available.")
            st.markdown("</div>", unsafe_allow_html=True)

        with c_prio:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Requests by Priority</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Ticket counts sorted from Urgent to Low</div>
                """,
                unsafe_allow_html=True,
            )
            p_df = agg.get("prio_df")
            if p_df is not None and not p_df.empty:
                p_plot = p_df.iloc[::-1]
                fig_p = go.Figure(
                    go.Bar(
                        x=p_plot["Count"],
                        y=p_plot["Priority"],
                        orientation="h",
                        text=p_plot["Count"],
                        textposition="outside",
                        marker=dict(color=[PRIORITY_COLOR_MAP.get(x, "#4F8CFF") for x in p_plot["Priority"]]),
                        hovertemplate="<b>%{y}</b>: %{x:,} requests<extra></extra>",
                    )
                )
                fig_p.update_layout(
                    height=270,
                    margin=dict(t=8, b=24, l=8, r=32),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title=None, tickformat=",d", gridcolor="rgba(42,46,59,0.5)", tickfont=dict(color="#94A3B8")),
                    yaxis=dict(title=None, tickfont=dict(color="#E2E8F0")),
                )
                st.plotly_chart(fig_p, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No priority breakdown available.")
            st.markdown("</div>", unsafe_allow_html=True)

        urgent_open = int(agg.get("urgent_open_cnt", 0))
        if urgent_open > 0:
            st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
            n_l, n_r = st.columns([4, 1], vertical_alignment="center")
            n_l.markdown(f"**Needs attention:** {urgent_open:,} urgent requests are still Open.")
            if n_r.button("View them", key="btn_view_urgent_open"):
                st.session_state["sr_filters"] = {
                    "q": "",
                    "status": "Open",
                    "priority": "Urgent",
                    "category": "All",
                    "city": "All",
                    "date_range": None,
                }
                st.session_state["sr_page"] = 1
                st.session_state["request_search_active"] = True
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            '<div class="saas-card" style="color:#94A3B8; font-size:13.5px;">Search above or pick a status to see requests.</div>',
            unsafe_allow_html=True,
        )
        return

    sort_opts = ["Newest first", "Oldest first", "Highest priority first", "Longest waiting"]
    top_l, top_r = st.columns([3.2, 1.0], vertical_alignment="center")
    with top_r:
        chosen_sort = st.selectbox(
            "Sort by",
            sort_opts,
            index=sort_opts.index(st.session_state["sr_sort"]) if st.session_state["sr_sort"] in sort_opts else 0,
            key="sr_sort_select",
        )
        if chosen_sort != st.session_state["sr_sort"]:
            st.session_state["sr_sort"] = chosen_sort
            st.session_state["sr_page"] = 1
            st.rerun()

    page = int(st.session_state.get("sr_page", 1))
    page_size = int(st.session_state.get("sr_page_size", 15))

    try:
        with st.spinner("Loading matching service requests..."):
            req_rows, total_matched = _query_requests_page(
                filters, st.session_state["sr_sort"], page, page_size, role, uid
            )
    except Exception as exc:
        st.error(f"Could not query service requests: {exc}")
        return

    with top_l:
        if total_matched > 0:
            s_idx = (page - 1) * page_size + 1
            e_idx = min(page * page_size, total_matched)
            st.markdown(f"**Showing {s_idx}–{e_idx} of {total_matched} requests**")
        else:
            st.markdown("**Showing 0 requests**")

    chips = []
    if filters.get("q"):
        chips.append(("q", f"Search: {filters['q']}"))
    if filters.get("status") and filters["status"] != "All":
        chips.append(("status", f"Status: {filters['status']}"))
    if filters.get("priority") and filters["priority"] != "All":
        chips.append(("priority", f"Priority: {filters['priority']}"))
    if filters.get("category") and filters["category"] != "All":
        chips.append(("category", f"Category: {filters['category']}"))
    if filters.get("city") and filters["city"] != "All":
        chips.append(("city", f"City: {filters['city']}"))
    if isinstance(filters.get("date_range"), (tuple, list)) and len(filters["date_range"]) == 2:
        d_a, d_b = filters["date_range"]
        chips.append(("date_range", f"Date: {format_date_dd_mmm_yyyy(d_a)} – {format_date_dd_mmm_yyyy(d_b)}"))

    b_col, ch_col = st.columns([1.1, 4.9], vertical_alignment="center")
    if b_col.button("← Back to overview", key="sr_back_overview"):
        _reset_search_to_overview()
        st.rerun()

    if chips:
        c_cols = ch_col.columns(len(chips))
        for idx, (f_key, f_lbl) in enumerate(chips):
            if c_cols[idx].button(f"{f_lbl} ✕", key=f"sr_chip_{f_key}"):
                st.session_state["sr_filters"][f_key] = "All" if f_key in ("status", "priority", "category", "city") else ("" if f_key == "q" else None)
                st.session_state["sr_page"] = 1
                st.rerun()

    if total_matched == 0 or req_rows.empty:
        st.markdown('<div class="saas-card" style="margin-top:12px;">', unsafe_allow_html=True)
        st.markdown("**No requests match your search**")
        if st.button("Clear filters", key="sr_empty_clear"):
            st.cache_data.clear()
            _reset_search_to_overview()
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        return

    table_data = []
    req_ids_page = []
    for _, r in req_rows.iterrows():
        rid = int(r["RequestID"])
        req_ids_page.append(rid)
        dev_name = f"{str(r.get('BrandName') or '').strip()} {str(r.get('ModelName') or '').strip()}".strip() or "—"
        comp_raw = str(r.get("ComplaintDescription") or "").strip().replace("\n", " ")
        comp_short = (comp_raw[:72] + "…") if len(comp_raw) > 72 else (comp_raw or "—")
        req_dt = r.get("RequestedAt")

        table_data.append(
            {
                "Request": f"#{rid}",
                "Raised On": format_date_dd_mmm_yyyy(req_dt),
                "Customer": str(r.get("CustomerName") or "—"),
                "Device": dev_name,
                "Complaint": comp_short,
                "Priority": _priority_badge_str(str(r.get("Priority") or "Medium")),
                "Status": _status_badge_str(str(r.get("RequestStatus") or "Open")),
                "Age": format_age_label(req_dt),
            }
        )

    df_show = pd.DataFrame(table_data)
    table_h = min(980, 42 + len(df_show) * 36)

    ev = st.dataframe(
        df_show,
        use_container_width=True,
        hide_index=True,
        height=table_h,
        on_select="rerun",
        selection_mode="single-row",
        key="sr_results_df",
        column_config={
            "Request": st.column_config.TextColumn("Request", width="small"),
            "Raised On": st.column_config.TextColumn("Raised On", width="small"),
            "Customer": st.column_config.TextColumn("Customer", width="medium"),
            "Device": st.column_config.TextColumn("Device", width="medium"),
            "Complaint": st.column_config.TextColumn("Complaint", width="large"),
            "Priority": st.column_config.TextColumn("Priority", width="small"),
            "Status": st.column_config.TextColumn("Status", width="small"),
            "Age": st.column_config.TextColumn("Age", width="small"),
        },
    )

    sel_rows = ev.selection.rows if ev and ev.selection else []
    if sel_rows:
        pos = sel_rows[0]
        if 0 <= pos < len(req_ids_page):
            st.session_state["selected_request_id"] = req_ids_page[pos]
            st.rerun()

    total_pages = max(1, (total_matched + page_size - 1) // page_size)
    pg_prev, pg_lbl, pg_next, pg_sz = st.columns([1.0, 1.6, 1.0, 1.4], vertical_alignment="center")

    if pg_prev.button("Previous", disabled=(page <= 1), use_container_width=True, key="sr_pg_prev"):
        st.session_state["sr_page"] = page - 1
        st.rerun()

    pg_lbl.markdown(f"<div style='text-align:center; color:#CBD5E1;'>Page {page} of {total_pages}</div>", unsafe_allow_html=True)

    if pg_next.button("Next", disabled=(page >= total_pages), use_container_width=True, key="sr_pg_next"):
        st.session_state["sr_page"] = page + 1
        st.rerun()

    sz_opts = [10, 15, 25]
    new_sz = pg_sz.selectbox(
        "Page size",
        sz_opts,
        index=sz_opts.index(page_size) if page_size in sz_opts else 1,
        label_visibility="collapsed",
        key="sr_pg_size_sel",
    )
    if new_sz != page_size:
        st.session_state["sr_page_size"] = new_sz
        st.session_state["sr_page"] = 1
        st.rerun()


if __name__ == "__main__":
    render()