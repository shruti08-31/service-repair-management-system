import os
import pandas as pd
import streamlit as st

from data.queries import get_customers, get_technicians

ROLE_ADMIN = "Admin"
ROLE_TECHNICIAN = "Technician"
ROLE_CUSTOMER = "Customer"
ROLE_GUEST = "Guest"


def init_auth_state() -> None:
    if "auth_user" not in st.session_state:
        st.session_state["auth_user"] = None


def get_current_user() -> dict[str, object] | None:
    init_auth_state()
    return st.session_state.get("auth_user")


def is_authenticated() -> bool:
    return get_current_user() is not None


def is_guest() -> bool:
    user = get_current_user() or {}
    return str(user.get("role", "")) == ROLE_GUEST


def logout_user() -> None:
    st.session_state["auth_user"] = None


def _verify_admin_credentials(username: str, password: str) -> bool:
    expected_user = os.getenv("ADMIN_USERNAME", "admin").strip()
    expected_pass = os.getenv("ADMIN_PASSWORD", "admin123").strip()
    return (username or "").strip() == expected_user and (password or "") == expected_pass


def login_as_admin(username: str, password: str) -> tuple[bool, str]:
    if not _verify_admin_credentials(username, password):
        return False, "Invalid Admin username or password."
    st.session_state["auth_user"] = {
        "role": ROLE_ADMIN,
        "display_name": f"Administrator ({username.strip()})",
        "customer_id": None,
        "technician_id": None,
    }
    return True, "Signed in as Admin."


def login_as_technician(technician_id: int, phone_or_pass: str = "") -> tuple[bool, str]:
    techs_df = get_technicians("", "All")
    match = techs_df[techs_df["TechnicianID"] == int(technician_id)]
    if match.empty:
        return False, "Selected technician record not found."
    row = match.iloc[0]
    expected_phone = str(row["PhoneNumber"]).strip()
    entered = (phone_or_pass or "").strip()
    if entered and entered != expected_phone:
        return False, "Phone number does not match the selected technician."

    st.session_state["auth_user"] = {
        "role": ROLE_TECHNICIAN,
        "display_name": str(row["FullName"]),
        "specialization": str(row["Specialization"]),
        "customer_id": None,
        "technician_id": int(row["TechnicianID"]),
    }
    return True, f"Signed in as Technician: {row['FullName']}."


def login_as_customer(customer_id: int, phone_or_pass: str = "") -> tuple[bool, str]:
    cust_df = get_customers("")
    match = cust_df[cust_df["CustomerID"] == int(customer_id)]
    if match.empty:
        return False, "Selected customer record not found."
    row = match.iloc[0]
    expected_phone = str(row["PhoneNumber"]).strip()
    entered = (phone_or_pass or "").strip()
    if entered and entered != expected_phone:
        return False, "Mobile number does not match the selected customer."

    st.session_state["auth_user"] = {
        "role": ROLE_CUSTOMER,
        "display_name": str(row["FullName"]),
        "city": str(row["City"]),
        "customer_id": int(row["CustomerID"]),
        "technician_id": None,
    }
    return True, f"Signed in as Customer: {row['FullName']}."


def login_as_guest() -> tuple[bool, str]:
    st.session_state["auth_user"] = {
        "role": ROLE_GUEST,
        "display_name": "Guest User (Feature Preview Only)",
        "customer_id": None,
        "technician_id": None,
    }
    return True, "Signed in as Guest (feature overview only; no database data shown)."


def sanitize_customer_columns_for_technician(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    hidden_cols = {"StreetAddress", "Email", "GSTIN", "PhoneNumber", "CustomerPhone"}
    keep_cols = [c for c in df.columns if c not in hidden_cols]
    return df[keep_cols]