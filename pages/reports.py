import pandas as pd
import plotly.express as px
import streamlit as st

from data.queries import (
    get_monthly_revenue,
    get_repair_status_distribution,
    get_report_customer_repairs,
    get_report_spare_parts_usage,
    get_report_unpaid_invoices,
    get_technician_performance,
)


def render() -> None:
    st.title("Reports & Analytics")
    st.caption(
        "Customer repairs, technician performance, monthly INR revenue, repair statuses, parts usage, and unpaid dues"
    )

    report_choice = st.selectbox(
        "Select Report",
        [
            "Customer-Wise Repair Report",
            "Technician-Wise Performance",
            "Monthly Revenue Report",
            "Repair Status Report",
            "Spare-Parts Usage Report",
            "Unpaid Invoice Report",
        ],
    )

    if report_choice == "Customer-Wise Repair Report":
        df = get_report_customer_repairs()
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            df["TotalBilledINR"] = pd.to_numeric(df["TotalBilledINR"], errors="coerce").fillna(0.0)
            fig = px.bar(
                df.head(15),
                x="CustomerName",
                y="TotalBilledINR",
                title="Top 15 Customers by Billed INR",
            )
            st.plotly_chart(fig, use_container_width=True)

    elif report_choice == "Technician-Wise Performance":
        df = get_technician_performance()
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            df["CompletedJobs"] = pd.to_numeric(df["CompletedJobs"], errors="coerce").fillna(0)
            fig = px.bar(
                df.head(15),
                x="TechnicianName",
                y="CompletedJobs",
                title="Top 15 Technicians by Completed Jobs",
            )
            st.plotly_chart(fig, use_container_width=True)

    elif report_choice == "Monthly Revenue Report":
        df = get_monthly_revenue()
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            for col in ("SubtotalINR", "GSTAmountINR", "TotalRevenueINR", "CollectedINR"):
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
            fig = px.line(
                df,
                x="BillingMonth",
                y=["TotalRevenueINR", "CollectedINR"],
                markers=True,
                title="Monthly Billed vs. Collected (INR)",
            )
            st.plotly_chart(fig, use_container_width=True)

    elif report_choice == "Repair Status Report":
        df = get_repair_status_distribution()
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            fig = px.bar(
                df,
                x="JobStatus",
                y="JobCount",
                title="Repair Jobs Count by Status",
            )
            st.plotly_chart(fig, use_container_width=True)

    elif report_choice == "Spare-Parts Usage Report":
        df = get_report_spare_parts_usage()
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            df["TotalQuantityUsed"] = pd.to_numeric(df["TotalQuantityUsed"], errors="coerce").fillna(0)
            fig = px.bar(
                df.head(15),
                x="PartName",
                y="TotalQuantityUsed",
                title="Top 15 Spare Parts by Quantity Used",
            )
            st.plotly_chart(fig, use_container_width=True)

    elif report_choice == "Unpaid Invoice Report":
        df = get_report_unpaid_invoices()
        st.dataframe(df, use_container_width=True, hide_index=True)
        if not df.empty:
            df["OutstandingINR"] = pd.to_numeric(df["OutstandingINR"], errors="coerce").fillna(0.0)
            fig = px.bar(
                df.head(15),
                x="InvoiceNumber",
                y="OutstandingINR",
                color="PaymentStatus",
                title="Top 15 Outstanding Invoices (INR)",
            )
            st.plotly_chart(fig, use_container_width=True)