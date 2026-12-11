import re
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data.queries import (
    check_db_connection,
    get_technician_jobs,
    get_technician_parts_used,
    get_technicians,
)
from logic.services import add_technician
from utils.technicians_ui import (
    SPECIALIZATION_ICONS,
    badge,
    clean_display_name,
    format_date_dd_mmm_yyyy,
    format_inr,
    format_phone,
    initials_from_name,
    inject_css,
    render_sidebar,
)

st.set_page_config(
    page_title="RepairDesk | Technicians",
    page_icon="🛠️",
    layout="wide",
)

SPECIALIZATIONS = [
    "Laptop & Mobile",
    "General Electronics",
    "Washing Machine & Kitchen",
    "Refrigeration & AC",
    "Television & Display",
]

AVAILABILITY_STRIP_STATUSES = ["Available", "Busy", "On Leave"]
AVAILABILITY_OPTIONS = ["Available", "Busy", "On Leave", "Inactive"]
EXPERIENCE_BUCKETS = ["Any", "0–2 yrs", "3–5 yrs", "6–10 yrs", "10+ yrs"]

AVAIL_HEX = {
    "Available": "#22C55E",
    "Busy": "#F59E0B",
    "On Leave": "#6B7280",
    "Inactive": "#94A3B8",
}

PLOTLY_CFG = {"displayModeBar": False}


