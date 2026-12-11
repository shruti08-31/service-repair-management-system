from datetime import date, timedelta
import io
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.queries import (
    check_db_connection,
    get_customers,
    get_product_owner_detail,
    get_product_parts_and_invoices,
    get_product_repair_history,
    get_products,
)
from logic.services import register_product
from utils.product_ui import (
    CATEGORY_ICONS,
    badge,
    format_date_dd_mmm_yyyy,
    format_inr,
    format_phone,
    inject_css,
    render_sidebar,
    warranty_badge,
)

st.set_page_config(
    page_title="RepairDesk | Products",
    page_icon="🛠️",
    layout="wide",
)

CATEGORIES = [
    "Air Conditioner",
    "Refrigerator",
    "Washing Machine",
    "Television",
    "Microwave",
    "Laptop",
    "Mobile Phone",
    "Other",
]

BRANDS_BY_CATEGORY = {
    "Air Conditioner": ["Daikin", "Voltas", "LG", "Blue Star", "Samsung", "Hitachi", "Other"],
    "Refrigerator": ["LG", "Samsung", "Whirlpool", "Godrej", "Haier", "Bosch", "Other"],
    "Washing Machine": ["LG", "Samsung", "IFB", "Bosch", "Whirlpool", "Other"],
    "Television": ["Samsung", "LG", "Sony", "TCL", "Xiaomi", "OnePlus", "Other"],
    "Microwave": ["IFB", "LG", "Samsung", "Panasonic", "Morphy Richards", "Other"],
    "Laptop": ["HP", "Dell", "Lenovo", "Apple", "Asus", "Acer", "Other"],
    "Mobile Phone": ["Apple", "Samsung", "OnePlus", "Xiaomi", "Vivo", "Realme", "Other"],
    "Other": ["Generic", "Philips", "Bajaj", "Crompton", "Other"],
}

PLOTLY_CFG = {"displayModeBar": False}


def _get_db_conn():
    """Resolves the active SQL Server pyodbc connection from your project modules."""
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


def _role_filter_sql(role: str, uid) -> tuple[str, list]:
    """Builds parameterized role-scoping predicate for Products (aliased as p)."""
    r = role.lower()
    if r == "customer" and uid is not None:
        return " AND p.CustomerID = ? ", [uid]
    if r == "technician" and uid is not None:
        return (
            " AND EXISTS (SELECT 1 FROM RepairJobs rj JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID "
            "WHERE sr.ProductID = p.ProductID AND rj.TechnicianID = ?) ",
            [uid],
        )
    return "", []


def _can_register(role: str) -> bool:
    return role.lower() in ("admin", "staff", "manager", "operator", "customer")


def _can_view_contact(role: str) -> bool:
    return role.lower() in ("admin", "staff", "manager", "customer")


def _fallback_products_df(role: str, uid) -> pd.DataFrame:
    """Fallback using existing get_products() if direct pyodbc connection isn't exposed."""
    df = get_products("", "All", "All")
    if df is None or df.empty:
        return pd.DataFrame()
    r = role.lower()
    if r == "customer" and uid is not None and "CustomerID" in df.columns:
        df = df[df["CustomerID"] == uid]
    return df.copy()


@st.cache_data(ttl=60, show_spinner=False)
def _load_summary_and_charts(role: str, uid) -> dict:
    """Loads aggregate counts and chart datasets with role filtering."""
    conn = _get_db_conn()
    today = date.today()
    in_30 = today + timedelta(days=30)

    if conn is None:
        df = _fallback_products_df(role, uid)
        if df.empty:
            return {
                "total": 0,
                "active": 0,
                "expiring_30": 0,
                "expired": 0,
                "by_cat": pd.DataFrame(columns=["DeviceCategory", "Count"]),
            }
        exp_col = pd.to_datetime(df.get("WarrantyExpiryDate"), errors="coerce").dt.date
        active_cnt = int((exp_col > today).sum())
        exp30_cnt = int(((exp_col >= today) & (exp_col <= in_30)).sum())
        expired_cnt = int((exp_col < today).sum())
        cat_series = df.get("DeviceCategory", pd.Series(dtype=str)).fillna("Other").replace("", "Other")
        by_cat = cat_series.value_counts().reset_index()
        by_cat.columns = ["DeviceCategory", "Count"]
        return {
            "total": int(len(df)),
            "active": active_cnt,
            "expiring_30": exp30_cnt,
            "expired": expired_cnt,
            "by_cat": by_cat,
        }

    role_sql, role_params = _role_filter_sql(role, uid)
    sql_summary = f"""
        SELECT
            COUNT(*) AS TotalCount,
            SUM(CASE WHEN p.WarrantyExpiryDate > ? THEN 1 ELSE 0 END) AS ActiveCount,
            SUM(CASE WHEN p.WarrantyExpiryDate >= ? AND p.WarrantyExpiryDate <= ? THEN 1 ELSE 0 END) AS Expiring30Count,
            SUM(CASE WHEN p.WarrantyExpiryDate < ? THEN 1 ELSE 0 END) AS ExpiredCount
        FROM Products p
        WHERE 1=1 {role_sql}
    """
    params = [today, today, in_30, today] + role_params

    sql_cat = f"""
        SELECT COALESCE(NULLIF(LTRIM(RTRIM(p.DeviceCategory)), ''), 'Other') AS DeviceCategory,
               COUNT(*) AS [Count]
        FROM Products p
        WHERE 1=1 {role_sql}
        GROUP BY COALESCE(NULLIF(LTRIM(RTRIM(p.DeviceCategory)), ''), 'Other')
        ORDER BY [Count] DESC
    """

    with conn:
        cur = conn.cursor()
        cur.execute(sql_summary, params)
        row = cur.fetchone()
        cur.execute(sql_cat, role_params)
        cat_rows = cur.fetchall()

    by_cat = pd.DataFrame(
        [(str(r[0]), int(r[1] or 0)) for r in cat_rows],
        columns=["DeviceCategory", "Count"],
    )
    return {
        "total": int(row[0] or 0) if row else 0,
        "active": int(row[1] or 0) if row else 0,
        "expiring_30": int(row[2] or 0) if row else 0,
        "expired": int(row[3] or 0) if row else 0,
        "by_cat": by_cat,
    }


