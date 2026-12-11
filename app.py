import streamlit as st

from config.db_connection import get_db_connection
from pages import (
    customers,
    dashboard,
    guest_features,
    invoices,
    login,
    my_invoices,
    my_products,
    my_repair_jobs,
    my_service_requests,
    products,
    repairs,
    service_requests,
    spare_parts,
    technician_service_requests,
    technician_spare_parts,
    technicians,
)
from utils.role_access import (
    ROLE_ADMIN,
    ROLE_CUSTOMER,
    ROLE_GUEST,
    ROLE_TECHNICIAN,
    get_current_user,
    init_auth_state,
    is_authenticated,
    logout_user,
)

st.set_page_config(
    page_title="Service & Repair Management System",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .block-container {padding-top: 1.5rem; padding-bottom: 2rem;}
        [data-testid="stMetricValue"] {font-size: 1.5rem; font-weight: 700;}
    </style>
    """,
    unsafe_allow_html=True,
)


def _make_page(render_fn, title: str, url_path: str, checkpoint: str, default: bool = False):
    def _runner() -> None:
        if st.query_params.get("dev") == "1":
            st.sidebar.caption(f"Screenshot Checkpoint: `{checkpoint}`")
        render_fn()

    _runner.__name__ = f"page_{url_path.replace('-', '_')}"
    return st.Page(_runner, title=title, url_path=url_path, default=default)


def _pages_for_role(role: str) -> list[st.Page]:
    if role == ROLE_GUEST:
        return [
            _make_page(guest_features.render, "Explore", "guest-features", "S27_Dashboard.png", default=True),
        ]
    if role == ROLE_ADMIN:
        return [
            _make_page(dashboard.render, "Dashboard", "dashboard", "S27_Dashboard.png", default=True),
            _make_page(customers.render, "Customer Management", "customers", "S28_Customer_Management.png"),
            _make_page(products.render, "Product Management", "products", "S29_Product_Management.png"),
            _make_page(service_requests.render, "Service Request Management", "service-requests", "S30_Service_Request.png"),
            _make_page(technicians.render, "Technician Management", "technicians", "S31_Technician_Management.png"),
            _make_page(repairs.render, "Repair Management", "repairs", "S32_Repair_Management.png"),
            _make_page(spare_parts.render, "Spare-Parts Management", "spare-parts", "S33_Spare_Parts.png"),
            _make_page(invoices.render, "Invoice Management", "invoices", "S34_Invoice_Management.png"),
        ]
    if role == ROLE_TECHNICIAN:
        return [
            _make_page(my_repair_jobs.render, "My Repair Jobs", "repairs", "S32_Repair_Management.png", default=True),
            _make_page(technician_service_requests.render, "Service Requests", "service-requests", "S30_Service_Request.png"),
            _make_page(technician_spare_parts.render, "Spare Parts & Usage", "spare-parts", "S33_Spare_Parts.png"),
        ]
    return [
        _make_page(customers.render, "My Profile & History", "customers", "S28_Customer_Management.png", default=True),
        _make_page(my_products.render, "My Products", "products", "S29_Product_Management.png"),
        _make_page(my_service_requests.render, "My Service Requests", "service-requests", "S30_Service_Request.png"),
        _make_page(my_invoices.render, "My Invoices", "invoices", "S34_Invoice_Management.png"),
    ]


def main() -> None:
    init_auth_state()

    if not is_authenticated():
        login.render()
        return

    user = get_current_user() or {}
    role = str(user.get("role", ROLE_GUEST))

    # Keep DB check alive without rendering a duplicate legacy sidebar above page sidebars
    try:
        with get_db_connection(autocommit=True):
            pass
    except Exception as exc:
        st.error(f"DB Connection Error: {exc}")

    nav_pages = _pages_for_role(role)
    pg = st.navigation(nav_pages, position="sidebar")
    pg.run()


if __name__ == "__main__":
    main()