def _get_db_conn():
    """Resolves the active SQL Server pyodbc connection from project modules."""
    for mod_name, fn_name in (
        ("data.db", "get_connection"),
        ("data.db", "get_db_connection"),
        ("data.queries", "get_connection"),
        ("data.queries", "get_db_connection"),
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


def _can_add_or_export(role: str) -> bool:
    return role.lower() in ("admin", "manager")


def _can_view_phone(role: str) -> bool:
    return role.lower() in ("admin", "manager", "technician")


def _can_change_availability(role: str, uid, tech_id: int) -> bool:
    r = role.lower()
    if r in ("admin", "manager"):
        return True
    if r == "technician" and uid is not None and str(uid) == str(tech_id):
        return True
    return False


def _avail_badge_str(av: str) -> str:
    val = str(av or "Available").strip()
    if val == "Available":
        return "🟢 Available"
    if val == "Busy":
        return "🟡 Busy"
    if val == "On Leave":
        return "⚪ On Leave"
    return f"⚪ {val}"


def _avail_tone(av: str) -> str:
    val = str(av or "").strip()
    if val == "Available":
        return "available"
    if val == "Busy":
        return "busy"
    return "leave"


def _role_where_tech(role: str, uid) -> tuple[str, list]:
    """Role filter on Technicians (aliased as t)."""
    r = role.lower()
    if r == "technician" and uid is not None:
        return " AND t.TechnicianID = ? ", [uid]
    if r == "customer" and uid is not None:
        return (
            " AND EXISTS (SELECT 1 FROM RepairJobs rj JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID "
            "WHERE rj.TechnicianID = t.TechnicianID AND sr.CustomerID = ?) ",
            [uid],
        )
    return "", []


def _exp_bucket_sql(bucket: str) -> tuple[str, list]:
    exp_expr = "COALESCE(t.ExperienceYears, 0)"
    if bucket == "0–2 yrs":
        return f" AND {exp_expr} BETWEEN ? AND ? ", [0, 2]
    if bucket == "3–5 yrs":
        return f" AND {exp_expr} BETWEEN ? AND ? ", [3, 5]
    if bucket == "6–10 yrs":
        return f" AND {exp_expr} BETWEEN ? AND ? ", [6, 10]
    if bucket == "10+ yrs":
        return f" AND {exp_expr} > ? ", [10]
    return "", []


@st.cache_data(ttl=60, show_spinner=False)
def _load_overview_metrics(role: str, uid) -> dict:
    """Loads summary counts, availability strip counts, specialization tiles, and chart data."""
    empty = {
        "total": 0,
        "available": 0,
        "busy": 0,
        "on_leave": 0,
        "spec_tiles": {s: {"total": 0, "avail": 0} for s in SPECIALIZATIONS},
        "stacked_df": pd.DataFrame(),
        "workload_df": pd.DataFrame(columns=["Specialization", "ActiveJobs"]),
    }
    conn = _get_db_conn()
    if conn is None:
        df = get_technicians("", "All")
        if df is None or df.empty:
            return empty
        if role.lower() == "technician" and uid is not None and "TechnicianID" in df.columns:
            df = df[df["TechnicianID"] == uid]
        av_s = df.get("AvailabilityStatus", pd.Series(dtype=str)).fillna("Available").astype(str)
        sp_s = df.get("Specialization", pd.Series(dtype=str)).fillna("General Electronics").astype(str)
        spec_tiles = {}
        for s in SPECIALIZATIONS:
            m = sp_s == s
            spec_tiles[s] = {"total": int(m.sum()), "avail": int(((m) & (av_s == "Available")).sum())}
        return {
            "total": int(len(df)),
            "available": int((av_s == "Available").sum()),
            "busy": int((av_s == "Busy").sum()),
            "on_leave": int((av_s == "On Leave").sum()),
            "spec_tiles": spec_tiles,
            "stacked_df": pd.DataFrame(),
            "workload_df": pd.DataFrame(columns=["Specialization", "ActiveJobs"]),
        }

    role_sql, r_params = _role_where_tech(role, uid)

    sql_cards = f"""
        SELECT
            COUNT(*) AS TotalTech,
            SUM(CASE WHEN t.AvailabilityStatus = 'Available' THEN 1 ELSE 0 END) AS AvailCnt,
            SUM(CASE WHEN t.AvailabilityStatus = 'Busy' THEN 1 ELSE 0 END) AS BusyCnt,
            SUM(CASE WHEN t.AvailabilityStatus = 'On Leave' THEN 1 ELSE 0 END) AS LeaveCnt
        FROM Technicians t
        WHERE 1=1 {role_sql}
    """

    sql_spec_av = f"""
        SELECT
            COALESCE(NULLIF(LTRIM(RTRIM(t.Specialization)), ''), 'General Electronics') AS Spec,
            COALESCE(t.AvailabilityStatus, 'Available') AS Avail,
            COUNT(*) AS Cnt
        FROM Technicians t
        WHERE 1=1 {role_sql}
        GROUP BY
            COALESCE(NULLIF(LTRIM(RTRIM(t.Specialization)), ''), 'General Electronics'),
            COALESCE(t.AvailabilityStatus, 'Available')
    """

    sql_workload = f"""
        SELECT
            COALESCE(NULLIF(LTRIM(RTRIM(t.Specialization)), ''), 'General Electronics') AS Spec,
            COUNT(rj.JobID) AS ActiveJobs
        FROM Technicians t
        LEFT JOIN RepairJobs rj
            ON t.TechnicianID = rj.TechnicianID
            AND LOWER(COALESCE(rj.JobStatus, '')) NOT IN ('completed', 'closed', 'cancelled')
        WHERE 1=1 {role_sql}
        GROUP BY COALESCE(NULLIF(LTRIM(RTRIM(t.Specialization)), ''), 'General Electronics')
        HAVING COUNT(rj.JobID) > 0
        ORDER BY ActiveJobs DESC
    """

    with conn:
        cur = conn.cursor()
        cur.execute(sql_cards, r_params)
        c_row = cur.fetchone()

        cur.execute(sql_spec_av, r_params)
        sa_rows = cur.fetchall()

        cur.execute(sql_workload, r_params)
        w_rows = cur.fetchall()

    spec_tiles = {s: {"total": 0, "avail": 0} for s in SPECIALIZATIONS}
    spec_totals = {}
    grid_map = {}

    for sp_val, av_val, cnt_val in sa_rows:
        sp = str(sp_val or "General Electronics")
        av = str(av_val or "Available")
        cnt = int(cnt_val or 0)
        spec_totals[sp] = spec_totals.get(sp, 0) + cnt
        grid_map.setdefault(sp, {})[av] = grid_map.get(sp, {}).get(av, 0) + cnt
        if sp in spec_tiles:
            spec_tiles[sp]["total"] += cnt
            if av == "Available":
                spec_tiles[sp]["avail"] += cnt

    ordered_specs = sorted(spec_totals.keys(), key=lambda k: spec_totals[k], reverse=True)
    stacked_records = []
    for sp in ordered_specs:
        rec = {"Specialization": sp, "_total": spec_totals[sp]}
        for st_k in AVAILABILITY_STRIP_STATUSES:
            rec[st_k] = int(grid_map.get(sp, {}).get(st_k, 0))
        stacked_records.append(rec)

    stacked_df = pd.DataFrame(stacked_records) if stacked_records else pd.DataFrame()
    workload_df = (
        pd.DataFrame([{"Specialization": str(r[0]), "ActiveJobs": int(r[1] or 0)} for r in w_rows])
        if w_rows
        else pd.DataFrame(columns=["Specialization", "ActiveJobs"])
    )

    return {
        "total": int(c_row[0] or 0) if c_row else 0,
        "available": int(c_row[1] or 0) if c_row else 0,
        "busy": int(c_row[2] or 0) if c_row else 0,
        "on_leave": int(c_row[3] or 0) if c_row else 0,
        "spec_tiles": spec_tiles,
        "stacked_df": stacked_df,
        "workload_df": workload_df,
    }


def _build_tech_where(filters: dict, role: str, uid) -> tuple[str, list]:
    role_sql, params = _role_where_tech(role, uid)
    clause = f" WHERE 1=1 {role_sql} "

    q = (filters.get("q") or "").strip()
    if q:
        like_v = f"%{q}%"
        if q.isdigit():
            clause += (
                " AND (t.TechnicianID = ? OR CAST(t.TechnicianID AS NVARCHAR(50)) LIKE ? "
                "OR t.FullName LIKE ? OR t.PhoneNumber LIKE ?) "
            )
            params.extend([int(q), like_v, like_v, like_v])
        else:
            clause += " AND (t.FullName LIKE ? OR t.PhoneNumber LIKE ?) "
            params.extend([like_v, like_v])

    sp = filters.get("specialization")
    if sp and sp != "All":
        clause += " AND t.Specialization = ? "
        params.append(sp)

    av = filters.get("availability")
    if av and av != "All":
        clause += " AND t.AvailabilityStatus = ? "
        params.append(av)

    exp_sql, exp_params = _exp_bucket_sql(filters.get("experience") or "Any")
    clause += exp_sql
    params.extend(exp_params)

    return clause, params


def _order_by_tech_sql(sort_opt: str) -> str:
    return {
        "Name A–Z": "t.FullName ASC, t.TechnicianID ASC",
        "Most experienced": "COALESCE(t.ExperienceYears, 0) DESC, t.FullName ASC",
        "Fewest active jobs": "ActiveJobsCount ASC, t.FullName ASC",
        "Newest joined": "t.CreatedAt DESC, t.TechnicianID DESC",
    }.get(sort_opt, "t.FullName ASC, t.TechnicianID ASC")


@st.cache_data(ttl=60, show_spinner=False)
def _query_techs_page(filters: dict, sort_by: str, page: int, page_size: int, role: str, uid) -> tuple[pd.DataFrame, int]:
    """Queries a single page of technicians with active/completed job counts via OFFSET / FETCH NEXT."""
    conn = _get_db_conn()
    if conn is None:
        df = get_technicians("", "All")
        if df is None or df.empty:
            return pd.DataFrame(), 0
        q = (filters.get("q") or "").strip().lower()
        if q:
            mask = pd.Series(False, index=df.index)
            for col in ("TechnicianID", "FullName", "PhoneNumber", "Specialization"):
                if col in df.columns:
                    mask = mask | df[col].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            df = df[mask]
        sp = filters.get("specialization")
        if sp and sp != "All" and "Specialization" in df.columns:
            df = df[df["Specialization"] == sp]
        av = filters.get("availability")
        if av and av != "All" and "AvailabilityStatus" in df.columns:
            df = df[df["AvailabilityStatus"] == av]
        total_cnt = int(len(df))
        offset = max(0, (page - 1) * page_size)
        return df.iloc[offset : offset + page_size].copy(), total_cnt

    where_sql, params = _build_tech_where(filters, role, uid)
    order_sql = _order_by_tech_sql(sort_by)
    offset = max(0, (page - 1) * page_size)

    count_sql = f"SELECT COUNT(*) FROM Technicians t {where_sql}"
    data_sql = f"""
        SELECT
            t.TechnicianID,
            t.FullName,
            t.Specialization,
            t.ExperienceYears,
            t.AvailabilityStatus,
            t.CreatedAt,
            (
                SELECT COUNT(*)
                FROM RepairJobs rj
                WHERE rj.TechnicianID = t.TechnicianID
                  AND LOWER(COALESCE(rj.JobStatus, '')) NOT IN ('completed', 'closed', 'cancelled')
            ) AS ActiveJobsCount,
            (
                SELECT COUNT(*)
                FROM RepairJobs rj2
                WHERE rj2.TechnicianID = t.TechnicianID
                  AND LOWER(COALESCE(rj2.JobStatus, '')) = 'completed'
            ) AS CompletedJobsCount
        FROM Technicians t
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
def _query_all_filtered_techs(filters: dict, sort_by: str, role: str, uid) -> pd.DataFrame:
    conn = _get_db_conn()
    if conn is None:
        df, _ = _query_techs_page(filters, sort_by, 1, 100000, role, uid)
        return df
    where_sql, params = _build_tech_where(filters, role, uid)
    order_sql = _order_by_tech_sql(sort_by)
    sql = f"""
        SELECT
            t.TechnicianID,
            t.FullName,
            t.Specialization,
            t.ExperienceYears,
            t.AvailabilityStatus,
            t.CreatedAt
        FROM Technicians t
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
def _check_single_tech_match(filters: dict, role: str, uid) -> int | None:
    q = (filters.get("q") or "").strip()
    if not q:
        return None
    conn = _get_db_conn()
    if conn is None:
        df = get_technicians("", "All")
        if df is None or df.empty or "TechnicianID" not in df.columns:
            return None
        if q.isdigit():
            matches = df[df["TechnicianID"].astype(str).str.strip() == q]["TechnicianID"].tolist()
            return int(matches[0]) if len(matches) == 1 else None
        return None

    role_sql, r_params = _role_where_tech(role, uid)
    if q.isdigit():
        sql = f"SELECT t.TechnicianID FROM Technicians t WHERE t.TechnicianID = ? {role_sql}"
        with conn:
            cur = conn.cursor()
            cur.execute(sql, [int(q)] + r_params)
            ids = [int(r[0]) for r in cur.fetchall()]
        return ids[0] if len(ids) == 1 else None

    where_sql, params = _build_tech_where(filters, role, uid)
    sql = f"SELECT TOP 2 t.TechnicianID FROM Technicians t {where_sql}"
    with conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        ids = [int(r[0]) for r in cur.fetchall()]
    return ids[0] if len(ids) == 1 else None


@st.cache_data(ttl=60, show_spinner=False)
def _load_technician_profile(tech_id: int, role: str, uid) -> dict | None:
    conn = _get_db_conn()
    if conn is None:
        df = get_technicians("", "All")
        if df is None or df.empty or "TechnicianID" not in df.columns:
            return None
        match = df[df["TechnicianID"] == int(tech_id)]
        return match.iloc[0].to_dict() if not match.empty else None
    role_sql, params = _role_where_tech(role, uid)
    sql = f"""
        SELECT
            t.TechnicianID,
            t.FullName,
            t.PhoneNumber,
            t.Specialization,
            t.ExperienceYears,
            t.AvailabilityStatus,
            t.CreatedAt
        FROM Technicians t
        WHERE t.TechnicianID = ? {role_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [int(tech_id)] + params)
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


@st.cache_data(ttl=60, show_spinner=False)
def _load_tech_stats_and_tabs(tech_id: int) -> dict:
    """Loads mini stat card metrics, assigned jobs, customers/products, and parts/invoices."""
    out = {
        "active_jobs": 0,
        "completed_jobs": 0,
        "completion_pct": 0.0,
        "labour_rev": 0.0,
        "jobs_df": pd.DataFrame(),
        "cust_prod_df": pd.DataFrame(),
        "parts_inv_df": pd.DataFrame(),
    }
    conn = _get_db_conn()
    if conn is None:
        j_df = get_technician_jobs(tech_id)
        if j_df is not None and not j_df.empty:
            out["jobs_df"] = j_df
            out["completed_jobs"] = int(len(j_df))
        p_df = get_technician_parts_used(tech_id)
        if p_df is not None and not p_df.empty:
            out["parts_inv_df"] = p_df
        return out

    with conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                rj.JobID,
                rj.RequestID,
                sr.ComplaintDescription,
                sr.Priority,
                rj.JobStatus,
                sr.RequestedAt,
                rj.LabourCharge,
                p.BrandName,
                p.ModelName,
                p.SerialNumber,
                c.FullName AS CustomerName,
                c.City
            FROM RepairJobs rj
            LEFT JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
            LEFT JOIN Products p ON sr.ProductID = p.ProductID
            LEFT JOIN Customers c ON sr.CustomerID = c.CustomerID
            WHERE rj.TechnicianID = ?
            ORDER BY rj.JobID DESC
            """,
            [int(tech_id)],
        )
        j_cols = [d[0] for d in cur.description]
        j_rows = cur.fetchall()
        j_df = pd.DataFrame.from_records(j_rows, columns=j_cols) if j_rows else pd.DataFrame(columns=j_cols)
        out["jobs_df"] = j_df

        if not j_df.empty:
            st_series = j_df["JobStatus"].fillna("").astype(str).str.lower()
            comp_cnt = int((st_series == "completed").sum())
            act_cnt = int((~st_series.isin(["completed", "closed", "cancelled"])).sum())
            total_j = int(len(j_df))
            out["completed_jobs"] = comp_cnt
            out["active_jobs"] = act_cnt
            out["completion_pct"] = (comp_cnt / total_j * 100.0) if total_j > 0 else 0.0
            out["labour_rev"] = float(pd.to_numeric(j_df["LabourCharge"], errors="coerce").fillna(0.0).sum())

            cp_df = j_df[["CustomerName", "City", "BrandName", "ModelName", "SerialNumber"]].drop_duplicates()
            out["cust_prod_df"] = cp_df

        cur.execute(
            """
            SELECT
                i.InvoiceID,
                i.InvoiceDate,
                sp.PartName,
                rp.QuantityUsed,
                i.TotalAmount,
                i.PaymentStatus
            FROM RepairJobs rj
            LEFT JOIN Invoices i ON rj.RequestID = i.RequestID
            LEFT JOIN RepairParts rp ON rj.JobID = rp.JobID
            LEFT JOIN SpareParts sp ON rp.PartID = sp.PartID
            WHERE rj.TechnicianID = ? AND i.InvoiceID IS NOT NULL
            ORDER BY i.InvoiceID DESC
            """,
            [int(tech_id)],
        )
        p_cols = [d[0] for d in cur.description]
        p_rows = cur.fetchall()
        out["parts_inv_df"] = pd.DataFrame.from_records(p_rows, columns=p_cols) if p_rows else pd.DataFrame(columns=p_cols)

    return out