@st.cache_data(ttl=60, show_spinner=False)
def _load_brand_options(category: str, role: str, uid) -> list[str]:
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_products_df(role, uid)
        if df.empty or "BrandName" not in df.columns:
            return []
        if category and category != "All categories" and "DeviceCategory" in df.columns:
            df = df[df["DeviceCategory"] == category]
        return sorted([str(x).strip() for x in df["BrandName"].dropna().unique() if str(x).strip()])

    role_sql, role_params = _role_filter_sql(role, uid)
    where = f" WHERE 1=1 {role_sql} "
    params = list(role_params)
    if category and category != "All categories":
        where += " AND p.DeviceCategory = ? "
        params.append(category)
    sql = f"SELECT DISTINCT p.BrandName FROM Products p {where} AND p.BrandName IS NOT NULL ORDER BY p.BrandName"
    with conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return [str(r[0]).strip() for r in cur.fetchall() if r[0] and str(r[0]).strip()]


@st.cache_data(ttl=60, show_spinner=False)
def _load_city_options(role: str, uid) -> list[str]:
    conn = _get_db_conn()
    if conn is None:
        return []
    role_sql, role_params = _role_filter_sql(role, uid)
    sql = f"""
        SELECT DISTINCT c.City
        FROM Products p
        LEFT JOIN Customers c ON p.CustomerID = c.CustomerID
        WHERE 1=1 {role_sql} AND c.City IS NOT NULL AND LTRIM(RTRIM(c.City)) <> ''
        ORDER BY c.City
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, role_params)
        return [str(r[0]).strip() for r in cur.fetchall() if r[0]]


def _build_search_where(filters: dict, role: str, uid) -> tuple[str, list]:
    role_sql, params = _role_filter_sql(role, uid)
    clause = f" WHERE 1=1 {role_sql} "
    today = date.today()
    in_30 = today + timedelta(days=30)

    q = (filters.get("q") or "").strip()
    if q:
        like_val = f"%{q}%"
        clause += (
            " AND (p.SerialNumber LIKE ? OR p.ModelName LIKE ? OR p.BrandName LIKE ? "
            "OR c.FullName LIKE ? OR c.PhoneNumber LIKE ?) "
        )
        params.extend([like_val, like_val, like_val, like_val, like_val])

    cat = filters.get("category")
    if cat and cat != "All categories":
        clause += " AND p.DeviceCategory = ? "
        params.append(cat)

    brand = filters.get("brand")
    if brand and brand != "All brands":
        clause += " AND p.BrandName = ? "
        params.append(brand)

    w_status = filters.get("warranty")
    if w_status == "Active":
        clause += " AND p.WarrantyExpiryDate > ? "
        params.append(today)
    elif w_status == "Expiring in 30 days":
        clause += " AND p.WarrantyExpiryDate >= ? AND p.WarrantyExpiryDate <= ? "
        params.extend([today, in_30])
    elif w_status == "Expired":
        clause += " AND p.WarrantyExpiryDate < ? "
        params.append(today)

    city = filters.get("city")
    if city and city != "All cities":
        clause += " AND c.City = ? "
        params.append(city)

    p_range = filters.get("purchase_range")
    if isinstance(p_range, (tuple, list)) and len(p_range) == 2 and p_range[0] and p_range[1]:
        clause += " AND p.PurchaseDate >= ? AND p.PurchaseDate <= ? "
        params.extend([p_range[0], p_range[1]])

    return clause, params


def _order_by_sql(sort_option: str) -> str:
    mapping = {
        "Newest purchase": "p.PurchaseDate DESC, p.ProductID DESC",
        "Oldest purchase": "p.PurchaseDate ASC, p.ProductID ASC",
        "Warranty expiring soon": "CASE WHEN p.WarrantyExpiryDate IS NULL THEN 1 ELSE 0 END, p.WarrantyExpiryDate ASC",
        "Brand A–Z": "p.BrandName ASC, p.ModelName ASC",
    }
    return mapping.get(sort_option, "p.PurchaseDate DESC, p.ProductID DESC")


@st.cache_data(ttl=60, show_spinner=False)
def _query_products_page(filters: dict, sort_by: str, page: int, page_size: int, role: str, uid) -> tuple[pd.DataFrame, int]:
    """Queries a single page of filtered products using OFFSET / FETCH NEXT."""
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_products_df(role, uid)
        if df.empty:
            return pd.DataFrame(), 0
        cat = filters.get("category")
        if cat and cat != "All categories" and "DeviceCategory" in df.columns:
            df = df[df["DeviceCategory"] == cat]
        brand = filters.get("brand")
        if brand and brand != "All brands" and "BrandName" in df.columns:
            df = df[df["BrandName"] == brand]
        q = (filters.get("q") or "").strip().lower()
        if q:
            mask = pd.Series(False, index=df.index)
            for col in ("SerialNumber", "ModelName", "BrandName", "FullName", "PhoneNumber"):
                if col in df.columns:
                    mask = mask | df[col].fillna("").astype(str).str.lower().str.contains(q, regex=False)
            df = df[mask]
        total = int(len(df))
        offset = max(0, (page - 1) * page_size)
        return df.iloc[offset : offset + page_size].copy(), total

    where_sql, params = _build_search_where(filters, role, uid)
    order_sql = _order_by_sql(sort_by)
    offset = max(0, (page - 1) * page_size)

    count_sql = f"""
        SELECT COUNT(*)
        FROM Products p
        LEFT JOIN Customers c ON p.CustomerID = c.CustomerID
        {where_sql}
    """
    data_sql = f"""
        SELECT
            p.ProductID,
            p.BrandName,
            p.ModelName,
            p.DeviceCategory,
            p.SerialNumber,
            c.FullName AS OwnerName,
            c.City,
            p.PurchaseDate,
            p.WarrantyExpiryDate
        FROM Products p
        LEFT JOIN Customers c ON p.CustomerID = c.CustomerID
        {where_sql}
        ORDER BY {order_sql}
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """

    with conn:
        cur = conn.cursor()
        cur.execute(count_sql, params)
        total_rows = int(cur.fetchone()[0] or 0)
        cur.execute(data_sql, params + [offset, page_size])
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()

    df = pd.DataFrame.from_records(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    return df, total_rows


@st.cache_data(ttl=60, show_spinner=False)
def _query_all_filtered_for_export(filters: dict, sort_by: str, role: str, uid) -> pd.DataFrame:
    """Queries all filtered rows (all pages) for CSV export."""
    conn = _get_db_conn()
    if conn is None:
        df, _ = _query_products_page(filters, sort_by, 1, 100000, role, uid)
        return df
    where_sql, params = _build_search_where(filters, role, uid)
    order_sql = _order_by_sql(sort_by)
    sql = f"""
        SELECT
            p.ProductID,
            p.BrandName,
            p.ModelName,
            p.DeviceCategory,
            p.SerialNumber,
            c.FullName AS OwnerName,
            c.City,
            p.PurchaseDate,
            p.WarrantyExpiryDate
        FROM Products p
        LEFT JOIN Customers c ON p.CustomerID = c.CustomerID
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
def _find_exact_serial(serial_text: str, role: str, uid) -> int | None:
    """Checks for an exact serial number match to jump straight to product detail."""
    s = (serial_text or "").strip()
    if not s:
        return None
    conn = _get_db_conn()
    if conn is None:
        return None
    role_sql, params = _role_filter_sql(role, uid)
    sql = f"SELECT p.ProductID FROM Products p WHERE UPPER(LTRIM(RTRIM(p.SerialNumber))) = UPPER(?) {role_sql}"
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [s] + params)
        matches = [int(r[0]) for r in cur.fetchall()]
    return matches[0] if len(matches) == 1 else None


