from datetime import date, timedelta
import io
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.queries import (
    check_db_connection,
    get_job_invoice_detail,
    get_repair_jobs,
    get_repair_parts_usage,
)
from utils.repairs_ui import (
    badge,
    clean_technician_display,
    format_age_label,
    format_date_dd_mmm_yyyy,
    format_inr,
    format_phone,
    initials_text,
    inject_css,
    render_sidebar,
)

st.set_page_config(
    page_title="RepairDesk | Repairs",
    page_icon="🛠️",
    layout="wide",
)

PIPELINE_STATUSES = ["Pending", "Diagnosing", "Repairing", "Completed"]
JOB_STATUSES = ["Pending", "Diagnosing", "Repairing", "Completed", "Unrepairable", "Cancelled"]

STATUS_HEX = {
    "Pending": "#F59E0B",
    "Diagnosing": "#3B82F6",
    "Repairing": "#8B5CF6",
    "Completed": "#22C55E",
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

SPECIALIZATIONS = [
    "Laptop & Mobile",
    "General Electronics",
    "Washing Machine & Kitchen",
    "Refrigeration & AC",
    "Television & Display",
]

CATEGORY_TO_SPECIALIZATION = {
    "Laptop": "Laptop & Mobile",
    "Mobile Phone": "Laptop & Mobile",
    "Air Conditioner": "Refrigeration & AC",
    "Refrigerator": "Refrigeration & AC",
    "Washing Machine": "Washing Machine & Kitchen",
    "Microwave": "Washing Machine & Kitchen",
    "Television": "Television & Display",
    "Other": "General Electronics",
}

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
    uid = st.session_state.get("user_id") or st.session_state.get("technician_id") or st.session_state.get("customer_id")
    return role, uid


def _role_where_jobs(role: str, uid) -> tuple[str, list]:
    """Role filter on RepairJobs (aliased as rj)."""
    r = role.lower()
    if r == "technician" and uid is not None:
        return " AND rj.TechnicianID = ? ", [uid]
    if r == "customer" and uid is not None:
        return " AND sr.CustomerID = ? ", [uid]
    return "", []


def _can_create_or_export(role: str) -> bool:
    return role.lower() in ("admin", "manager", "staff", "operator")


def _can_update_job(role: str, uid, assigned_tech_id) -> bool:
    r = role.lower()
    if r in ("admin", "manager", "staff"):
        return True
    if r == "technician" and uid is not None and assigned_tech_id is not None and str(uid) == str(assigned_tech_id):
        return True
    return False


def _can_view_customer_phone(role: str) -> bool:
    return role.lower() in ("admin", "manager", "staff", "customer")


def _status_badge_label(st_val: str) -> str:
    s = str(st_val or "Pending").strip()
    return {
        "Pending": "🟡 Pending",
        "Diagnosing": "🔵 Diagnosing",
        "Repairing": "🟣 Repairing",
        "Completed": "🟢 Completed",
    }.get(s, s)


def _status_tone(st_val: str) -> str:
    return {
        "Pending": "pending",
        "Diagnosing": "diagnosing",
        "Repairing": "repairing",
        "Completed": "completed",
    }.get(str(st_val or "Pending"), "neutral")


def _fallback_all_jobs_df(role: str, uid) -> pd.DataFrame:
    """Fallback using existing get_repair_jobs() if direct pyodbc connection isn't exposed."""
    df = get_repair_jobs("All")
    if df is None or df.empty:
        return pd.DataFrame()
    r = role.lower()
    if r == "technician" and uid is not None and "TechnicianID" in df.columns:
        df = df[df["TechnicianID"] == uid]
    elif r == "customer" and uid is not None and "CustomerID" in df.columns:
        df = df[df["CustomerID"] == uid]
    return df.copy()


@st.cache_data(ttl=60, show_spinner=False)
def _load_overview_and_charts(role: str, uid) -> dict:
    """Loads summary counts, status tiles, stacked specialization chart, and monthly chart."""
    empty = {
        "total": 0,
        "pending": 0,
        "in_progress": 0,
        "completed": 0,
        "completion_rate": 0.0,
        "stale_pending_7d": 0,
        "status_counts": {k: 0 for k in PIPELINE_STATUSES},
        "stacked_df": pd.DataFrame(),
        "monthly_df": pd.DataFrame(columns=["MonthLabel", "Count"]),
    }
    conn = _get_db_conn()
    cutoff_7d = date.today() - timedelta(days=7)

    if conn is None:
        df = _fallback_all_jobs_df(role, uid)
        if df.empty:
            return empty
        st_s = df["JobStatus"].fillna("Pending").astype(str) if "JobStatus" in df.columns else pd.Series(["Pending"] * len(df))
        total_j = int(len(df))
        pending_j = int((st_s == "Pending").sum())
        in_prog_j = int(st_s.isin(["Diagnosing", "Repairing"]).sum())
        comp_j = int((st_s == "Completed").sum())
        comp_rate = (comp_j / total_j * 100.0) if total_j > 0 else 0.0
        st_map = {k: int((st_s == k).sum()) for k in PIPELINE_STATUSES}

        stale_cnt = 0
        if "RequestedAt" in df.columns:
            req_d = pd.to_datetime(df["RequestedAt"], errors="coerce").dt.date
            stale_cnt = int(((st_s == "Pending") & (req_d <= cutoff_7d)).sum())

        stacked_df = pd.DataFrame()
        if "Specialization" in df.columns:
            sp_s = df["Specialization"].fillna("General Electronics").replace("", "General Electronics").astype(str)
            tmp = pd.DataFrame({"Specialization": sp_s, "JobStatus": st_s})
            piv = tmp.pivot_table(index="Specialization", columns="JobStatus", aggfunc=len, fill_value=0)
            if not piv.empty:
                piv["_total"] = piv.sum(axis=1)
                piv = piv.sort_values("_total", ascending=False).reset_index()
                for k in PIPELINE_STATUSES:
                    if k not in piv.columns:
                        piv[k] = 0
                stacked_df = piv

        monthly_df = pd.DataFrame(columns=["MonthLabel", "Count"])
        if "RequestedAt" in df.columns:
            comp_dt = pd.to_datetime(df.loc[st_s == "Completed", "RequestedAt"], errors="coerce").dropna()
            if not comp_dt.empty:
                m_vc = comp_dt.dt.to_period("M").value_counts().sort_index()
                monthly_df = pd.DataFrame(
                    [{"MonthLabel": p.to_timestamp().strftime("%b %Y"), "Count": int(c)} for p, c in m_vc.items()]
                )

        return {
            "total": total_j,
            "pending": pending_j,
            "in_progress": in_prog_j,
            "completed": comp_j,
            "completion_rate": comp_rate,
            "stale_pending_7d": stale_cnt,
            "status_counts": st_map,
            "stacked_df": stacked_df,
            "monthly_df": monthly_df,
        }

    role_sql, r_params = _role_where_jobs(role, uid)

    sql_cards = f"""
        SELECT
            COUNT(*) AS TotalJobs,
            SUM(CASE WHEN rj.JobStatus = 'Pending' THEN 1 ELSE 0 END) AS PendingCnt,
            SUM(CASE WHEN rj.JobStatus IN ('Diagnosing', 'Repairing') THEN 1 ELSE 0 END) AS InProgCnt,
            SUM(CASE WHEN rj.JobStatus = 'Completed' THEN 1 ELSE 0 END) AS CompCnt,
            SUM(CASE WHEN rj.JobStatus = 'Pending' AND sr.RequestedAt <= ? THEN 1 ELSE 0 END) AS StalePending
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        WHERE 1=1 {role_sql}
    """

    sql_pipe = f"""
        SELECT COALESCE(rj.JobStatus, 'Pending') AS St, COUNT(*) AS Cnt
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        WHERE 1=1 {role_sql}
        GROUP BY COALESCE(rj.JobStatus, 'Pending')
    """

    sql_spec_st = f"""
        SELECT
            COALESCE(NULLIF(LTRIM(RTRIM(t.Specialization)), ''), 'General Electronics') AS Spec,
            COALESCE(rj.JobStatus, 'Pending') AS St,
            COUNT(*) AS Cnt
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
        WHERE 1=1 {role_sql}
        GROUP BY
            COALESCE(NULLIF(LTRIM(RTRIM(t.Specialization)), ''), 'General Electronics'),
            COALESCE(rj.JobStatus, 'Pending')
    """

    sql_monthly = f"""
        SELECT
            YEAR(sr.RequestedAt) AS Yr,
            MONTH(sr.RequestedAt) AS Mo,
            COUNT(*) AS Cnt
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        WHERE rj.JobStatus = 'Completed' AND sr.RequestedAt IS NOT NULL {role_sql}
        GROUP BY YEAR(sr.RequestedAt), MONTH(sr.RequestedAt)
        ORDER BY YEAR(sr.RequestedAt), MONTH(sr.RequestedAt)
    """

    with conn:
        cur = conn.cursor()
        cur.execute(sql_cards, [cutoff_7d] + r_params)
        k_row = cur.fetchone()

        cur.execute(sql_pipe, r_params)
        st_map = {k: 0 for k in PIPELINE_STATUSES}
        for r in cur.fetchall():
            st_map[str(r[0])] = int(r[1] or 0)

        cur.execute(sql_spec_st, r_params)
        ss_rows = cur.fetchall()

        cur.execute(sql_monthly, r_params)
        m_rows = []
        for yr, mo, cnt in cur.fetchall():
            if yr and mo:
                m_rows.append({"MonthLabel": date(int(yr), int(mo), 1).strftime("%b %Y"), "Count": int(cnt or 0)})

    total_j = int(k_row[0] or 0) if k_row else 0
    comp_j = int(k_row[3] or 0) if k_row else 0
    comp_rate = (comp_j / total_j * 100.0) if total_j > 0 else 0.0

    spec_totals = {}
    grid = {}
    for sp_v, st_v, cnt_v in ss_rows:
        sp = str(sp_v or "General Electronics")
        st_n = str(st_v or "Pending")
        c_n = int(cnt_v or 0)
        spec_totals[sp] = spec_totals.get(sp, 0) + c_n
        grid.setdefault(sp, {})[st_n] = grid.get(sp, {}).get(st_n, 0) + c_n

    ordered_specs = sorted(spec_totals.keys(), key=lambda k: spec_totals[k], reverse=True)
    stacked_records = []
    for sp in ordered_specs:
        row_d = {"Specialization": sp, "_total": spec_totals[sp]}
        for st_k in PIPELINE_STATUSES:
            row_d[st_k] = int(grid.get(sp, {}).get(st_k, 0))
        stacked_records.append(row_d)

    return {
        "total": total_j,
        "pending": int(k_row[1] or 0) if k_row else 0,
        "in_progress": int(k_row[2] or 0) if k_row else 0,
        "completed": comp_j,
        "completion_rate": comp_rate,
        "stale_pending_7d": int(k_row[4] or 0) if k_row else 0,
        "status_counts": st_map,
        "stacked_df": pd.DataFrame(stacked_records) if stacked_records else pd.DataFrame(),
        "monthly_df": pd.DataFrame(m_rows) if m_rows else pd.DataFrame(columns=["MonthLabel", "Count"]),
    }


def _build_jobs_where(filters: dict, role: str, uid) -> tuple[str, list]:
    role_sql, params = _role_where_jobs(role, uid)
    clause = f" WHERE 1=1 {role_sql} "

    q = (filters.get("q") or "").strip()
    if q:
        like_v = f"%{q}%"
        if q.isdigit():
            clause += (
                " AND (rj.JobID = ? OR rj.RequestID = ? OR c.FullName LIKE ? "
                "OR p.SerialNumber LIKE ? OR t.FullName LIKE ? OR sr.ComplaintDescription LIKE ?) "
            )
            params.extend([int(q), int(q), like_v, like_v, like_v, like_v])
        else:
            clause += (
                " AND (c.FullName LIKE ? OR p.SerialNumber LIKE ? "
                "OR t.FullName LIKE ? OR sr.ComplaintDescription LIKE ?) "
            )
            params.extend([like_v, like_v, like_v, like_v])

    st_f = filters.get("status")
    if st_f and st_f != "All":
        clause += " AND rj.JobStatus = ? "
        params.append(st_f)

    cat_f = filters.get("category")
    if cat_f and cat_f != "All":
        clause += " AND p.DeviceCategory = ? "
        params.append(cat_f)

    sp_f = filters.get("specialization")
    if sp_f and sp_f != "All":
        clause += " AND t.Specialization = ? "
        params.append(sp_f)

    if filters.get("pending_older_than_7d"):
        cutoff = date.today() - timedelta(days=7)
        clause += " AND rj.JobStatus = 'Pending' AND sr.RequestedAt <= ? "
        params.append(cutoff)

    return clause, params


def _order_by_jobs_sql(sort_opt: str) -> str:
    return {
        "Newest first": "rj.JobID DESC",
        "Oldest first": "rj.JobID ASC",
        "Longest waiting": "CASE WHEN rj.JobStatus = 'Completed' THEN 1 ELSE 0 END, sr.RequestedAt ASC, rj.JobID ASC",
        "Technician A–Z": "t.FullName ASC, rj.JobID DESC",
    }.get(sort_opt, "rj.JobID DESC")


@st.cache_data(ttl=60, show_spinner=False)
def _query_jobs_page(filters: dict, sort_by: str, page: int, page_size: int, role: str, uid) -> tuple[pd.DataFrame, int]:
    """Queries one page of repair jobs via OFFSET / FETCH NEXT."""
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_all_jobs_df(role, uid)
        if df.empty:
            return pd.DataFrame(), 0
        st_f = filters.get("status")
        if st_f and st_f != "All" and "JobStatus" in df.columns:
            df = df[df["JobStatus"] == st_f]
        cat_f = filters.get("category")
        if cat_f and cat_f != "All" and "DeviceCategory" in df.columns:
            df = df[df["DeviceCategory"] == cat_f]
        sp_f = filters.get("specialization")
        if sp_f and sp_f != "All" and "Specialization" in df.columns:
            df = df[df["Specialization"] == sp_f]
        q = (filters.get("q") or "").strip().lower()
        if q:
            mask = pd.Series(False, index=df.index)
            for col in ("JobID", "RequestID", "CustomerName", "SerialNumber", "TechnicianName", "ComplaintDescription"):
                if col in df.columns:
                    mask = mask | df[col].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            df = df[mask]
        total_cnt = int(len(df))
        offset = max(0, (page - 1) * page_size)
        return df.iloc[offset : offset + page_size].copy(), total_cnt

    where_sql, params = _build_jobs_where(filters, role, uid)
    order_sql = _order_by_jobs_sql(sort_by)
    offset = max(0, (page - 1) * page_size)

    count_sql = f"""
        SELECT COUNT(*)
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
        {where_sql}
    """

    data_sql = f"""
        SELECT
            rj.JobID,
            c.FullName AS CustomerName,
            p.BrandName,
            p.ModelName,
            sr.ComplaintDescription,
            t.FullName AS TechnicianName,
            t.Specialization,
            rj.JobStatus,
            sr.RequestedAt
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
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
def _query_all_filtered_jobs(filters: dict, sort_by: str, role: str, uid) -> pd.DataFrame:
    conn = _get_db_conn()
    if conn is None:
        df, _ = _query_jobs_page(filters, sort_by, 1, 100000, role, uid)
        return df
    where_sql, params = _build_jobs_where(filters, role, uid)
    order_sql = _order_by_jobs_sql(sort_by)
    sql = f"""
        SELECT
            rj.JobID,
            rj.RequestID,
            c.FullName AS CustomerName,
            p.BrandName,
            p.ModelName,
            p.DeviceCategory,
            sr.ComplaintDescription,
            t.FullName AS TechnicianName,
            t.Specialization,
            rj.JobStatus,
            rj.LabourCharge,
            sr.RequestedAt
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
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
def _find_single_job_id(filters: dict, role: str, uid) -> int | None:
    q = (filters.get("q") or "").strip()
    if not q:
        return None
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_all_jobs_df(role, uid)
        if df.empty or "JobID" not in df.columns:
            return None
        if q.isdigit():
            matches = df[df["JobID"].astype(str).str.strip() == q]["JobID"].tolist()
            return int(matches[0]) if len(matches) == 1 else None
        return None
    role_sql, r_params = _role_where_jobs(role, uid)
    if q.isdigit():
        sql = f"SELECT rj.JobID FROM RepairJobs rj LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID WHERE rj.JobID = ? {role_sql}"
        with conn:
            cur = conn.cursor()
            cur.execute(sql, [int(q)] + r_params)
            ids = [int(r[0]) for r in cur.fetchall()]
        return ids[0] if len(ids) == 1 else None

    where_sql, params = _build_jobs_where(filters, role, uid)
    sql = f"""
        SELECT TOP 2 rj.JobID
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
        {where_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        ids = [int(r[0]) for r in cur.fetchall()]
    return ids[0] if len(ids) == 1 else None


@st.cache_data(ttl=60, show_spinner=False)
def _load_unassigned_requests() -> list[dict]:
    conn = _get_db_conn()
    if conn is None:
        return []
    sql = """
        SELECT
            sr.RequestID,
            sr.ComplaintDescription,
            sr.Priority,
            c.FullName AS CustomerName,
            p.BrandName,
            p.ModelName,
            p.DeviceCategory
        FROM ServiceRequests sr
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        WHERE NOT EXISTS (SELECT 1 FROM RepairJobs rj WHERE rj.RequestID = sr.RequestID)
          AND COALESCE(sr.RequestStatus, 'Open') NOT IN ('Closed', 'Cancelled')
        ORDER BY sr.RequestID DESC
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


@st.cache_data(ttl=60, show_spinner=False)
def _load_available_matching_techs(device_category: str) -> list[dict]:
    conn = _get_db_conn()
    if conn is None:
        return []
    target_spec = CATEGORY_TO_SPECIALIZATION.get(device_category or "Other", "General Electronics")
    sql = """
        SELECT TechnicianID, FullName, Specialization, ExperienceYears
        FROM Technicians
        WHERE AvailabilityStatus = 'Available'
          AND Specialization = ?
        ORDER BY FullName ASC
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [target_spec])
        return [
            {
                "id": int(r[0]),
                "name": str(r[1]),
                "spec": str(r[2] or target_spec),
                "exp": int(r[3] or 0),
            }
            for r in cur.fetchall()
        ]


def _create_job_transaction(request_id: int, tech_id: int, diag_note: str) -> int:
    """Creates a repair job, updates request to Assigned and technician to Busy in one transaction."""
    conn = _get_db_conn()
    if conn is None:
        raise RuntimeError("Database connection unavailable.")

    with conn:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION")
        try:
            cur.execute(
                """
                INSERT INTO RepairJobs (RequestID, TechnicianID, DiagnosisNotes, LabourCharge, JobStatus)
                VALUES (?, ?, ?, 0, 'Pending')
                """,
                [int(request_id), int(tech_id), diag_note or None],
            )
            cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
            new_jid = int(cur.fetchone()[0])

            cur.execute(
                "UPDATE ServiceRequests SET RequestStatus = 'Assigned' WHERE RequestID = ?",
                [int(request_id)],
            )
            cur.execute(
                "UPDATE Technicians SET AvailabilityStatus = 'Busy' WHERE TechnicianID = ?",
                [int(tech_id)],
            )
            cur.execute("COMMIT")
            return new_jid
        except Exception:
            cur.execute("ROLLBACK")
            raise


@st.cache_data(ttl=60, show_spinner=False)
def _load_job_detail(job_id: int, role: str, uid) -> dict | None:
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_all_jobs_df(role, uid)
        if df.empty or "JobID" not in df.columns:
            return None
        match = df[df["JobID"] == int(job_id)]
        return match.iloc[0].to_dict() if not match.empty else None
    role_sql, params = _role_where_jobs(role, uid)
    sql = f"""
        SELECT
            rj.JobID,
            rj.RequestID,
            rj.TechnicianID,
            rj.DiagnosisNotes,
            rj.LabourCharge,
            rj.JobStatus,
            sr.ComplaintDescription,
            sr.Priority,
            sr.RequestedAt,
            c.FullName AS CustomerName,
            c.PhoneNumber AS CustomerPhone,
            c.City,
            c.Address,
            p.DeviceCategory,
            p.BrandName,
            p.ModelName,
            p.SerialNumber,
            p.PurchaseDate,
            p.WarrantyExpiryDate,
            t.FullName AS TechnicianName,
            t.PhoneNumber AS TechnicianPhone,
            t.Specialization,
            t.ExperienceYears,
            t.AvailabilityStatus
        FROM RepairJobs rj
        LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
        LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
        LEFT JOIN Products p ON sr.ProductID = p.ProductID
        LEFT JOIN Technicians t ON rj.TechnicianID = t.TechnicianID
        WHERE rj.JobID = ? {role_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [int(job_id)] + params)
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


@st.cache_data(ttl=60, show_spinner=False)
def _load_spare_parts_catalog() -> list[dict]:
    conn = _get_db_conn()
    if conn is None:
        return []
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT PartID, PartName, StockQuantity, UnitPrice FROM SpareParts WHERE StockQuantity > 0 ORDER BY PartName")
        return [
            {
                "id": int(r[0]),
                "name": str(r[1]),
                "stock": int(r[2] or 0),
                "price": float(r[3] or 0.0),
            }
            for r in cur.fetchall()
        ]


def _run_job_status_tx(job_id: int, new_status: str, diag_notes: str | None = None, labour_charge: float | None = None) -> None:
    conn = _get_db_conn()
    if conn is None:
        raise RuntimeError("Database connection unavailable.")

    with conn:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION")
        try:
            if new_status == "Diagnosing":
                cur.execute(
                    "UPDATE RepairJobs SET JobStatus = 'Diagnosing' WHERE JobID = ? AND JobStatus = 'Pending'",
                    [int(job_id)],
                )
                cur.execute(
                    "UPDATE ServiceRequests SET RequestStatus = 'In Progress' WHERE RequestID = (SELECT RequestID FROM RepairJobs WHERE JobID = ?)",
                    [int(job_id)],
                )
            elif new_status == "Repairing":
                cur.execute("SELECT COALESCE(LTRIM(RTRIM(DiagnosisNotes)), '') FROM RepairJobs WHERE JobID = ?", [int(job_id)])
                existing_diag = str(cur.fetchone()[0] or "")
                if not existing_diag:
                    raise ValueError("Please save a diagnosis note before starting repair.")
                cur.execute(
                    "UPDATE RepairJobs SET JobStatus = 'Repairing' WHERE JobID = ? AND JobStatus = 'Diagnosing'",
                    [int(job_id)],
                )
            elif new_status == "Completed":
                lc = float(labour_charge if labour_charge is not None else 0.0)
                cur.execute(
                    "UPDATE RepairJobs SET JobStatus = 'Completed', LabourCharge = ? WHERE JobID = ? AND JobStatus = 'Repairing'",
                    [lc, int(job_id)],
                )
                cur.execute("SELECT RequestID, TechnicianID FROM RepairJobs WHERE JobID = ?", [int(job_id)])
                r_row = cur.fetchone()
                if r_row and r_row[0]:
                    cur.execute("UPDATE ServiceRequests SET RequestStatus = 'Resolved' WHERE RequestID = ?", [int(r_row[0])])
                if r_row and r_row[1]:
                    cur.execute("UPDATE Technicians SET AvailabilityStatus = 'Available' WHERE TechnicianID = ?", [int(r_row[1])])
            elif diag_notes is not None:
                cur.execute(
                    "UPDATE RepairJobs SET DiagnosisNotes = ? WHERE JobID = ?",
                    [diag_notes.strip(), int(job_id)],
                )
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise


def _add_spare_part_tx(job_id: int, part_id: int, qty: int) -> None:
    conn = _get_db_conn()
    if conn is None:
        raise RuntimeError("Database connection unavailable.")

    with conn:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION")
        try:
            cur.execute("SELECT COALESCE(StockQuantity, 0) FROM SpareParts WHERE PartID = ?", [int(part_id)])
            row = cur.fetchone()
            avail_stock = int(row[0] or 0) if row else 0
            if qty <= 0:
                raise ValueError("Quantity must be at least 1.")
            if qty > avail_stock:
                raise ValueError(f"Requested quantity ({qty}) exceeds available stock ({avail_stock}).")

            cur.execute(
                "INSERT INTO RepairParts (JobID, PartID, QuantityUsed) VALUES (?, ?, ?)",
                [int(job_id), int(part_id), int(qty)],
            )
            cur.execute(
                "UPDATE SpareParts SET StockQuantity = StockQuantity - ? WHERE PartID = ?",
                [int(qty), int(part_id)],
            )
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise


def _generate_invoice_tx(job_id: int) -> int:
    conn = _get_db_conn()
    if conn is None:
        raise RuntimeError("Database connection unavailable.")

    with conn:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION")
        try:
            cur.execute(
                """
                SELECT
                    rj.RequestID,
                    COALESCE(rj.LabourCharge, 0),
                    COALESCE((
                        SELECT SUM(CAST(rp.QuantityUsed AS DECIMAL(18,2)) * CAST(sp.UnitPrice AS DECIMAL(18,2)))
                        FROM RepairParts rp
                        JOIN SpareParts sp ON rp.PartID = sp.PartID
                        WHERE rp.JobID = rj.JobID
                    ), 0)
                FROM RepairJobs rj
                WHERE rj.JobID = ?
                """,
                [int(job_id)],
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("Repair job not found.")
            req_id = int(row[0])
            labour = float(row[1] or 0.0)
            parts_cost = float(row[2] or 0.0)
            subtotal = labour + parts_cost
            gst = round(subtotal * 0.18, 2)
            total_amt = round(subtotal + gst, 2)

            cur.execute(
                """
                INSERT INTO Invoices (RequestID, InvoiceDate, SubtotalAmount, GSTAmount, TotalAmount, PaymentStatus)
                VALUES (?, ?, ?, ?, ?, 'Unpaid')
                """,
                [req_id, date.today(), subtotal, gst, total_amt],
            )
            cur.execute("SELECT CAST(SCOPE_IDENTITY() AS INT)")
            inv_id = int(cur.fetchone()[0])
            cur.execute("COMMIT")
            return inv_id
        except Exception:
            cur.execute("ROLLBACK")
            raise


def _reset_filters() -> None:
    st.session_state["job_filters"] = {
        "q": "",
        "status": "All",
        "category": "All",
        "specialization": "All",
        "pending_older_than_7d": False,
    }
    st.session_state["job_page"] = 1
    st.session_state["job_search_active"] = False
    st.session_state["selected_job_id"] = None


@st.dialog("New repair job")
def _open_create_job_dialog(role: str) -> None:
    if not _can_create_or_export(role):
        st.error("Your current role cannot create repair jobs.")
        return

    try:
        unassigned = _load_unassigned_requests()
    except Exception as exc:
        st.error(f"Could not load eligible service requests: {exc}")
        return

    if not unassigned:
        st.info("No unassigned service requests available.")
        return

    req_labels = []
    req_map = {}
    for item in unassigned:
        rid = item["RequestID"]
        dev = f"{item.get('BrandName') or ''} {item.get('ModelName') or ''}".strip() or "—"
        lbl = f"#{rid} · {item.get('CustomerName') or 'Customer'} · {dev}"
        req_labels.append(lbl)
        req_map[lbl] = item

    st.markdown("**Request**")
    picked_lbl = st.selectbox("Service request *", req_labels, key="dlg_rj_req")
    chosen_req = req_map[picked_lbl]

    dev_str = f"{chosen_req.get('BrandName') or ''} {chosen_req.get('ModelName') or ''}".strip() or "—"
    cat_str = str(chosen_req.get("DeviceCategory") or "Other")
    st.markdown(
        f"""
        <div style="background:#131620; border:1px solid #2A2E3B; border-radius:10px; padding:10px 12px; margin:8px 0 12px 0; font-size:12.5px;">
            <div><strong style="color:#F8FAFC;">Device:</strong> <span style="color:#CBD5E1;">{dev_str} ({cat_str})</span></div>
            <div style="margin-top:4px;"><strong style="color:#F8FAFC;">Priority:</strong> <span style="color:#CBD5E1;">{chosen_req.get('Priority') or 'Medium'}</span></div>
            <div style="margin-top:4px;"><strong style="color:#F8FAFC;">Complaint:</strong> <span style="color:#94A3B8;">{chosen_req.get('ComplaintDescription') or '—'}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("**Technician**")
    matching_techs = _load_available_matching_techs(cat_str)
    selected_tid = None
    if not matching_techs:
        st.warning("No matching technician is available right now")
    else:
        t_labels = [f"{t['name']} · {t['spec']} · {t['exp']} yrs" for t in matching_techs]
        t_map = {f"{t['name']} · {t['spec']} · {t['exp']} yrs": t["id"] for t in matching_techs}
        picked_t = st.selectbox("Available technician *", t_labels, key="dlg_rj_tech")
        selected_tid = t_map[picked_t]

    diag_note = st.text_area("Initial diagnosis note (optional)", placeholder="Initial inspection notes...", key="dlg_rj_diag")

    err_box = st.empty()
    c1, c2 = st.columns(2)
    create_btn = c1.button("Create job", type="primary", use_container_width=True, disabled=(selected_tid is None))
    cancel_btn = c2.button("Cancel", use_container_width=True)

    if cancel_btn:
        st.rerun()

    if create_btn and selected_tid is not None:
        try:
            with st.spinner("Creating repair job..."):
                new_jid = _create_job_transaction(int(chosen_req["RequestID"]), int(selected_tid), diag_note or "")
            st.cache_data.clear()
            st.toast(f"Job #{new_jid} created")
            st.session_state["selected_job_id"] = int(new_jid)
            st.rerun()
        except Exception as exc:
            err_box.error(f"Could not create repair job: {exc}")


@st.dialog("Add spare part")
def _open_add_part_dialog(job_id: int) -> None:
    parts = _load_spare_parts_catalog()
    if not parts:
        st.info("No spare parts with available stock.")
        return

    p_labels = [f"{p['name']} ({p['stock']} available)" for p in parts]
    p_map = {f"{p['name']} ({p['stock']} available)": p for p in parts}
    picked_p = st.selectbox("Spare part *", p_labels, key="dlg_part_select")
    p_info = p_map[picked_p]
    qty = st.number_input("Quantity *", min_value=1, value=1, step=1, key="dlg_part_qty")

    err_msg = st.empty()
    c1, c2 = st.columns(2)
    if c1.button("Add part", type="primary", use_container_width=True):
        if int(qty) > int(p_info["stock"]):
            err_msg.warning(f"Quantity ({int(qty)}) exceeds available stock ({int(p_info['stock'])}).")
            return
        try:
            with st.spinner("Adding spare part..."):
                _add_spare_part_tx(job_id, int(p_info["id"]), int(qty))
            st.cache_data.clear()
            st.toast("Spare part added")
            st.rerun()
        except Exception as exc:
            err_msg.error(f"Could not add spare part: {exc}")
    if c2.button("Cancel", use_container_width=True):
        st.rerun()


@st.dialog("Mark completed")
def _open_complete_job_dialog(job_id: int) -> None:
    labour_val = st.number_input("Labour charge (₹) *", min_value=0.0, value=0.0, step=50.0, format="%.2f", key="dlg_comp_labour")
    conf = st.checkbox("Confirm marking this repair job as Completed", value=True, key="dlg_comp_conf")
    err_box = st.empty()

    c1, c2 = st.columns(2)
    if c1.button("Mark completed", type="primary", use_container_width=True, disabled=not conf):
        if labour_val < 0:
            err_box.error("Labour charge must be 0 or more.")
            return
        try:
            with st.spinner("Completing repair job..."):
                _run_job_status_tx(job_id, "Completed", labour_charge=float(labour_val))
            st.cache_data.clear()
            st.toast(f"Job #{job_id} marked Completed")
            st.rerun()
        except Exception as exc:
            err_box.error(f"Could not mark completed: {exc}")
    if c2.button("Cancel", use_container_width=True):
        st.rerun()


def _render_job_detail_page(job_id: int, role: str, uid) -> None:
    if st.button("← Back to results", key="job_detail_back"):
        st.session_state["selected_job_id"] = None
        st.rerun()

    try:
        with st.spinner("Loading job details..."):
            job = _load_job_detail(job_id, role, uid)
    except Exception as exc:
        st.error(f"Could not load repair job details: {exc}")
        return

    if not job:
        st.warning("Repair job not found or not accessible under your current role.")
        return

    cur_st = str(job.get("JobStatus") or "Pending")
    req_id = job.get("RequestID")
    dev_line = f"{str(job.get('BrandName') or '').strip()} {str(job.get('ModelName') or '').strip()}".strip() or "—"
    tech_clean = clean_technician_display(str(job.get("TechnicianName") or ""))
    tech_disp = tech_clean if tech_clean != "—" else "Unassigned"

    st.markdown(
        f'<div style="font-size:12.5px; color:#94A3B8; margin:8px 0 14px 0;">'
        f'Repair Jobs / <span style="color:#F8FAFC;">#{job_id}</span></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="saas-card section-gap">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
                <div>
                    <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
                        <span style="font-size:24px; font-weight:700; color:#F8FAFC;">Job #{job_id}</span>
                        {badge(_status_badge_label(cur_st), _status_tone(cur_st))}
                    </div>
                    <div style="color:#94A3B8; font-size:13px; margin-top:6px;">
                        For request #{req_id if req_id is not None else "—"} · <span style="color:#E2E8F0; font-weight:500;">{dev_line}</span>
                    </div>
                </div>
                <div style="display:flex; align-items:center; gap:8px;">
                    <span class="avatar-sm">{initials_text(tech_disp)}</span>
                    <span style="color:#E2E8F0; font-size:13.5px; font-weight:500;">{tech_disp}</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Progress stepper
    st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
    st.markdown('<div style="font-size:13px; font-weight:600; color:#CBD5E1;">Repair Progress</div>', unsafe_allow_html=True)
    cur_idx = PIPELINE_STATUSES.index(cur_st) if cur_st in PIPELINE_STATUSES else 0
    step_divs = []
    for idx, s_lbl in enumerate(PIPELINE_STATUSES):
        cls = "step-item"
        if idx < cur_idx:
            cls += " step-done"
        elif idx == cur_idx:
            cls += " step-current"
        step_divs.append(f'<div class="{cls}">{s_lbl}</div>')
    st.markdown(f'<div class="stepper-wrap">{"".join(step_divs)}</div>', unsafe_allow_html=True)

    can_edit = _can_update_job(role, uid, job.get("TechnicianID"))
    if can_edit:
        if cur_st == "Pending":
            if st.button("Start diagnosis", type="primary", key="btn_start_diag"):
                st.session_state["confirm_job_action"] = ("Diagnosing", "Move this job to Diagnosing?")
        elif cur_st == "Diagnosing":
            diag_draft = st.text_area(
                "Diagnosis notes",
                value=str(job.get("DiagnosisNotes") or ""),
                key="job_diag_editor",
            )
            a1, a2 = st.columns([1.2, 1.2])
            if a1.button("Save diagnosis", key="btn_save_diag"):
                try:
                    with st.spinner("Saving diagnosis..."):
                        _run_job_status_tx(job_id, cur_st, diag_notes=diag_draft)
                    st.cache_data.clear()
                    st.toast("Diagnosis saved")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not save diagnosis: {exc}")
            if a2.button("Start repair", type="primary", key="btn_start_repair"):
                if not (diag_draft or "").strip() and not str(job.get("DiagnosisNotes") or "").strip():
                    st.warning("Please save a diagnosis note before starting repair.")
                else:
                    if (diag_draft or "").strip() and (diag_draft or "").strip() != str(job.get("DiagnosisNotes") or "").strip():
                        _run_job_status_tx(job_id, cur_st, diag_notes=diag_draft)
                    st.session_state["confirm_job_action"] = ("Repairing", "Start repair and move status to Repairing?")
        elif cur_st == "Repairing":
            r1, r2 = st.columns([1.2, 1.2])
            if r1.button("Add spare part", key="btn_open_add_part"):
                _open_add_part_dialog(job_id)
            if r2.button("Mark completed", type="primary", key="btn_open_complete_job"):
                _open_complete_job_dialog(job_id)

        pending_act = st.session_state.get("confirm_job_action")
        if pending_act:
            target_s, msg_s = pending_act
            st.info(msg_s)
            c_yes, c_no = st.columns([1.0, 1.0])
            if c_yes.button("Confirm", type="primary", key="btn_confirm_job_step"):
                try:
                    with st.spinner("Updating repair job..."):
                        _run_job_status_tx(job_id, target_s)
                    st.session_state["confirm_job_action"] = None
                    st.cache_data.clear()
                    st.toast(f"Job #{job_id} moved to {target_s}")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not update job status: {exc}")
            if c_no.button("Cancel", key="btn_cancel_job_step"):
                st.session_state["confirm_job_action"] = None
                st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)

    # Load linked parts and invoice
    try:
        parts_df = get_repair_parts_usage(job_id)
    except Exception:
        parts_df = pd.DataFrame()
    try:
        inv_df = get_job_invoice_detail(job_id)
    except Exception:
        inv_df = pd.DataFrame()

    labour_amt = float(job.get("LabourCharge") or 0.0)
    parts_cost = 0.0
    if parts_df is not None and not parts_df.empty:
        if "LineTotal" in parts_df.columns:
            parts_cost = float(pd.to_numeric(parts_df["LineTotal"], errors="coerce").fillna(0.0).sum())
        elif "QuantityUsed" in parts_df.columns and "UnitPrice" in parts_df.columns:
            parts_cost = float(
                (pd.to_numeric(parts_df["QuantityUsed"], errors="coerce").fillna(0.0)
                 + pd.to_numeric(parts_df["UnitPrice"], errors="coerce").fillna(0.0)).sum()
            )

    inv_total = 0.0
    pay_status = "—"
    pay_color = "#CBD5E1"
    if inv_df is not None and not inv_df.empty:
        r_inv = inv_df.iloc[0]
        inv_total = float(r_inv.get("TotalAmount") or 0.0)
        pay_status = str(r_inv.get("PaymentStatus") or "Unpaid")
        low_p = pay_status.lower()
        if low_p == "paid":
            pay_color = "#4ADE80"
        elif "part" in low_p:
            pay_color = "#FBBF24"
        else:
            pay_color = "#F87171"

    # 4 mini stat cards
    s1, s2, s3, s4 = st.columns(4)
    s1.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Labour Charge</div><div class="mini-stat-val">{format_inr(labour_amt)}</div></div>',
        unsafe_allow_html=True,
    )
    s2.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Spare Parts Cost</div><div class="mini-stat-val">{format_inr(parts_cost)}</div></div>',
        unsafe_allow_html=True,
    )
    s3.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Invoice Total</div><div class="mini-stat-val">{format_inr(inv_total)}</div></div>',
        unsafe_allow_html=True,
    )
    s4.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Payment</div><div class="mini-stat-val" style="color:{pay_color};">{pay_status}</div></div>',
        unsafe_allow_html=True,
    )

    # 4 tabs
    t_req, t_diag, t_parts, t_inv = st.tabs(
        ["Request & Device", "Diagnosis & Technician", "Spare Parts Used", "Invoice"]
    )

    with t_req:
        st.markdown(f'<div class="quote-box">“{str(job.get("ComplaintDescription") or "—")}”</div>', unsafe_allow_html=True)
        exp_raw = job.get("WarrantyExpiryDate")
        w_str = "—"
        if exp_raw:
            try:
                ed = exp_raw.date() if hasattr(exp_raw, "date") else date.fromisoformat(str(exp_raw)[:10])
                diff = (ed - date.today()).days
                w_str = f"🟢 Active · {diff} days left" if diff >= 0 else "🔴 Expired"
            except Exception:
                w_str = "—"

        c_phone_str = format_phone(job.get("CustomerPhone")) if _can_view_customer_phone(role) else "—"
        req_pairs = [
            ("Priority", str(job.get("Priority") or "—")),
            ("Category", str(job.get("DeviceCategory") or "—")),
            ("Brand", str(job.get("BrandName") or "—")),
            ("Model", str(job.get("ModelName") or "—")),
            ("Serial Number", str(job.get("SerialNumber") or "—")),
            ("Warranty Status", w_str),
            ("Customer Name", str(job.get("CustomerName") or "—")),
            ("Phone", c_phone_str),
            ("City", str(job.get("City") or "—")),
            ("Address", str(job.get("Address") or "—")),
        ]
        st.markdown('<div class="saas-card">', unsafe_allow_html=True)
        for k, v in req_pairs:
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid #2A2E3B;">'
                f'<span style="color:#94A3B8; font-size:13px;">{k}</span>'
                f'<span style="color:#F8FAFC; font-weight:500; font-size:13px;">{v}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with t_diag:
        t_phone = format_phone(job.get("TechnicianPhone")) if role.lower() == "admin" else "—"
        exp_y = job.get("ExperienceYears")
        exp_txt = f"{int(exp_y)} yrs" if pd.notna(exp_y) else "—"
        diag_pairs = [
            ("Diagnosis Notes", str(job.get("DiagnosisNotes") or "—")),
            ("Technician", tech_disp),
            ("Specialization", str(job.get("Specialization") or "—")),
            ("Experience", exp_txt),
            ("Availability", str(job.get("AvailabilityStatus") or "—")),
            ("Technician Phone", t_phone),
        ]
        st.markdown('<div class="saas-card">', unsafe_allow_html=True)
        for k, v in diag_pairs:
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid #2A2E3B;">'
                f'<span style="color:#94A3B8; font-size:13px;">{k}</span>'
                f'<span style="color:#F8FAFC; font-weight:500; font-size:13px;">{v}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with t_parts:
        if parts_df is None or parts_df.empty:
            st.markdown('<div class="saas-card">', unsafe_allow_html=True)
            st.markdown("No spare parts used on this job yet.")
            if cur_st == "Repairing" and can_edit:
                if st.button("Add spare part", type="primary", key="empty_tab_add_part"):
                    _open_add_part_dialog(job_id)
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            p_rows = []
            for _, r in parts_df.iterrows():
                qty_v = int(r.get("QuantityUsed") or 0)
                up_v = float(r.get("UnitPrice") or 0.0)
                lt_v = float(r.get("LineTotal") or (qty_v * up_v))
                p_rows.append(
                    {
                        "Part": str(r.get("PartName") or "—"),
                        "Quantity": qty_v,
                        "Unit Price": format_inr(up_v),
                        "Line Total": format_inr(lt_v),
                    }
                )
            st.dataframe(pd.DataFrame(p_rows), use_container_width=True, hide_index=True)

    with t_inv:
        if inv_df is None or inv_df.empty:
            st.markdown('<div class="saas-card">', unsafe_allow_html=True)
            st.markdown("No invoice yet. It is generated after the job is completed.")
            if cur_st == "Completed" and _can_create_or_export(role):
                if st.button("Generate invoice", type="primary", key="btn_gen_inv"):
                    try:
                        with st.spinner("Generating invoice..."):
                            new_inv = _generate_invoice_tx(job_id)
                        st.cache_data.clear()
                        st.toast(f"Invoice INV-{new_inv} generated")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not generate invoice: {exc}")
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            inv_rows = []
            for _, r in inv_df.iterrows():
                iid = r.get("InvoiceID")
                inv_rows.append(
                    {
                        "Invoice No.": f"INV-{int(iid)}" if pd.notna(iid) else "—",
                        "Date": format_date_dd_mmm_yyyy(r.get("InvoiceDate")),
                        "Labour": format_inr(r.get("LabourCharge") or labour_amt),
                        "Parts": format_inr(r.get("PartsAmount") or parts_cost),
                        "GST": format_inr(r.get("GSTAmount")),
                        "Total": format_inr(r.get("TotalAmount")),
                        "Payment Status": str(r.get("PaymentStatus") or "Unpaid"),
                    }
                )
            st.dataframe(pd.DataFrame(inv_rows), use_container_width=True, hide_index=True)


def render() -> None:
    inject_css()

    st.session_state.setdefault("job_search_active", False)
    st.session_state.setdefault("selected_job_id", None)
    st.session_state.setdefault("job_page", 1)
    st.session_state.setdefault("job_page_size", 15)
    st.session_state.setdefault("job_sort", "Newest first")
    st.session_state.setdefault(
        "job_filters",
        {
            "q": "",
            "status": "All",
            "category": "All",
            "specialization": "All",
            "pending_older_than_7d": False,
        },
    )

    role, uid = _current_role_and_user()
    try:
        db_ok = bool(check_db_connection())
    except Exception:
        db_ok = _get_db_conn() is not None

    render_sidebar(active_page="Repairs", db_connected=db_ok)

    if st.session_state.get("selected_job_id") is not None:
        _render_job_detail_page(int(st.session_state["selected_job_id"]), role, uid)
        return

    filters = st.session_state["job_filters"]
    search_active = bool(st.session_state.get("job_search_active", False))

    # 3. Page header
    h_l, h_r = st.columns([2.6, 1.4], vertical_alignment="center")
    with h_l:
        st.markdown(
            """
            <div class="section-gap">
                <h1 style="font-size:28px; font-weight:600; color:#F8FAFC; margin:0; letter-spacing:-0.02em;">Repair Jobs</h1>
                <p style="font-size:13.5px; color:#94A3B8; margin:4px 0 0 0;">Diagnosis, repairs, spare parts and billing for every job</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h_r:
        if _can_create_or_export(role):
            b_new, b_exp = st.columns(2)
            if b_new.button("+ New Repair Job", type="primary", use_container_width=True, key="btn_open_new_job"):
                _open_create_job_dialog(role)

            csv_bytes = b""
            if search_active:
                try:
                    exp_df = _query_all_filtered_jobs(filters, st.session_state["job_sort"], role, uid)
                    if not exp_df.empty:
                        csv_bytes = exp_df.to_csv(index=False).encode("utf-8")
                except Exception as exc:
                    st.error(f"Could not export CSV: {exc}")

            b_exp.download_button(
                "Export CSV",
                data=csv_bytes,
                file_name="repair_jobs_filtered.csv",
                mime="text/csv",
                use_container_width=True,
                disabled=not search_active or len(csv_bytes) == 0,
            )

    # 5. Summary cards
    try:
        with st.spinner("Loading repair metrics..."):
            ov = _load_overview_and_charts(role, uid)
    except Exception as exc:
        st.error(f"Could not load repair job metrics: {exc}")
        ov = {
            "total": 0,
            "pending": 0,
            "in_progress": 0,
            "completed": 0,
            "completion_rate": 0.0,
            "stale_pending_7d": 0,
            "status_counts": {k: 0 for k in PIPELINE_STATUSES},
            "stacked_df": pd.DataFrame(),
            "monthly_df": pd.DataFrame(columns=["MonthLabel", "Count"]),
        }

    c1, c2, c3, c4 = st.columns(4)
    kpi_specs = [
        (c1, "🔧", "rgba(79,140,255,0.15)", "Total Jobs", f"{ov['total']:,}", "All work orders"),
        (c2, "⏳", "rgba(245,158,11,0.15)", "Pending", f"{ov['pending']:,}", "Awaiting diagnosis"),
        (c3, "⚙️", "rgba(59,130,246,0.15)", "In Progress", f"{ov['in_progress']:,}", "Diagnosing & Repairing"),
        (c4, "✅", "rgba(34,197,94,0.15)", "Completed", f"{ov['completed']:,}", f"{ov['completion_rate']:.1f}% completion rate"),
    ]
    for col, ic, bg, lbl, val, cap in kpi_specs:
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

    # 6. Status pipeline strip
    st_counts = ov["status_counts"]
    st.markdown('<div style="font-size:14px; font-weight:600; color:#CBD5E1; margin-bottom:10px;">Status Pipeline</div>', unsafe_allow_html=True)
    p_cols = st.columns(len(PIPELINE_STATUSES))
    for idx, st_n in enumerate(PIPELINE_STATUSES):
        top_hex = STATUS_HEX.get(st_n, "#64748B")
        cnt_v = int(st_counts.get(st_n, 0))
        with p_cols[idx]:
            st.markdown(
                f"""
                <div style="background:#1A1D27; border:1px solid #2A2E3B; border-top:3px solid {top_hex}; border-radius:12px; padding:12px 14px; margin-bottom:6px;">
                    <div style="font-size:12.5px; color:#94A3B8; font-weight:500;">{st_n}</div>
                    <div style="font-size:20px; font-weight:700; color:#F8FAFC; margin-top:2px;">{cnt_v:,}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(f"Filter {st_n}", key=f"job_pipe_{st_n}", use_container_width=True):
                st.session_state["job_filters"] = {
                    "q": "",
                    "status": st_n,
                    "category": "All",
                    "specialization": "All",
                    "pending_older_than_7d": False,
                }
                st.session_state["job_page"] = 1
                st.session_state["job_search_active"] = True
                st.rerun()

    st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)

    # 7. Search panel
    st_all = ["All"] + JOB_STATUSES
    cat_all = ["All"] + DEVICE_CATEGORIES
    sp_all = ["All"] + SPECIALIZATIONS

    st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
    with st.form("job_search_form", clear_on_submit=False):
        q_in = st.text_input(
            "🔍 Search repair jobs",
            value=filters.get("q", ""),
            placeholder="Search by job ID, request ID, customer, serial number, technician or complaint",
            help="Search across Job ID, Request ID, customer name, serial number, technician name, and complaint.",
        )
        st.caption("Tip: type a job number like 150 to open it directly.")

        f1, f2, f3 = st.columns([1.2, 1.3, 1.3])
        s_i = st_all.index(filters.get("status")) if filters.get("status") in st_all else 0
        sel_st = f1.selectbox("Status", st_all, index=s_i, help="Filter by repair job status.")

        c_i = cat_all.index(filters.get("category")) if filters.get("category") in cat_all else 0
        sel_cat = f2.selectbox("Device category", cat_all, index=c_i, help="Filter by device category.")

        sp_i = sp_all.index(filters.get("specialization")) if filters.get("specialization") in sp_all else 0
        sel_sp = f3.selectbox("Technician specialization", sp_all, index=sp_i, help="Filter by technician specialization.")

        b1, b2, b3 = st.columns([1.1, 1.5, 0.8])
        do_s = b1.form_submit_button("Search", type="primary")
        all_btn_lbl = "Show my jobs" if role.lower() == "technician" else "Show all repair jobs"
        do_a = b2.form_submit_button(all_btn_lbl)
        do_c = b3.form_submit_button("Clear")

    st.markdown("</div>", unsafe_allow_html=True)

    if do_c:
        st.cache_data.clear()
        _reset_filters()
        st.rerun()

    if do_a:
        st.session_state["job_filters"] = {
            "q": "",
            "status": "All",
            "category": "All",
            "specialization": "All",
            "pending_older_than_7d": False,
        }
        st.session_state["job_page"] = 1
        st.session_state["job_search_active"] = True
        st.rerun()

    if do_s:
        cand_f = {
            "q": (q_in or "").strip(),
            "status": sel_st,
            "category": sel_cat,
            "specialization": sel_sp,
            "pending_older_than_7d": False,
        }
        has_any = bool(cand_f["q"] or sel_st != "All" or sel_cat != "All" or sel_sp != "All")
        if not has_any:
            st.info("Enter a search term or pick a filter, or click 'Show all repair jobs'.")
        else:
            single_jid = _find_single_job_id(cand_f, role, uid)
            if single_jid is not None:
                st.session_state["selected_job_id"] = single_jid
                st.rerun()

            st.session_state["job_filters"] = cand_f
            st.session_state["job_page"] = 1
            st.session_state["job_search_active"] = True
            st.rerun()

    filters = st.session_state["job_filters"]
    search_active = bool(st.session_state.get("job_search_active", False))

    # 8. Overview (shown ONLY while no search is active)
    if not search_active:
        ch_l, ch_r = st.columns([0.60, 0.40])

        with ch_l:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Jobs by Specialization</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Repair jobs stacked across workflow stages</div>
                """,
                unsafe_allow_html=True,
            )
            st_df = ov.get("stacked_df")
            if st_df is not None and not st_df.empty:
                plot_df = st_df.sort_values("_total", ascending=True)
                fig_sb = go.Figure()
                for s_k in PIPELINE_STATUSES:
                    if s_k in plot_df.columns:
                        fig_sb.add_trace(
                            go.Bar(
                                x=plot_df[s_k],
                                y=plot_df["Specialization"],
                                name=s_k,
                                orientation="h",
                                marker_color=STATUS_HEX.get(s_k, "#4F8CFF"),
                                hovertemplate=f"<b>%{{y}}</b> · {s_k}: %{{x:,}}<extra></extra>",
                            )
                        )
                fig_sb.update_layout(
                    barmode="stack",
                    height=275,
                    margin=dict(t=8, b=28, l=8, r=16),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title=None, tickformat=",d", gridcolor="rgba(42,46,59,0.5)", tickfont=dict(color="#94A3B8")),
                    yaxis=dict(title=None, tickfont=dict(color="#E2E8F0")),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, font=dict(color="#CBD5E1", size=11)),
                )
                st.plotly_chart(fig_sb, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No specialization job data available.")
            st.markdown("</div>", unsafe_allow_html=True)

        with ch_r:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Jobs Completed Over Time</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Completed jobs per month (grouped by request date)</div>
                """,
                unsafe_allow_html=True,
            )
            m_df = ov.get("monthly_df")
            if m_df is not None and not m_df.empty:
                fig_m = px.area(m_df, x="MonthLabel", y="Count", markers=True)
                fig_m.update_traces(
                    line=dict(color="#22C55E", width=2.5),
                    fillcolor="rgba(34, 197, 94, 0.14)",
                    marker=dict(size=7, color="#22C55E"),
                    hovertemplate="<b>%{x}</b>: %{y:,} completed<extra></extra>",
                )
                fig_m.update_layout(
                    height=275,
                    margin=dict(t=8, b=24, l=8, r=12),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title=None, tickfont=dict(color="#94A3B8")),
                    yaxis=dict(title=None, tickformat=",d", gridcolor="rgba(42,46,59,0.5)", tickfont=dict(color="#94A3B8")),
                )
                st.plotly_chart(fig_m, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No monthly completion trend available.")
            st.markdown("</div>", unsafe_allow_html=True)

        stale_cnt = int(ov.get("stale_pending_7d", 0))
        if stale_cnt > 0:
            st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
            n1, n2 = st.columns([4, 1], vertical_alignment="center")
            n1.markdown(f"**Needs attention:** {stale_cnt:,} jobs have been Pending for more than 7 days.")
            if n2.button("View them", key="btn_view_stale_pending"):
                st.session_state["job_filters"] = {
                    "q": "",
                    "status": "Pending",
                    "category": "All",
                    "specialization": "All",
                    "pending_older_than_7d": True,
                }
                st.session_state["job_page"] = 1
                st.session_state["job_search_active"] = True
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            '<div class="saas-card" style="color:#94A3B8; font-size:13.5px;">Search above or pick a status to see repair jobs.</div>',
            unsafe_allow_html=True,
        )
        return

    # 9. Results (shown ONLY after a search)
    sort_opts = ["Newest first", "Oldest first", "Longest waiting", "Technician A–Z"]
    top_l, top_r = st.columns([3.2, 1.0], vertical_alignment="center")
    with top_r:
        chosen_sort = st.selectbox(
            "Sort by",
            sort_opts,
            index=sort_opts.index(st.session_state["job_sort"]) if st.session_state["job_sort"] in sort_opts else 0,
            key="job_sort_sel",
        )
        if chosen_sort != st.session_state["job_sort"]:
            st.session_state["job_sort"] = chosen_sort
            st.session_state["job_page"] = 1
            st.rerun()

    page = int(st.session_state.get("job_page", 1))
    page_size = int(st.session_state.get("job_page_size", 15))

    try:
        with st.spinner("Loading repair jobs..."):
            rows_df, total_matched = _query_jobs_page(
                filters, st.session_state["job_sort"], page, page_size, role, uid
            )
    except Exception as exc:
        st.error(f"Could not query repair jobs: {exc}")
        return

    with top_l:
        if total_matched > 0:
            s_i = (page - 1) * page_size + 1
            e_i = min(page * page_size, total_matched)
            st.markdown(f"**Showing {s_i}–{e_i} of {total_matched} repair jobs**")
        else:
            st.markdown("**Showing 0 repair jobs**")

    chips = []
    if filters.get("q"):
        chips.append(("q", f"Search: {filters['q']}"))
    if filters.get("status") and filters["status"] != "All":
        chips.append(("status", f"Status: {filters['status']}"))
    if filters.get("category") and filters["category"] != "All":
        chips.append(("category", f"Category: {filters['category']}"))
    if filters.get("specialization") and filters["specialization"] != "All":
        chips.append(("specialization", f"Specialization: {filters['specialization']}"))
    if filters.get("pending_older_than_7d"):
        chips.append(("pending_older_than_7d", "Pending > 7 days"))

    b_c, ch_c = st.columns([1.1, 4.9], vertical_alignment="center")
    if b_c.button("← Back to overview", key="job_back_ov"):
        _reset_filters()
        st.rerun()

    if chips:
        c_cols = ch_c.columns(len(chips))
        for idx, (k_name, k_lbl) in enumerate(chips):
            if c_cols[idx].button(f"{k_lbl} ✕", key=f"job_chip_{k_name}"):
                st.session_state["job_filters"][k_name] = False if k_name == "pending_older_than_7d" else ("" if k_name == "q" else "All")
                st.session_state["job_page"] = 1
                st.rerun()

    if total_matched == 0 or rows_df.empty:
        st.markdown('<div class="saas-card" style="margin-top:12px;">', unsafe_allow_html=True)
        st.markdown("**No repair jobs match your search**")
        if st.button("Clear filters", key="job_empty_clear"):
            st.cache_data.clear()
            _reset_filters()
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        return

    disp_rows = []
    job_ids_page = []
    for _, r in rows_df.iterrows():
        jid = int(r["JobID"])
        job_ids_page.append(jid)
        dev_str = f"{str(r.get('BrandName') or '').strip()} {str(r.get('ModelName') or '').strip()}".strip() or "—"
        comp_s = str(r.get("ComplaintDescription") or "").strip().replace("\n", " ")
        comp_short = (comp_s[:68] + "…") if len(comp_s) > 68 else (comp_s or "—")
        req_dt = r.get("RequestedAt")

        disp_rows.append(
            {
                "Job": f"#{jid}",
                "Customer": str(r.get("CustomerName") or "—"),
                "Device": dev_str,
                "Complaint": comp_short,
                "Technician": clean_technician_display(str(r.get("TechnicianName") or "")),
                "Specialization": str(r.get("Specialization") or "—"),
                "Status": _status_badge_label(str(r.get("JobStatus") or "Pending")),
                "Age": format_age_label(req_dt),
            }
        )

    df_show = pd.DataFrame(disp_rows)
    tbl_h = min(980, 42 + len(df_show) * 36)

    ev = st.dataframe(
        df_show,
        use_container_width=True,
        hide_index=True,
        height=tbl_h,
        on_select="rerun",
        selection_mode="single-row",
        key="job_results_table",
        column_config={
            "Job": st.column_config.TextColumn("Job", width="small"),
            "Customer": st.column_config.TextColumn("Customer", width="medium"),
            "Device": st.column_config.TextColumn("Device", width="medium"),
            "Complaint": st.column_config.TextColumn("Complaint", width="large"),
            "Technician": st.column_config.TextColumn("Technician", width="medium"),
            "Specialization": st.column_config.TextColumn("Specialization", width="medium"),
            "Status": st.column_config.TextColumn("Status", width="small"),
            "Age": st.column_config.TextColumn("Age", width="small"),
        },
    )

    sel = ev.selection.rows if ev and ev.selection else []
    if sel:
        pos = sel[0]
        if 0 <= pos < len(job_ids_page):
            st.session_state["selected_job_id"] = job_ids_page[pos]
            st.rerun()

    total_pages = max(1, (total_matched + page_size - 1) // page_size)
    p1, p2, p3, p4 = st.columns([1.0, 1.6, 1.0, 1.4], vertical_alignment="center")

    if p1.button("Previous", disabled=(page <= 1), use_container_width=True, key="job_pg_prev"):
        st.session_state["job_page"] = page - 1
        st.rerun()

    p2.markdown(f"<div style='text-align:center; color:#CBD5E1;'>Page {page} of {total_pages}</div>", unsafe_allow_html=True)

    if p3.button("Next", disabled=(page >= total_pages), use_container_width=True, key="job_pg_next"):
        st.session_state["job_page"] = page + 1
        st.rerun()

    sz_opts = [10, 15, 25]
    new_sz = p4.selectbox(
        "Rows per page",
        sz_opts,
        index=sz_opts.index(page_size) if page_size in sz_opts else 1,
        label_visibility="collapsed",
        key="job_pg_sz_sel",
    )
    if new_sz != page_size:
        st.session_state["job_page_size"] = new_sz
        st.session_state["job_page"] = 1
        st.rerun()


if __name__ == "__main__":
    render()