def _phone_exists(phone_10: str) -> bool:
    conn = _get_db_conn()
    if conn is None:
        return False
    digits = re.sub(r"\D", "", phone_10)
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM Technicians WHERE PhoneNumber IN (?, ?)", [digits, f"+91{digits}"])
        return int(cur.fetchone()[0] or 0) > 0


def _update_availability_transactional(tech_id: int, new_status: str, active_jobs_cnt: int) -> tuple[bool, str]:
    if new_status == "On Leave" and active_jobs_cnt > 0:
        return False, "Cannot set status to On Leave while this technician has active assigned jobs."

    conn = _get_db_conn()
    if conn is None:
        return False, "Database connection unavailable."

    with conn:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION")
        try:
            cur.execute(
                "UPDATE Technicians SET AvailabilityStatus = ? WHERE TechnicianID = ?",
                [new_status, int(tech_id)],
            )
            cur.execute("COMMIT")
            return True, "Updated"
        except Exception as exc:
            cur.execute("ROLLBACK")
            return False, str(exc)


def _reset_filters() -> None:
    st.session_state["tech_filters"] = {
        "q": "",
        "specialization": "All",
        "availability": "All",
        "experience": "Any",
    }
    st.session_state["tech_page"] = 1
    st.session_state["tech_search_active"] = False
    st.session_state["selected_technician_id"] = None