@st.cache_data(ttl=60, show_spinner=False)
def _load_single_product(product_id: int, role: str, uid) -> dict | None:
    conn = _get_db_conn()
    if conn is None:
        df = _fallback_products_df(role, uid)
        if df.empty or "ProductID" not in df.columns:
            return None
        match = df[df["ProductID"] == int(product_id)]
        return match.iloc[0].to_dict() if not match.empty else None
    role_sql, params = _role_filter_sql(role, uid)
    sql = f"""
        SELECT
            p.ProductID,
            p.CustomerID,
            p.BrandName,
            p.ModelName,
            p.DeviceCategory,
            p.SerialNumber,
            p.PurchaseDate,
            p.WarrantyExpiryDate
        FROM Products p
        WHERE p.ProductID = ? {role_sql}
    """
    with conn:
        cur = conn.cursor()
        cur.execute(sql, [int(product_id)] + params)
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


@st.cache_data(ttl=60, show_spinner=False)
def _load_product_stats(product_id: int) -> dict:
    """Computes stat card values for a single product using existing related tables."""
    conn = _get_db_conn()
    stats = {"requests": 0, "completed_jobs": 0, "parts_used": 0, "total_billed": 0.0}
    if conn is None:
        return stats
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM ServiceRequests WHERE ProductID = ?", [int(product_id)])
        stats["requests"] = int(cur.fetchone()[0] or 0)

        try:
            cur.execute(
                """
                SELECT COUNT(*)
                FROM RepairJobs rj
                JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
                WHERE sr.ProductID = ? AND LOWER(COALESCE(rj.JobStatus, rj.Status, '')) = 'completed'
                """,
                [int(product_id)],
            )
            stats["completed_jobs"] = int(cur.fetchone()[0] or 0)
        except Exception:
            stats["completed_jobs"] = 0

        try:
            cur.execute(
                """
                SELECT COALESCE(SUM(rp.QuantityUsed), 0)
                FROM RepairParts rp
                JOIN RepairJobs rj ON rp.JobID = rj.JobID
                JOIN ServiceRequests sr ON rj.RequestID = sr.RequestID
                WHERE sr.ProductID = ?
                """,
                [int(product_id)],
            )
            stats["parts_used"] = int(cur.fetchone()[0] or 0)
        except Exception:
            stats["parts_used"] = 0

        try:
            cur.execute(
                """
                SELECT COALESCE(SUM(i.TotalAmount), 0)
                FROM Invoices i
                JOIN ServiceRequests sr ON i.RequestID = sr.RequestID
                WHERE sr.ProductID = ?
                """,
                [int(product_id)],
            )
            stats["total_billed"] = float(cur.fetchone()[0] or 0.0)
        except Exception:
            stats["total_billed"] = 0.0

    return stats


def _serial_exists(serial_no: str) -> bool:
    conn = _get_db_conn()
    if conn is None:
        return False
    with conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM Products WHERE UPPER(LTRIM(RTRIM(SerialNumber))) = UPPER(?)", [serial_no.strip()])
        return int(cur.fetchone()[0] or 0) > 0


def _reset_filters() -> None:
    st.session_state["prod_filters"] = {
        "q": "",
        "category": "All categories",
        "brand": "All brands",
        "warranty": "All",
        "city": "All cities",
        "purchase_range": None,
    }
    st.session_state["prod_page"] = 1
    st.session_state["product_search_active"] = False
    st.session_state["selected_product_id"] = None


@st.dialog("Register product")
def _open_register_dialog(role: str, uid) -> None:
    if not _can_register(role):
        st.error("Your current role does not have permission to register products.")
        return

    try:
        cust_df = get_customers("")
    except Exception as exc:
        st.error(f"Could not load customers: {exc}")
        return

    if role.lower() == "customer" and uid is not None and not cust_df.empty:
        if "CustomerID" in cust_df.columns:
            cust_df = cust_df[cust_df["CustomerID"] == uid]

    if cust_df is None or cust_df.empty:
        st.warning("Add a customer first before registering products.")
        return

    cust_labels = []
    cust_id_map = {}
    for _, r in cust_df.iterrows():
        cid = int(r["CustomerID"])
        name = str(r.get("FullName") or "Customer")
        phone = format_phone(r.get("PhoneNumber"))
        city = str(r.get("City") or "—")
        lbl = f"{name} · {phone} · {city}"
        cust_labels.append(lbl)
        cust_id_map[lbl] = cid

    st.markdown("**Owner**")
    chosen_cust = st.selectbox("Customer *", cust_labels, key="reg_cust_select")

    st.markdown("**Device**")
    d1, d2 = st.columns(2)
    dev_cat = d1.selectbox("Category *", CATEGORIES, key="reg_cat_select")
    brand_choices = BRANDS_BY_CATEGORY.get(dev_cat, ["Other"])
    brand = d2.selectbox("Brand *", brand_choices, key="reg_brand_select")
    model = st.text_input("Model name *", placeholder="e.g., Split Inverter 1.5T", key="reg_model_input")

    st.markdown("**Purchase**")
    serial = st.text_input("Serial number *", placeholder="Unique serial number", key="reg_serial_input")
    p1, p2 = st.columns(2)
    purch_dt = p1.date_input("Purchase date *", value=date.today(), max_value=date.today(), key="reg_purch_date")
    months = p2.selectbox("Warranty period", [12, 24, 36], format_func=lambda m: f"{m} months", key="reg_warranty_months")

    auto_expiry = purch_dt + timedelta(days=int(months) * 30)
    manual_override = st.checkbox("Set manually", value=False, key="reg_manual_exp")
    if manual_override:
        warr_dt = st.date_input("Warranty expiry date", value=auto_expiry, key="reg_exp_manual")
    else:
        st.text_input("Warranty expiry date (auto-calculated)", value=format_date_dd_mmm_yyyy(auto_expiry), disabled=True)
        warr_dt = auto_expiry

    err_box = st.empty()
    b_col1, b_col2 = st.columns(2)
    save_clicked = b_col1.button("Save product", type="primary", use_container_width=True)
    cancel_clicked = b_col2.button("Cancel", use_container_width=True)

    if cancel_clicked:
        st.rerun()

    if save_clicked:
        errors = []
        if not model.strip():
            errors.append("Model name is required.")
        if not serial.strip():
            errors.append("Serial number is required.")
        elif _serial_exists(serial.strip()):
            errors.append("A product with this serial number already exists.")
        if warr_dt < purch_dt:
            errors.append("Warranty expiry date cannot be before purchase date.")

        if errors:
            err_box.error(" ".join(errors))
            return

        try:
            with st.spinner("Saving product..."):
                new_pid = register_product(
                    cust_id_map[chosen_cust],
                    dev_cat,
                    brand,
                    model.strip(),
                    serial.strip(),
                    purch_dt,
                    warr_dt,
                )
            st.cache_data.clear()
            st.toast("Product registered")
            if new_pid:
                st.session_state["selected_product_id"] = int(new_pid)
            st.rerun()
        except Exception as exc:
            err_box.error(f"Could not register product: {exc}")