@st.dialog("Add technician")
def _open_add_technician_dialog(role: str) -> None:
    if not _can_add_or_export(role):
        st.error("Only administrators can add technicians.")
        return

    st.markdown("**Personal**")
    full_name = st.text_input("Full name *", placeholder="e.g., Rohan Mehta", key="dlg_tech_name")
    phone_raw = st.text_input("Mobile number * (+91)", placeholder="10-digit mobile number", key="dlg_tech_phone")

    st.markdown("**Work**")
    spec_opts = SPECIALIZATIONS + ["Other"]
    spec = st.selectbox("Specialization *", spec_opts, key="dlg_tech_spec")
    exp_yrs = st.number_input("Experience in years", min_value=0, max_value=40, value=2, step=1, key="dlg_tech_exp")
    avail = st.selectbox("Availability", AVAILABILITY_STRIP_STATUSES, index=0, key="dlg_tech_avail")

    err_box = st.empty()
    c1, c2 = st.columns(2)
    save_btn = c1.button("Save technician", type="primary", use_container_width=True)
    cancel_btn = c2.button("Cancel", use_container_width=True)

    if cancel_btn:
        st.rerun()

    if save_btn:
        digits = re.sub(r"\D", "", phone_raw or "")
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]

        errs = []
        if not (full_name or "").strip():
            errs.append("Full name is required.")
        if len(digits) != 10:
            errs.append("Mobile number must be exactly 10 digits.")
        elif _phone_exists(digits):
            errs.append("A technician with this mobile number already exists.")

        if errs:
            err_box.error(" ".join(errs))
            return

        try:
            with st.spinner("Saving technician..."):
                new_tid = add_technician(full_name.strip(), digits, spec, int(exp_yrs), avail)
            st.cache_data.clear()
            st.toast("Technician added")
            if new_tid:
                st.session_state["selected_technician_id"] = int(new_tid)
            st.rerun()
        except Exception as exc:
            err_box.error(f"Could not add technician: {exc}")