def _render_detail_view(product_id: int, role: str, uid) -> None:
    top_l, _ = st.columns([3, 1], vertical_alignment="center")
    with top_l:
        if st.button("← Back to results", key="detail_back_btn"):
            st.session_state["selected_product_id"] = None
            st.rerun()

    try:
        with st.spinner("Loading product details..."):
            prod = _load_single_product(product_id, role, uid)
    except Exception as exc:
        st.error(f"Could not load product details: {exc}")
        return

    if not prod:
        st.warning("Product not found or not accessible under your current role.")
        return

    title_str = f"{prod.get('BrandName') or '—'} {prod.get('ModelName') or ''}".strip()
    cat_name = prod.get("DeviceCategory") or "Other"
    cat_icon = CATEGORY_ICONS.get(cat_name, "📦")
    w_text, w_tone, _ = warranty_badge(prod.get("WarrantyExpiryDate"))

    st.markdown(
        f'<div style="font-size:12.5px; color:#94A3B8; margin:6px 0 14px 0;">Products / <span style="color:#F8FAFC;">{title_str}</span></div>',
        unsafe_allow_html=True,
    )

    h_col1, h_col2 = st.columns([3.5, 1.2], vertical_alignment="center")
    with h_col1:
        st.markdown(
            f"""
            <div class="saas-card section-gap">
                <div style="display:flex; align-items:center; gap:14px; flex-wrap:wrap;">
                    <div class="kpi-icon" style="background:rgba(79,140,255,0.16); border:1px solid rgba(79,140,255,0.35);">
                        {cat_icon}
                    </div>
                    <div>
                        <div style="font-size:22px; font-weight:700; color:#F8FAFC;">{title_str}</div>
                        <div style="display:flex; gap:8px; margin-top:8px; flex-wrap:wrap; align-items:center;">
                            {badge(cat_name, "neutral")}
                            {badge(f"SN: {prod.get('SerialNumber') or '—'}", "muted")}
                            {badge(w_text, w_tone)}
                        </div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h_col2:
        if st.button("+ New Service Request", type="primary", use_container_width=True, key="detail_new_sr_btn"):
            st.session_state["prefill_product_id"] = int(product_id)
            st.session_state["active_page"] = "Service Requests"
            st.rerun()

    p_dt_raw = prod.get("PurchaseDate")
    e_dt_raw = prod.get("WarrantyExpiryDate")
    p_str = format_date_dd_mmm_yyyy(p_dt_raw)
    e_str = format_date_dd_mmm_yyyy(e_dt_raw)

    pct_filled = 0
    bar_color = "#4F8CFF"
    status_line = "Warranty status unavailable"
    try:
        p_d = p_dt_raw.date() if hasattr(p_dt_raw, "date") else date.fromisoformat(str(p_dt_raw)[:10])
        e_d = e_dt_raw.date() if hasattr(e_dt_raw, "date") else date.fromisoformat(str(e_dt_raw)[:10])
        total_span = max((e_d - p_d).days, 1)
        elapsed = (date.today() - p_d).days
        pct_filled = max(0, min(100, int((elapsed / total_span) * 100)))
        if date.today() > e_d:
            bar_color = "#EF4444"
            status_line = f'<span style="color:#F87171; font-weight:600;">Warranty expired {(date.today() - e_d).days} days ago</span>'
        else:
            rem = (e_d - date.today()).days
            bar_color = "#F59E0B" if rem <= 30 else "#22C55E"
            status_line = f'<span style="color:#F8FAFC; font-weight:600;">{rem} days of warranty left</span>'
    except Exception:
        pass

    st.markdown(
        f"""
        <div class="saas-card section-gap">
            <div style="display:flex; justify-content:space-between; font-size:12.5px; color:#94A3B8;">
                <span>Purchased: {p_str}</span>
                <span>{status_line}</span>
                <span>Expires: {e_str}</span>
            </div>
            <div class="w-track">
                <div class="w-fill" style="width:{pct_filled}%; background:{bar_color};"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        stats = _load_product_stats(product_id)
    except Exception as exc:
        st.error(f"Could not load product statistics: {exc}")
        stats = {"requests": 0, "completed_jobs": 0, "parts_used": 0, "total_billed": 0.0}

    s1, s2, s3, s4 = st.columns(4)
    for col, lbl, val in [
        (s1, "Service Requests", f"{stats['requests']:,}"),
        (s2, "Repair Jobs Completed", f"{stats['completed_jobs']:,}"),
        (s3, "Spare Parts Used", f"{stats['parts_used']:,}"),
        (s4, "Total Billed", format_inr(stats["total_billed"])),
    ]:
        col.markdown(
            f'<div class="mini-stat section-gap"><div class="mini-stat-label">{lbl}</div><div class="mini-stat-val">{val}</div></div>',
            unsafe_allow_html=True,
        )

    tab_owner, tab_repairs, tab_invoices = st.tabs(
        ["Owner", "Service Requests & Repair Jobs", "Spare Parts & Invoices"]
    )

    with tab_owner:
        try:
            owner_df = get_product_owner_detail(product_id)
        except Exception as exc:
            st.error(f"Could not load owner details: {exc}")
            owner_df = pd.DataFrame()

        if owner_df is None or owner_df.empty:
            st.info("No owner details available for this product.")
        else:
            r = owner_df.iloc[0]
            allow_contact = _can_view_contact(role)
            gstin_val = str(r.get("GSTIN") or "").strip() if "GSTIN" in owner_df.columns else ""
            gstin_display = gstin_val if gstin_val else "Individual"
            phone_display = format_phone(r.get("PhoneNumber")) if (allow_contact and "PhoneNumber" in owner_df.columns) else "—"
            email_display = str(r.get("Email") or "—") if (allow_contact and "Email" in owner_df.columns) else "—"

            info_items = [
                ("Name", str(r.get("FullName") or "—")),
                ("Phone", phone_display),
                ("Email", email_display),
                ("City", str(r.get("City") or "—")),
                ("State", str(r.get("State") or "—")),
                ("Street Address", str(r.get("Address") or r.get("StreetAddress") or "—")),
                ("GSTIN / Type", gstin_display),
            ]
            st.markdown('<div class="saas-card">', unsafe_allow_html=True)
            for k, v in info_items:
                st.markdown(
                    f'<div style="display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid #2A2E3B;">'
                    f'<span style="color:#94A3B8; font-size:13px;">{k}</span>'
                    f'<span style="color:#F8FAFC; font-weight:500; font-size:13px;">{v if v else "—"}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            st.markdown("</div>", unsafe_allow_html=True)

    with tab_repairs:
        try:
            hist_df = get_product_repair_history(product_id)
        except Exception as exc:
            st.error(f"Could not load service requests & repair jobs: {exc}")
            hist_df = pd.DataFrame()

        if hist_df is None or hist_df.empty:
            st.info("No service requests for this product yet")
        else:
            out_rows = []
            for _, row in hist_df.iterrows():
                raw_status = str(row.get("JobStatus") or row.get("Status") or "Pending").strip()
                low_s = raw_status.lower()
                if "complet" in low_s:
                    st_label = "🟢 Completed"
                elif "prog" in low_s or "diagnos" in low_s or "repair" in low_s:
                    st_label = "🔵 In Progress"
                else:
                    st_label = "🟡 Pending"

                req_id = row.get("RequestID")
                req_id_fmt = f"#{int(req_id)}" if pd.notna(req_id) else "—"
                labour_val = row.get("LabourCharge") if "LabourCharge" in hist_df.columns else row.get("LaborCharge")
                out_rows.append(
                    {
                        "Request ID": req_id_fmt,
                        "Issue": str(row.get("IssueDescription") or row.get("Issue") or "—"),
                        "Raised On": format_date_dd_mmm_yyyy(row.get("RequestDate") or row.get("CreatedAt")),
                        "Technician": str(row.get("TechnicianName") or "—"),
                        "Status": st_label,
                        "Labour Charge": format_inr(labour_val),
                    }
                )
            st.dataframe(pd.DataFrame(out_rows), use_container_width=True, hide_index=True)

    with tab_invoices:
        try:
            inv_df = get_product_parts_and_invoices(product_id)
        except Exception as exc:
            st.error(f"Could not load spare parts & invoices: {exc}")
            inv_df = pd.DataFrame()

        if inv_df is None or inv_df.empty:
            st.info("No spare parts or invoices recorded for this product yet")
        else:
            out_inv = []
            for _, row in inv_df.iterrows():
                inv_num = row.get("InvoiceNumber") or row.get("InvoiceID")
                inv_str = f"INV-{inv_num}" if pd.notna(inv_num) and not str(inv_num).startswith("INV") else (str(inv_num) if inv_num else "—")
                part_name = str(row.get("PartName") or "").strip()
                qty_val = row.get("QuantityUsed") if "QuantityUsed" in inv_df.columns else row.get("Quantity")
                if part_name and pd.notna(qty_val):
                    parts_str = f"{part_name} × {int(qty_val)}"
                elif part_name:
                    parts_str = part_name
                else:
                    parts_str = "—"

                pay_raw = str(row.get("PaymentStatus") or row.get("Status") or "Unpaid").strip().lower()
                if "paid" in pay_raw and "un" not in pay_raw and "part" not in pay_raw:
                    pay_badge = "🟢 Paid"
                elif "part" in pay_raw:
                    pay_badge = "🟠 Partial"
                else:
                    pay_badge = "🔴 Unpaid"

                amt_val = row.get("TotalAmount") if "TotalAmount" in inv_df.columns else row.get("Amount")
                out_inv.append(
                    {
                        "Invoice No.": inv_str,
                        "Date": format_date_dd_mmm_yyyy(row.get("InvoiceDate") or row.get("CreatedAt")),
                        "Parts Used": parts_str,
                        "Amount": format_inr(amt_val),
                        "Payment Status": pay_badge,
                    }
                )
            st.dataframe(pd.DataFrame(out_inv), use_container_width=True, hide_index=True)


def render() -> None:
    inject_css()

    st.session_state.setdefault("product_search_active", False)
    st.session_state.setdefault("selected_product_id", None)
    st.session_state.setdefault("prod_page", 1)
    st.session_state.setdefault("prod_page_size", 15)
    st.session_state.setdefault("prod_sort", "Newest purchase")
    st.session_state.setdefault(
        "prod_filters",
        {
            "q": "",
            "category": "All categories",
            "brand": "All brands",
            "warranty": "All",
            "city": "All cities",
            "purchase_range": None,
        },
    )

    role, uid = _current_role_and_user()
    try:
        db_ok = bool(check_db_connection())
    except Exception:
        db_ok = _get_db_conn() is not None

    render_sidebar(active_page="Products", db_connected=db_ok)

    if st.session_state.get("selected_product_id") is not None:
        _render_detail_view(int(st.session_state["selected_product_id"]), role, uid)
        return

    filters = st.session_state["prod_filters"]
    search_active = bool(st.session_state.get("product_search_active", False))

    hdr_l, hdr_r = st.columns([2.6, 1.4], vertical_alignment="center")
    with hdr_l:
        st.markdown(
            """
            <div class="section-gap">
                <h1 style="font-size:28px; font-weight:600; color:#F8FAFC; margin:0; letter-spacing:-0.02em;">Products</h1>
                <p style="font-size:13.5px; color:#94A3B8; margin:4px 0 0 0;">Registered devices, warranty status and service history</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hdr_r:
        b_reg, b_exp = st.columns(2)
        if b_reg.button("+ Register Product", type="primary", use_container_width=True, disabled=not _can_register(role)):
            _open_register_dialog(role, uid)

        csv_bytes = b""
        if search_active:
            try:
                exp_df = _query_all_filtered_for_export(filters, st.session_state["prod_sort"], role, uid)
                if not exp_df.empty:
                    buf = io.StringIO()
                    exp_df.to_csv(buf, index=False)
                    csv_bytes = buf.getvalue().encode("utf-8")
            except Exception as exc:
                st.error(f"Could not prepare CSV export: {exc}")

        b_exp.download_button(
            "Export CSV",
            data=csv_bytes,
            file_name="products_filtered.csv",
            mime="text/csv",
            use_container_width=True,
            disabled=not search_active or len(csv_bytes) == 0,
        )

    try:
        with st.spinner("Loading product summary..."):
            summary = _load_summary_and_charts(role, uid)
    except Exception as exc:
        st.error(f"Could not load product summary: {exc}")
        summary = {"total": 0, "active": 0, "expiring_30": 0, "expired": 0, "by_cat": pd.DataFrame()}

    c1, c2, c3, c4 = st.columns(4)
    cards_spec = [
        (c1, "📦", "rgba(79,140,255,0.15)", "Registered Products", f"{summary['total']:,}"),
        (c2, "🛡️", "rgba(34,197,94,0.15)", "Under Warranty", f"{summary['active']:,}"),
        (c3, "⏳", "rgba(245,158,11,0.15)", "Expiring in 30 Days", f"{summary['expiring_30']:,}"),
        (c4, "⚠️", "rgba(239,68,68,0.15)", "Warranty Expired", f"{summary['expired']:,}"),
    ]
    for col, ic, bg, lbl, val in cards_spec:
        col.markdown(
            f"""
            <div class="kpi-card section-gap">
                <div class="kpi-icon" style="background:{bg};">{ic}</div>
                <div>
                    <div class="kpi-label">{lbl}</div>
                    <div class="kpi-value">{val}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    brand_opts = ["All brands"] + _load_brand_options(filters.get("category", "All categories"), role, uid)
    city_opts = ["All cities"] + _load_city_options(role, uid)

    st.markdown('<div class="saas-card section-gap">', unsafe_allow_html=True)
    with st.form("product_search_form", clear_on_submit=False):
        q_val = st.text_input(
            "🔍 Search products",
            value=filters.get("q", ""),
            placeholder="Search by serial number, model, customer name or phone",
            help="Search across serial number, model name, brand, customer name, and phone number.",
        )
        st.caption("Tip: paste a serial number to jump straight to one product.")

        f1, f2, f3, f4, f5 = st.columns([1.2, 1.2, 1.3, 1.1, 1.4])
        cat_idx = (["All categories"] + CATEGORIES).index(filters.get("category")) if filters.get("category") in (["All categories"] + CATEGORIES) else 0
        sel_cat = f1.selectbox("Category", ["All categories"] + CATEGORIES, index=cat_idx, help="Filter by device category.")

        brand_idx = brand_opts.index(filters.get("brand")) if filters.get("brand") in brand_opts else 0
        sel_brand = f2.selectbox("Brand", brand_opts, index=brand_idx, help="Filter by device brand.")

        w_choices = ["All", "Active", "Expiring in 30 days", "Expired"]
        w_idx = w_choices.index(filters.get("warranty")) if filters.get("warranty") in w_choices else 0
        sel_w = f3.selectbox("Warranty status", w_choices, index=w_idx, help="Filter by current warranty state.")

        city_idx = city_opts.index(filters.get("city")) if filters.get("city") in city_opts else 0
        sel_city = f4.selectbox("City", city_opts, index=city_idx, help="Filter by customer city.")

        sel_dates = f5.date_input(
            "Purchase date range",
            value=filters.get("purchase_range") or (),
            help="Filter by product purchase date range.",
        )

        act1, act2, act3 = st.columns([1.1, 1.3, 0.8])
        do_search = act1.form_submit_button("Search", type="primary")
        show_all_label = "Show my products" if role.lower() == "customer" else "Show all products"
        do_show_all = act2.form_submit_button(show_all_label)
        do_clear = act3.form_submit_button("Clear")

    st.markdown("</div>", unsafe_allow_html=True)

    if do_clear:
        st.cache_data.clear()
        _reset_filters()
        st.rerun()

    if do_show_all:
        st.session_state["prod_filters"] = {
            "q": "",
            "category": "All categories",
            "brand": "All brands",
            "warranty": "All",
            "city": "All cities",
            "purchase_range": None,
        }
        st.session_state["prod_page"] = 1
        st.session_state["product_search_active"] = True
        st.rerun()

    if do_search:
        exact_pid = _find_exact_serial(q_val, role, uid)
        if exact_pid is not None:
            st.session_state["selected_product_id"] = exact_pid
            st.rerun()

        has_any_filter = bool(
            (q_val or "").strip()
            or sel_cat != "All categories"
            or sel_brand != "All brands"
            or sel_w != "All"
            or sel_city != "All cities"
            or (isinstance(sel_dates, (tuple, list)) and len(sel_dates) == 2)
        )
        if not has_any_filter:
            st.info("Enter a search term or choose a filter, or click 'Show all products'.")
        else:
            st.session_state["prod_filters"] = {
                "q": (q_val or "").strip(),
                "category": sel_cat,
                "brand": sel_brand,
                "warranty": sel_w,
                "city": sel_city,
                "purchase_range": sel_dates if isinstance(sel_dates, (tuple, list)) and len(sel_dates) == 2 else None,
            }
            st.session_state["prod_page"] = 1
            st.session_state["product_search_active"] = True
            st.rerun()

    filters = st.session_state["prod_filters"]
    search_active = bool(st.session_state.get("product_search_active", False))

    if not search_active:
        st.markdown('<div style="font-size:17px; font-weight:600; color:#F8FAFC; margin-bottom:12px;">Browse by category</div>', unsafe_allow_html=True)

        cat_count_map = {}
        by_cat_df = summary.get("by_cat")
        if by_cat_df is not None and not by_cat_df.empty:
            cat_count_map = dict(zip(by_cat_df["DeviceCategory"], by_cat_df["Count"]))

        for row_start in range(0, len(CATEGORIES), 4):
            row_cats = CATEGORIES[row_start : row_start + 4]
            t_cols = st.columns(4)
            for idx, cat in enumerate(row_cats):
                cnt = int(cat_count_map.get(cat, 0))
                ic = CATEGORY_ICONS.get(cat, "📦")
                with t_cols[idx]:
                    st.markdown(
                        f"""
                        <div class="saas-card" style="margin-bottom:8px; padding:14px 16px;">
                            <div style="font-size:20px;">{ic}</div>
                            <div style="font-size:14px; font-weight:600; color:#F8FAFC; margin-top:6px;">{cat}</div>
                            <div style="font-size:12px; color:#94A3B8; margin-top:2px;">{cnt:,} products</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(f"Browse {cat}", key=f"cat_tile_{cat}", use_container_width=True):
                        st.session_state["prod_filters"] = {
                            "q": "",
                            "category": cat,
                            "brand": "All brands",
                            "warranty": "All",
                            "city": "All cities",
                            "purchase_range": None,
                        }
                        st.session_state["prod_page"] = 1
                        st.session_state["product_search_active"] = True
                        st.rerun()

        st.markdown("<div style='height:20px;'></div>", unsafe_allow_html=True)

        ch_left, ch_right = st.columns([0.60, 0.40])

        with ch_left:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Products by Category</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Distribution of registered devices across categories</div>
                """,
                unsafe_allow_html=True,
            )
            if by_cat_df is not None and not by_cat_df.empty:
                plot_cat = by_cat_df.sort_values("Count", ascending=True)
                fig_bar = px.bar(
                    plot_cat,
                    x="Count",
                    y="DeviceCategory",
                    orientation="h",
                    text="Count",
                )
                fig_bar.update_traces(
                    marker_color="#4F8CFF",
                    textposition="outside",
                    hovertemplate="<b>%{y}</b>: %{x:,} products<extra></extra>",
                )
                fig_bar.update_layout(
                    height=280,
                    margin=dict(t=8, b=24, l=8, r=32),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    xaxis=dict(tickformat=",d", gridcolor="rgba(42,46,59,0.5)", title=None, tickfont=dict(color="#94A3B8")),
                    yaxis=dict(title=None, tickfont=dict(color="#E2E8F0")),
                )
                st.plotly_chart(fig_bar, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No category counts available.")
            st.markdown("</div>", unsafe_allow_html=True)

        with ch_right:
            st.markdown(
                """
                <div class="saas-card section-gap">
                    <div style="font-size:16px; font-weight:600; color:#F8FAFC;">Warranty Status</div>
                    <div style="font-size:12.5px; color:#94A3B8; margin-bottom:8px;">Share of active, expiring soon, and expired warranties</div>
                """,
                unsafe_allow_html=True,
            )
            w_vals = [int(summary["active"]), int(summary["expiring_30"]), int(summary["expired"])]
            w_labels = ["Active", "Expiring soon", "Expired"]
            w_colors = ["#22C55E", "#F59E0B", "#EF4444"]
            w_total = sum(w_vals)

            if w_total > 0:
                legend_lbls = [
                    f"{lbl} · {v:,} ({v / w_total * 100:.0f}%)"
                    for lbl, v in zip(w_labels, w_vals)
                ]
                fig_donut = go.Figure(
                    data=[
                        go.Pie(
                            labels=legend_lbls,
                            values=w_vals,
                            hole=0.65,
                            marker=dict(colors=w_colors, line=dict(color="#1A1D27", width=2)),
                            textinfo="none",
                            hovertemplate="<b>%{label}</b><extra></extra>",
                        )
                    ]
                )
                fig_donut.update_layout(
                    height=280,
                    margin=dict(t=8, b=52, l=8, r=8),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    showlegend=True,
                    legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5, font=dict(size=11, color="#CBD5E1")),
                    annotations=[
                        dict(
                            text=f"<b>{w_total:,}</b><br><span style='font-size:11px;color:#94A3B8;'>Total</span>",
                            x=0.5,
                            y=0.5,
                            font=dict(size=18, color="#F8FAFC"),
                            showarrow=False,
                        )
                    ],
                )
                st.plotly_chart(fig_donut, use_container_width=True, config=PLOTLY_CFG)
            else:
                st.info("No warranty records available.")
            st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            '<div class="saas-card" style="color:#94A3B8; font-size:13.5px;">Search above or pick a category to see products.</div>',
            unsafe_allow_html=True,
        )
        return

    sort_options = ["Newest purchase", "Oldest purchase", "Warranty expiring soon", "Brand A–Z"]
    sort_col_l, sort_col_r = st.columns([3.2, 1.0], vertical_alignment="center")
    with sort_col_r:
        new_sort = st.selectbox(
            "Sort by",
            sort_options,
            index=sort_options.index(st.session_state["prod_sort"]) if st.session_state["prod_sort"] in sort_options else 0,
            key="prod_sort_select",
        )
        if new_sort != st.session_state["prod_sort"]:
            st.session_state["prod_sort"] = new_sort
            st.session_state["prod_page"] = 1
            st.rerun()

    page = int(st.session_state.get("prod_page", 1))
    page_size = int(st.session_state.get("prod_page_size", 15))

    try:
        with st.spinner("Loading matching products..."):
            rows_df, total_matched = _query_products_page(
                filters, st.session_state["prod_sort"], page, page_size, role, uid
            )
    except Exception as exc:
        st.error(f"Could not query products: {exc}")
        return

    with sort_col_l:
        if total_matched > 0:
            start_idx = (page - 1) * page_size + 1
            end_idx = min(page * page_size, total_matched)
            st.markdown(f"**Showing {start_idx}–{end_idx} of {total_matched} products**")
        else:
            st.markdown("**Showing 0 products**")

    chip_items = []
    if filters.get("q"):
        chip_items.append(("q", f"Search: {filters['q']}"))
    if filters.get("category") and filters["category"] != "All categories":
        chip_items.append(("category", f"Category: {filters['category']}"))
    if filters.get("brand") and filters["brand"] != "All brands":
        chip_items.append(("brand", f"Brand: {filters['brand']}"))
    if filters.get("warranty") and filters["warranty"] != "All":
        chip_items.append(("warranty", f"Warranty: {filters['warranty']}"))
    if filters.get("city") and filters["city"] != "All cities":
        chip_items.append(("city", f"City: {filters['city']}"))
    if isinstance(filters.get("purchase_range"), (tuple, list)) and len(filters["purchase_range"]) == 2:
        p_a, p_b = filters["purchase_range"]
        chip_items.append(("purchase_range", f"Purchased: {format_date_dd_mmm_yyyy(p_a)} – {format_date_dd_mmm_yyyy(p_b)}"))

    c_back, c_chips = st.columns([1.1, 4.9], vertical_alignment="center")
    if c_back.button("← Back to overview", key="back_to_overview_btn"):
        _reset_filters()
        st.rerun()

    if chip_items:
        chip_cols = c_chips.columns(len(chip_items))
        for idx, (f_key, f_text) in enumerate(chip_items):
            if chip_cols[idx].button(f"{f_text} ✕", key=f"chip_rm_{f_key}"):
                default_reset = {
                    "q": "",
                    "category": "All categories",
                    "brand": "All brands",
                    "warranty": "All",
                    "city": "All cities",
                    "purchase_range": None,
                }[f_key]
                st.session_state["prod_filters"][f_key] = default_reset
                st.session_state["prod_page"] = 1
                st.rerun()

    if total_matched == 0 or rows_df.empty:
        st.markdown('<div class="saas-card" style="margin-top:12px;">', unsafe_allow_html=True)
        st.markdown("**No products match your search**")
        if st.button("Clear filters", key="empty_clear_filters"):
            st.cache_data.clear()
            _reset_filters()
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        return

    display_rows = []
    product_ids_on_page = []
    for _, r in rows_df.iterrows():
        pid = int(r["ProductID"])
        product_ids_on_page.append(pid)
        prod_label = f"{str(r.get('BrandName') or '').strip()} {str(r.get('ModelName') or '').strip()}".strip() or "—"
        w_text, _, _ = warranty_badge(r.get("WarrantyExpiryDate"))
        display_rows.append(
            {
                "ID": f"#{pid}",
                "Product": prod_label,
                "Category": str(r.get("DeviceCategory") or "—"),
                "Serial No.": str(r.get("SerialNumber") or "—"),
                "Owner": str(r.get("OwnerName") or "—"),
                "City": str(r.get("City") or "—"),
                "Purchased": format_date_dd_mmm_yyyy(r.get("PurchaseDate")),
                "Warranty": w_text,
            }
        )

    table_display_df = pd.DataFrame(display_rows)
    row_height = 36
    table_height = min(950, 42 + len(table_display_df) * row_height)

    event = st.dataframe(
        table_display_df,
        use_container_width=True,
        hide_index=True,
        height=table_height,
        on_select="rerun",
        selection_mode="single-row",
        key="products_results_table",
        column_config={
            "ID": st.column_config.TextColumn("ID", width="small"),
            "Product": st.column_config.TextColumn("Product", width="large"),
            "Category": st.column_config.TextColumn("Category", width="medium"),
            "Serial No.": st.column_config.TextColumn("Serial No.", width="medium"),
            "Owner": st.column_config.TextColumn("Owner", width="medium"),
            "City": st.column_config.TextColumn("City", width="small"),
            "Purchased": st.column_config.TextColumn("Purchased", width="small"),
            "Warranty": st.column_config.TextColumn("Warranty", width="medium"),
        },
    )

    selected_indices = event.selection.rows if event and event.selection else []
    if selected_indices:
        chosen_idx = selected_indices[0]
        if 0 <= chosen_idx < len(product_ids_on_page):
            st.session_state["selected_product_id"] = product_ids_on_page[chosen_idx]
            st.rerun()

    total_pages = max(1, (total_matched + page_size - 1) // page_size)
    p_prev, p_info, p_next, p_size_col = st.columns([1.0, 1.6, 1.0, 1.4], vertical_alignment="center")

    if p_prev.button("Previous", disabled=(page <= 1), use_container_width=True, key="page_prev_btn"):
        st.session_state["prod_page"] = page - 1
        st.rerun()

    p_info.markdown(f"<div style='text-align:center; color:#CBD5E1;'>Page {page} of {total_pages}</div>", unsafe_allow_html=True)

    if p_next.button("Next", disabled=(page >= total_pages), use_container_width=True, key="page_next_btn"):
        st.session_state["prod_page"] = page + 1
        st.rerun()

    size_choices = [10, 15, 25]
    new_size = p_size_col.selectbox(
        "Rows per page",
        size_choices,
        index=size_choices.index(page_size) if page_size in size_choices else 1,
        label_visibility="collapsed",
        key="page_size_select",
    )
    if new_size != page_size:
        st.session_state["prod_page_size"] = new_size
        st.session_state["prod_page"] = 1
        st.rerun()


if __name__ == "__main__":
    render()