def _render_profile_page(tech_id: int, role: str, uid) -> None:
    if role.lower() != "technician":
        if st.button("← Back to results", key="tech_prof_back"):
            st.session_state["selected_technician_id"] = None
            st.rerun()

    try:
        with st.spinner("Loading technician profile..."):
            prof = _load_technician_profile(tech_id, role, uid)
    except Exception as exc:
        st.error(f"Could not load technician profile: {exc}")
        return

    if not prof:
        st.warning("Technician profile not found or not accessible.")
        return

    clean_n = clean_display_name(str(prof.get("FullName") or ""))
    av_cur = str(prof.get("AvailabilityStatus") or "Available")
    exp_val = prof.get("ExperienceYears")
    exp_str = f"{int(exp_val)} yrs" if pd.notna(exp_val) else "—"
    joined_str = format_date_dd_mmm_yyyy(prof.get("CreatedAt"))
    phone_str = format_phone(prof.get("PhoneNumber")) if _can_view_phone(role) else None

    st.markdown(
        f'<div style="font-size:12.5px; color:#94A3B8; margin:8px 0 14px 0;">'
        f'Technicians / <span style="color:#F8FAFC;">{clean_n}</span></div>',
        unsafe_allow_html=True,
    )

    phone_html = (
        f'<span style="color:#94A3B8; font-size:13px; margin-left:12px;">Phone: {phone_str}</span>'
        if phone_str
        else ""
    )

    st.markdown(
        f"""
        <div class="saas-card section-gap">
            <div style="display:flex; align-items:center; gap:16px; flex-wrap:wrap;">
                <div class="avatar-lg">{initials_from_name(clean_n)}</div>
                <div>
                    <div style="font-size:22px; font-weight:700; color:#F8FAFC;">{clean_n}</div>
                    <div style="color:#94A3B8; font-size:13px; margin-top:2px;">
                        Technician ID #{tech_id} · Joined {joined_str}{phone_html}
                    </div>
                    <div style="display:flex; gap:8px; margin-top:8px; flex-wrap:wrap;">
                        {badge(str(prof.get("Specialization") or "—"), "neutral")}
                        {badge(exp_str, "muted")}
                        {badge(_avail_badge_str(av_cur), _avail_tone(av_cur))}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        stats = _load_tech_stats_and_tabs(tech_id)
    except Exception as exc:
        st.error(f"Could not load technician job metrics: {exc}")
        stats = {
            "active_jobs": 0,
            "completed_jobs": 0,
            "completion_pct": 0.0,
            "labour_rev": 0.0,
            "jobs_df": pd.DataFrame(),
            "cust_prod_df": pd.DataFrame(),
            "parts_inv_df": pd.DataFrame(),
        }

    if _can_change_availability(role, uid, tech_id):
        st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
        st.markdown('<div style="font-size:13px; font-weight:600; color:#CBD5E1; margin-bottom:10px;">Availability Status</div>', unsafe_allow_html=True)
        av_cols = st.columns(3)
        for idx, st_opt in enumerate(AVAILABILITY_STRIP_STATUSES):
            b_type = "primary" if st_opt == av_cur else "secondary"
            if av_cols[idx].button(st_opt, type=b_type, use_container_width=True, key=f"prof_av_btn_{st_opt}"):
                if st_opt != av_cur:
                    st.session_state["pending_av_change"] = st_opt

        pending_av = st.session_state.get("pending_av_change")
        if pending_av and pending_av != av_cur:
            st.info(f"Confirm changing availability from **{av_cur}** to **{pending_av}**?")
            c_ok, c_no = st.columns([1.2, 1.2])
            if c_ok.button("Confirm change", type="primary", key="confirm_av_change"):
                ok, msg = _update_availability_transactional(tech_id, pending_av, int(stats["active_jobs"]))
                st.session_state["pending_av_change"] = None
                if ok:
                    st.cache_data.clear()
                    st.toast(f"Availability updated to {pending_av}")
                    st.rerun()
                else:
                    st.warning(msg)
            if c_no.button("Cancel", key="cancel_av_change"):
                st.session_state["pending_av_change"] = None
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    m1, m2, m3, m4 = st.columns(4)
    m1.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Active Jobs</div><div class="mini-stat-val">{int(stats["active_jobs"]):,}</div></div>',
        unsafe_allow_html=True,
    )
    m2.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Completed Jobs</div><div class="mini-stat-val">{int(stats["completed_jobs"]):,}</div></div>',
        unsafe_allow_html=True,
    )
    m3.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Completion Rate</div><div class="mini-stat-val">{float(stats["completion_pct"]):.0f}%</div></div>',
        unsafe_allow_html=True,
    )
    m4.markdown(
        f'<div class="mini-stat section-gap"><div class="mini-stat-label">Labour Revenue</div><div class="mini-stat-val">{format_inr(stats["labour_rev"])}</div></div>',
        unsafe_allow_html=True,
    )

    tab_jobs, tab_cp, tab_pi = st.tabs(["Assigned Jobs", "Customers & Products", "Spare Parts & Invoices"])

    with tab_jobs:
        j_df = stats["jobs_df"]
        if j_df is None or j_df.empty:
            st.markdown('<div class="saas-card">No jobs assigned yet</div>', unsafe_allow_html=True)
        else:
            job_rows = []
            req_ids = []
            for _, r in j_df.iterrows():
                req_id = r.get("RequestID")
                req_ids.append(int(req_id) if pd.notna(req_id) else None)
                dev = f"{str(r.get('BrandName') or '').strip()} {str(r.get('ModelName') or '').strip()}".strip() or "—"
                issue_s = str(r.get("ComplaintDescription") or "").strip().replace("\n", " ")
                issue_short = (issue_s[:68] + "…") if len(issue_s) > 68 else (issue_s or "—")
                st_raw = str(r.get("JobStatus") or "Assigned")
                st_low = st_raw.lower()
                if "complet" in st_low:
                    st_lbl = "🟢 Completed"
                elif "prog" in st_low or "diagnos" in st_low or "repair" in st_low:
                    st_lbl = "🔵 In Progress"
                else:
                    st_lbl = "🟡 Assigned"

                job_rows.append(
                    {
                        "Request ID": f"#{int(req_id)}" if pd.notna(req_id) else "—",
                        "Device": dev,
                        "Issue": issue_short,
                        "Priority": str(r.get("Priority") or "—"),
                        "Job Status": st_lbl,
                        "Assigned On": format_date_dd_mmm_yyyy(r.get("RequestedAt")),
                        "Labour Charge": format_inr(r.get("LabourCharge")),
                    }
                )

            j_ev = st.dataframe(
                pd.DataFrame(job_rows),
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
                key="tech_assigned_jobs_tbl",
            )
            sel = j_ev.selection.rows if j_ev and j_ev.selection else []
            if sel and 0 <= sel[0] < len(req_ids) and req_ids[sel[0]] is not None:
                st.session_state["selected_request_id"] = req_ids[sel[0]]
                st.session_state["active_page"] = "Service Requests"
                st.rerun()

    with tab_cp:
        cp_df = stats["cust_prod_df"]
        if cp_df is None or cp_df.empty:
            st.markdown('<div class="saas-card">No linked customers or products yet</div>', unsafe_allow_html=True)
        else:
            cp_rows = []
            for _, r in cp_df.iterrows():
                prod_str = f"{str(r.get('BrandName') or '').strip()} {str(r.get('ModelName') or '').strip()}".strip() or "—"
                cp_rows.append(
                    {
                        "Customer Name": str(r.get("CustomerName") or "—"),
                        "City": str(r.get("City") or "—"),
                        "Product": prod_str,
                        "Serial Number": str(r.get("SerialNumber") or "—"),
                    }
                )
            st.dataframe(pd.DataFrame(cp_rows), use_container_width=True, hide_index=True)

    with tab_pi:
        pi_df = stats["parts_inv_df"]
        if pi_df is None or pi_df.empty:
            st.markdown('<div class="saas-card">No spare parts or invoices recorded yet</div>', unsafe_allow_html=True)
        else:
            pi_rows = []
            for _, r in pi_df.iterrows():
                iid = r.get("InvoiceID")
                part_n = str(r.get("PartName") or "").strip()
                qty_v = r.get("QuantityUsed")
                if part_n and pd.notna(qty_v):
                    parts_str = f"{part_n} × {int(qty_v)}"
                elif part_n:
                    parts_str = part_n
                else:
                    parts_str = "—"

                pay_s = str(r.get("PaymentStatus") or "Unpaid").strip().lower()
                if "paid" in pay_s and "un" not in pay_s and "part" not in pay_s:
                    pay_lbl = "🟢 Paid"
                elif "part" in pay_s:
                    pay_lbl = "🟠 Partial"
                else:
                    pay_lbl = "🔴 Unpaid"

                pi_rows.append(
                    {
                        "Invoice No.": f"INV-{int(iid)}" if pd.notna(iid) else "—",
                        "Date": format_date_dd_mmm_yyyy(r.get("InvoiceDate")),
                        "Parts Used": parts_str,
                        "Amount": format_inr(r.get("TotalAmount")),
                        "Payment Status": pay_lbl,
                    }
                )
            st.dataframe(pd.DataFrame(pi_rows), use_container_width=True, hide_index=True)


def render() -> None:
    inject_css()

    st.session_state.setdefault("tech_search_active", False)
    st.session_state.setdefault("selected_technician_id", None)
    st.session_state.setdefault("tech_page", 1)
    st.session_state.setdefault("tech_page_size", 15)
    st.session_state.setdefault("tech_sort", "Name A–Z")
    st.session_state.setdefault(
        "tech_filters",
        {
            "q": "",
            "specialization": "All",
            "availability": "All",
            "experience": "Any",
        },
    )

    role, uid = _current_role_and_user()
    try:
        db_ok = bool(check_db_connection())
    except Exception:
        db_ok = _get_db_conn() is not None

    render_sidebar(active_page="Technicians", db_connected=db_ok)

    if role.lower() == "technician" and uid is not None and str(uid).isdigit():
        _render_profile_page(int(uid), role, uid)
        return

    if st.session_state.get("selected_technician_id") is not None:
        _render_profile_page(int(st.session_state["selected_technician_id"]), role, uid)
        return

    filters = st.session_state["tech_filters"]
    search_active = bool(st.session_state.get("tech_search_active", False))

    h_l, h_r = st.columns([2.6, 1.4], vertical_alignment="center")
    with h_l:
        st.markdown(
            """
            <div class="section-gap">
                <h1 style="font-size:28px; font-weight:600; color:#F8FAFC; margin:0; letter-spacing:-0.02em;">Technicians</h1>
                <p style="font-size:13.5px; color:#94A3B8; margin:4px 0 0 0;">Team, skills, availability and assigned jobs</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h_r:
        if _can_add_or_export(role):
            b_add, b_exp = st.columns(2)
            if b_add.button("+ Add Technician", type="primary", use_container_width=True, key="btn_open_add_tech"):
                _open_add_technician_dialog(role)

            csv_data = b""
            if search_active:
                try:
                    exp_df = _query_all_filtered_techs(filters, st.session_state["tech_sort"], role, uid)
                    if not exp_df.empty:
                        csv_data = exp_df.to_csv(index=False).encode("utf-8")
                except Exception as exc:
                    st.error(f"Could not export CSV: {exc}")

            b_exp.download_button(
                "Export CSV",
                data=csv_data,
                file_name="technicians_filtered.csv",
                mime="text/csv",
                use_container_width=True,
                disabled=not search_active or len(csv_data) == 0,
            )

    try:
        with st.spinner("Loading technician metrics..."):
            ov = _load_overview_metrics(role, uid)
    except Exception as exc:
        st.error(f"Could not load technician metrics: {exc}")
        ov = {
            "total": 0,
            "available": 0,
            "busy": 0,
            "on_leave": 0,
            "spec_tiles": {s: {"total": 0, "avail": 0} for s in SPECIALIZATIONS},
            "stacked_df": pd.DataFrame(),
            "workload_df": pd.DataFrame(columns=["Specialization", "ActiveJobs"]),
        }

    c1, c2, c3, c4 = st.columns(4)
    cards = [
        (c1, "🧑‍🔧", "rgba(79,140,255,0.15)", "Total Technicians", f"{ov['total']:,}", "Active roster"),
        (c2, "🟢", "rgba(34,197,94,0.15)", "Available", f"{ov['available']:,}", "Ready for assignment"),
        (c3, "🟡", "rgba(245,158,11,0.15)", "Busy", f"{ov['busy']:,}", "On active repair"),
        (c4, "⚪", "rgba(107,114,128,0.16)", "On Leave", f"{ov['on_leave']:,}", "Temporarily away"),
    ]
    for col, ic, bg, lbl, val, cap in cards:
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

    st.markdown('<div style="font-size:14px; font-weight:600; color:#CBD5E1; margin-bottom:10px;">Availability</div>', unsafe_allow_html=True)
    av_map_cnt = {"Available": ov["available"], "Busy": ov["busy"], "On Leave": ov["on_leave"]}
    strip_cols = st.columns(3)
    for idx, av_name in enumerate(AVAILABILITY_STRIP_STATUSES):
        top_c = AVAIL_HEX.get(av_name, "#6B7280")
        cnt = int(av_map_cnt.get(av_name, 0))
        with strip_cols[idx]:
            st.markdown(
                f"""
                <div style="background:#1A1D27; border:1px solid #2A2E3B; border-top:3px solid {top_c}; border-radius:12px; padding:12px 14px; margin-bottom:6px;">
                    <div style="font-size:12.5px; color:#94A3B8; font-weight:500;">{av_name}</div>
                    <div style="font-size:20px; font-weight:700; color:#F8FAFC; margin-top:2px;">{cnt:,}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(f"Filter {av_name}", key=f"av_tile_{av_name}", use_container_width=True):
                st.session_state["tech_filters"] = {
                    "q": "",
                    "specialization": "All",
                    "availability": av_name,
                    "experience": "Any",
                }
                st.session_state["tech_page"] = 1
                st.session_state["tech_search_active"] = True
                st.rerun()

    st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)

    spec_opts = ["All"] + SPECIALIZATIONS
    av_all_opts = ["All"] + AVAILABILITY_STRIP_STATUSES

    st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
    with st.form("tech_search_form", clear_on_submit=False):
        q_val = st.text_input(
            "🔍 Search technicians",
            value=filters.get("q", ""),
            placeholder="Search by name, phone or technician ID",
            help="Search by technician name, mobile number, or numeric Technician ID.",
        )
        st.caption("Tip: type an ID like 100 to open that technician directly.")

        f1, f2, f3 = st.columns([1.4, 1.2, 1.2])
        sp_idx = spec_opts.index(filters.get("specialization")) if filters.get("specialization") in spec_opts else 0
        sel_spec = f1.selectbox("Specialization", spec_opts, index=sp_idx, help="Filter by technical specialization.")

        av_idx = av_all_opts.index(filters.get("availability")) if filters.get("availability") in av_all_opts else 0
        sel_av = f2.selectbox("Availability", av_all_opts, index=av_idx, help="Filter by availability status.")

        exp_idx = EXPERIENCE_BUCKETS.index(filters.get("experience")) if filters.get("experience") in EXPERIENCE_BUCKETS else 0
        sel_exp = f3.selectbox("Experience", EXPERIENCE_BUCKETS, index=exp_idx, help="Filter by years of experience.")

        b1, b2, b3 = st.columns([1.1, 1.5, 0.8])
        do_search = b1.form_submit_button("Search", type="primary")
        show_all_lbl = "Show my profile" if role.lower() == "technician" else "Show all technicians"
        do_all = b2.form_submit_button(show_all_lbl)
        do_clear = b3.form_submit_button("Clear")

    st.markdown("</div>", unsafe_allow_html=True)

    if do_clear:
        st.cache_data.clear()
        _reset_filters()
        st.rerun()

    if do_all:
        st.session_state["tech_filters"] = {
            "q": "",
            "specialization": "All",
            "availability": "All",
            "experience": "Any",
        }
        st.session_state["tech_page"] = 1
        st.session_state["tech_search_active"] = True
        st.rerun()

    if do_search:
        cand = {
            "q": (q_val or "").strip(),
            "specialization": sel_spec,
            "availability": sel_av,
            "experience": sel_exp,
        }
        has_filter = bool(
            cand["q"]
            or sel_spec != "All"
            or sel_av != "All"
            or sel_exp != "Any"
        )
        if not has_filter:
            st.info("Enter a search term or filter, or click 'Show all technicians'.")
        else:
            single_tid = _check_single_tech_match(cand, role, uid)
            if single_tid is not None:
                st.session_state["selected_technician_id"] = single_tid
                st.rerun()

            st.session_state["tech_filters"] = cand
            st.session_state["tech_page"] = 1
            st.session_state["tech_search_active"] = True
            st.rerun()

    filters = st.session_state["tech_filters"]
    search_active = bool(st.session_state.get("tech_search_active", False))

    if not search_active:
        st.markdown('<div style="font-size:17px; font-weight:600; color:#F8FAFC; margin-bottom:12px;">Browse by specialization</div>', unsafe_allow_html=True)
        spec_tiles_map = ov.get("spec_tiles", {})

        for start_i in range(0, len(SPECIALIZATIONS), 5):
            chunk = SPECIALIZATIONS[start_i : start_i + 5]
            t_cols = st.columns(len(chunk))
            for idx, sp_name in enumerate(chunk):
                ic = SPECIALIZATION_ICONS.get(sp_name, "🧑‍🔧")
                info_s = spec_tiles_map.get(sp_name, {"total": 0, "avail": 0})
                with t_cols[idx]:
                    st.markdown(
                        f"""
                        <div class="saas-card" style="margin-bottom:8px; padding:14px 14px;">
                            <div style="font-size:20px;">{ic}</div>
                            <div style="font-size:13.5px; font-weight:600; color:#F8FAFC; margin-top:6px;">{sp_name}</div>
                            <div style="font-size:12px; color:#CBD5E1; margin-top:4px;">{int(info_s["total"]):,} technicians</div>
                            <div style="font-size:11.5px; color:#4ADE80; margin-top:2px;">{int(info_s["avail"]):,} available</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(f"View {sp_name}", key=f"spec_tile_{sp_name}", use_container_width=True):
                        st.session_state["tech_filters"] = {
                            "q": "",
                            "specialization": sp_name,
                            "availability": "All",
                            "experience": "Any",
                        }
                        st.session_state["tech_page"] = 1
                        st.session_state["tech_search_active"] = True
                        st.rerun()

        st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)

        ch_l, ch_r = st.columns([0.60, 0.40])

        with ch_l:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Technicians by Specialization</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Horizontal breakdown stacked by availability status</div>
                """,
                unsafe_allow_html=True,
            )
            st_df = ov.get("stacked_df")
            if st_df is not None and not st_df.empty:
                plot_st = st_df.sort_values("_total", ascending=True)
                fig_st = go.Figure()
                for av_k in AVAILABILITY_STRIP_STATUSES:
                    if av_k in plot_st.columns:
                        fig_st.add_trace(
                            go.Bar(
                                x=plot_st[av_k],
                                y=plot_st["Specialization"],
                                name=av_k,
                                orientation="h",
                                marker_color=AVAIL_HEX.get(av_k, "#6B7280"),
                                hovertemplate=f"<b>%{{y}}</b> · {av_k}: %{{x:,}}<extra></extra>",
                            )
                        )
                fig_st.update_layout(
                    barmode="stack",
                    height=275,
                    margin=dict(t=8, b=28, l=8, r=16),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(title=None, tickformat=",d", gridcolor="rgba(42,46,59,0.5)", tickfont=dict(color="#94A3B8")),
                    yaxis=dict(title=None, tickfont=dict(color="#E2E8F0")),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, font=dict(color="#CBD5E1", size=11)),
                )
                st.plotly_chart(fig_st, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No specialization distribution available.")
            st.markdown("</div>", unsafe_allow_html=True)

        with ch_r:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Current Workload</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Active repair jobs by specialization</div>
                """,
                unsafe_allow_html=True,
            )
            w_df = ov.get("workload_df")
            if w_df is not None and not w_df.empty and int(w_df["ActiveJobs"].sum()) > 0:
                tot_w = int(w_df["ActiveJobs"].sum())
                lbls = [
                    f"{r['Specialization']} · {int(r['ActiveJobs']):,} ({int(r['ActiveJobs']) / tot_w * 100:.0f}%)"
                    for _, r in w_df.iterrows()
                ]
                fig_w = go.Figure(
                    data=[
                        go.Pie(
                            labels=lbls,
                            values=w_df["ActiveJobs"],
                            hole=0.65,
                            textinfo="none",
                            marker=dict(line=dict(color="#1A1D27", width=2)),
                            hovertemplate="<b>%{label}</b><extra></extra>",
                        )
                    ]
                )
                fig_w.update_layout(
                    height=275,
                    margin=dict(t=8, b=54, l=8, r=8),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    showlegend=True,
                    legend=dict(orientation="h", yanchor="top", y=-0.06, xanchor="center", x=0.5, font=dict(size=10.5, color="#CBD5E1")),
                    annotations=[
                        dict(
                            text=f"<b>{tot_w:,}</b><br><span style='font-size:11px;color:#94A3B8;'>Active</span>",
                            x=0.5,
                            y=0.5,
                            font=dict(size=18, color="#F8FAFC"),
                            showarrow=False,
                        )
                    ],
                )
                st.plotly_chart(fig_w, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No active repair jobs to display.")
            st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            '<div class="saas-card" style="color:#94A3B8; font-size:13.5px;">Search above or pick a specialization to see technicians.</div>',
            unsafe_allow_html=True,
        )
        return

    sort_opts = ["Name A–Z", "Most experienced", "Fewest active jobs", "Newest joined"]
    top_l, top_r = st.columns([3.2, 1.0], vertical_alignment="center")
    with top_r:
        chosen_sort = st.selectbox(
            "Sort by",
            sort_opts,
            index=sort_opts.index(st.session_state["tech_sort"]) if st.session_state["tech_sort"] in sort_opts else 0,
            key="tech_sort_sel",
        )
        if chosen_sort != st.session_state["tech_sort"]:
            st.session_state["tech_sort"] = chosen_sort
            st.session_state["tech_page"] = 1
            st.rerun()

    page = int(st.session_state.get("tech_page", 1))
    page_size = int(st.session_state.get("tech_page_size", 15))

    try:
        with st.spinner("Loading technicians..."):
            t_rows, total_matched = _query_techs_page(
                filters, st.session_state["tech_sort"], page, page_size, role, uid
            )
    except Exception as exc:
        st.error(f"Could not query technicians: {exc}")
        return

    with top_l:
        if total_matched > 0:
            s_i = (page - 1) * page_size + 1
            e_i = min(page * page_size, total_matched)
            st.markdown(f"**Showing {s_i}–{e_i} of {total_matched} technicians**")
        else:
            st.markdown("**Showing 0 technicians**")

    chips = []
    if filters.get("q"):
        chips.append(("q", f"Search: {filters['q']}"))
    if filters.get("specialization") and filters["specialization"] != "All":
        chips.append(("specialization", f"Specialization: {filters['specialization']}"))
    if filters.get("availability") and filters["availability"] != "All":
        chips.append(("availability", f"Availability: {filters['availability']}"))
    if filters.get("experience") and filters["experience"] != "Any":
        chips.append(("experience", f"Experience: {filters['experience']}"))

    b_c, ch_c = st.columns([1.1, 4.9], vertical_alignment="center")
    if b_c.button("← Back to overview", key="tech_back_ov"):
        _reset_filters()
        st.rerun()

    if chips:
        c_cols = ch_c.columns(len(chips))
        for idx, (k_name, k_lbl) in enumerate(chips):
            if c_cols[idx].button(f"{k_lbl} ✕", key=f"tech_chip_{k_name}"):
                st.session_state["tech_filters"][k_name] = "Any" if k_name == "experience" else ("" if k_name == "q" else "All")
                st.session_state["tech_page"] = 1
                st.rerun()

    if total_matched == 0 or t_rows.empty:
        st.markdown('<div class="saas-card" style="margin-top:12px;">', unsafe_allow_html=True)
        st.markdown("**No technicians match your search**")
        if filters.get("q", "").isdigit():
            st.caption("Tip: check the ID in the results table by clicking 'Show all technicians'—your table IDs may start at a different number.")
        if st.button("Clear filters", key="tech_empty_clear"):
            st.cache_data.clear()
            _reset_filters()
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        return

    disp = []
    t_ids_page = []
    for _, r in t_rows.iterrows():
        tid = int(r["TechnicianID"])
        t_ids_page.append(tid)
        exp_v = r.get("ExperienceYears")
        exp_lbl = f"{int(exp_v)} yrs" if pd.notna(exp_v) else "—"
        disp.append(
            {
                "ID": f"#{tid}",
                "Technician": clean_display_name(str(r.get("FullName") or "")),
                "Specialization": str(r.get("Specialization") or "—"),
                "Experience": exp_lbl,
                "Availability": _avail_badge_str(str(r.get("AvailabilityStatus") or "Available")),
                "Active Jobs": int(r.get("ActiveJobsCount") or 0),
                "Completed Jobs": int(r.get("CompletedJobsCount") or 0),
                "Joined": format_date_dd_mmm_yyyy(r.get("CreatedAt")),
            }
        )

    df_tbl = pd.DataFrame(disp)
    tbl_h = min(980, 42 + len(df_tbl) * 36)

    ev = st.dataframe(
        df_tbl,
        use_container_width=True,
        hide_index=True,
        height=tbl_h,
        on_select="rerun",
        selection_mode="single-row",
        key="tech_results_table",
        column_config={
            "ID": st.column_config.TextColumn("ID", width="small"),
            "Technician": st.column_config.TextColumn("Technician", width="medium"),
            "Specialization": st.column_config.TextColumn("Specialization", width="medium"),
            "Experience": st.column_config.TextColumn("Experience", width="small"),
            "Availability": st.column_config.TextColumn("Availability", width="small"),
            "Active Jobs": st.column_config.NumberColumn("Active Jobs", format="%d"),
            "Completed Jobs": st.column_config.NumberColumn("Completed Jobs", format="%d"),
            "Joined": st.column_config.TextColumn("Joined", width="small"),
        },
    )

    sel_r = ev.selection.rows if ev and ev.selection else []
    if sel_r:
        pos = sel_r[0]
        if 0 <= pos < len(t_ids_page):
            st.session_state["selected_technician_id"] = t_ids_page[pos]
            st.rerun()

    total_pages = max(1, (total_matched + page_size - 1) // page_size)
    p1, p2, p3, p4 = st.columns([1.0, 1.6, 1.0, 1.4], vertical_alignment="center")

    if p1.button("Previous", disabled=(page <= 1), use_container_width=True, key="tech_pg_prev"):
        st.session_state["tech_page"] = page - 1
        st.rerun()

    p2.markdown(f"<div style='text-align:center; color:#CBD5E1;'>Page {page} of {total_pages}</div>", unsafe_allow_html=True)

    if p3.button("Next", disabled=(page >= total_pages), use_container_width=True, key="tech_pg_next"):
        st.session_state["tech_page"] = page + 1
        st.rerun()

    sz_list = [10, 15, 25]
    new_sz = p4.selectbox(
        "Rows per page",
        sz_list,
        index=sz_list.index(page_size) if page_size in sz_list else 1,
        label_visibility="collapsed",
        key="tech_pg_sz_sel",
    )
    if new_sz != page_size:
        st.session_state["tech_page_size"] = new_sz
        st.session_state["tech_page"] = 1
        st.rerun()


if __name__ == "__main__":
    render()