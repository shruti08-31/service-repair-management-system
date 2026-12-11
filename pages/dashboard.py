from datetime import date, datetime, timedelta
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.queries import (
    check_db_connection,
    get_dashboard_kpis,
    get_low_stock_parts,
    get_monthly_revenue,
    get_recent_service_requests,
    get_repair_status_distribution,
    get_requests_trend,
    get_technician_performance,
    get_top_product_categories,
    get_unpaid_invoices,
)
from utils.helpers import clean_technician_name, format_inr, format_inr_lakhs
from utils.styles import inject_global_css, render_sidebar

# Must be the first Streamlit call on the page
st.set_page_config(
    page_title="RepairDesk | Dashboard",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)

PLOTLY_CONFIG = {"displayModeBar": False}


def render_kpi_card(
    label: str,
    value: str,
    icon: str = "",
    accent_hex: str = "#4F8CFF",
    caption: str = "",
    delta_text: str = "",
    delta_positive: bool | None = None,
) -> None:
    delta_color = "#22C55E" if delta_positive is True else "#EF4444" if delta_positive is False else "#94A3B8"
    delta_html = (
        f'<span style="color:{delta_color}; font-size:12px; font-weight:600;">{delta_text}</span>'
        if delta_text
        else ""
    )
    icon_html = (
        f'<span style="font-size:15px; opacity:0.9;">{icon}</span>'
        if icon
        else ""
    )
    caption_html = (
        f'<div style="font-size:12px; color:#94A3B8; margin-top:6px;">{caption}</div>'
        if caption
        else ""
    )

    html = (
        f'<div style="background:#1A1D27; border:1px solid #2A2E3B; border-top:3px solid {accent_hex}; '
        f'border-radius:12px; padding:16px 18px; margin-bottom:12px;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">'
        f'<span style="font-size:12.5px; font-weight:500; color:#94A3B8;">{label}</span>'
        f'{icon_html}'
        f'</div>'
        f'<div style="font-size:24px; font-weight:700; color:#F8FAFC; line-height:1.2;">{value}</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; margin-top:6px;">'
        f'{caption_html}'
        f'{delta_html}'
        f'</div>'
        f'</div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def _calc_delta(current: float, previous: float) -> tuple[str, bool | None]:
    """Returns formatted percentage delta string and direction flag."""
    if not previous or previous == 0:
        return "", None
    pct = ((current - previous) / abs(previous)) * 100.0
    if abs(pct) < 0.1:
        return "0.0% vs prev", None
    arrow = "↑" if pct > 0 else "↓"
    return f"{arrow} {abs(pct):.1f}% vs prev", pct > 0


def render() -> None:
    inject_global_css()

    # Check live DB connection for sidebar status pill
    db_ok = check_db_connection()
    render_sidebar(active_page="Dashboard", db_connected=db_ok)

    # -------------------------------------------------------------------------
    # 1. PAGE HEADER & GLOBAL DATE FILTER
    # -------------------------------------------------------------------------
    default_end = date.today()
    default_start = default_end - timedelta(days=90)

    head_left, head_right = st.columns([1.45, 1.0], vertical_alignment="center")
    with head_left:
        st.markdown(
            """
            <div style="padding-bottom: 4px;">
                <h1 style="font-size:28px; font-weight:600; color:#F8FAFC; margin:0; letter-spacing:-0.02em;">
                    Dashboard
                </h1>
                <p style="font-size:13.5px; color:#94A3B8; margin:4px 0 0 0;">
                    Overview of service requests, repairs and revenue
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with head_right:
        f_col1, f_col2 = st.columns([2.2, 1.0], vertical_alignment="bottom")
        with f_col1:
            date_range = st.date_input(
                "Date range",
                value=(default_start, default_end),
                label_visibility="collapsed",
                key="dashboard_date_range",
            )
        with f_col2:
            if st.button("🔄 Refresh", use_container_width=True):
                st.cache_data.clear()
                st.session_state["last_refreshed"] = datetime.now().strftime("%I:%M %p")
                st.rerun()

        last_updated = st.session_state.setdefault(
            "last_refreshed", datetime.now().strftime("%I:%M %p")
        )
        st.markdown(
            f"<div style='text-align:right; font-size:11.5px; color:#64748B; margin-top:-6px;'>"
            f"Last updated: {last_updated}</div>",
            unsafe_allow_html=True,
        )

    # Normalize selected date range
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_date, end_date = date_range[0], date_range[1]
    elif isinstance(date_range, (tuple, list)) and len(date_range) == 1:
        start_date = end_date = date_range[0]
    else:
        start_date, end_date = default_start, default_end

    if not db_ok:
        st.error("Unable to connect to ServiceRepairDB. Please verify SQL Server is running and check your connection string.")
        return

    # -------------------------------------------------------------------------
    # 2. KPI CARDS (2 ROWS x 4 EQUAL-WIDTH CARDS)
    # -------------------------------------------------------------------------
    with st.spinner("Loading operational & financial metrics..."):
        try:
            kpis = get_dashboard_kpis(start_date, end_date)
        except Exception as exc:
            st.error(f"Could not load dashboard KPIs: {exc}")
            kpis = {}

    total_customers = int(kpis.get("TotalCustomers", 0))
    total_products = int(kpis.get("TotalProducts", 0))
    total_requests = int(kpis.get("TotalServiceRequests", 0))
    prev_requests = int(kpis.get("PrevServiceRequests", 0))
    pending_repairs = int(kpis.get("PendingRepairs", 0))
    completed_repairs = int(kpis.get("CompletedRepairs", 0))

    total_revenue = float(kpis.get("TotalInvoiceRevenue", 0.0))
    prev_revenue = float(kpis.get("PrevInvoiceRevenue", 0.0))
    outstanding_amt = float(kpis.get("OutstandingInvoiceAmount", 0.0))
    collected_amt = max(total_revenue - outstanding_amt, 0.0)
    avg_turnaround = kpis.get("AvgTurnaroundDays")

    pending_pct = (pending_repairs / total_requests * 100.0) if total_requests > 0 else 0.0
    completion_rate = (completed_repairs / total_requests * 100.0) if total_requests > 0 else 0.0
    unpaid_pct = (outstanding_amt / total_revenue * 100.0) if total_revenue > 0 else 0.0
    collected_pct = (collected_amt / total_revenue * 100.0) if total_revenue > 0 else 0.0

    req_delta, req_pos = _calc_delta(total_requests, prev_requests)
    rev_delta, rev_pos = _calc_delta(total_revenue, prev_revenue)

    # Row 1: Operations
    r1c1, r1c2, r1c3, r1c4 = st.columns(4)
    with r1c1:
        render_kpi_card(
            label="Total Customers",
            value=f"{total_customers:,}",
            icon="👥",
            accent_hex="#4F8CFF",
            caption=f"Registered products: {total_products:,}",
        )
    with r1c2:
        render_kpi_card(
            label="Service Requests",
            value=f"{total_requests:,}",
            icon="📝",
            accent_hex="#14B8A6",
            caption="In selected period",
            delta_text=req_delta,
            delta_positive=req_pos,
        )
    with r1c3:
        render_kpi_card(
            label="Pending Repairs",
            value=f"{pending_repairs:,}",
            icon="⏳",
            accent_hex="#F59E0B",
            caption=f"{pending_pct:.1f}% of all requests",
        )
    with r1c4:
        render_kpi_card(
            label="Completed Repairs",
            value=f"{completed_repairs:,}",
            icon="✅",
            accent_hex="#22C55E",
            caption=f"{completion_rate:.1f}% completion rate",
        )

    # Row 2: Financials & Turnaround
    r2c1, r2c2, r2c3, r2c4 = st.columns(4)
    with r2c1:
        render_kpi_card(
            label="Total Invoice Revenue",
            value=format_inr(total_revenue, decimals=0),
            icon="💰",
            accent_hex="#14B8A6",
            caption="Billed incl. GST",
            delta_text=rev_delta,
            delta_positive=rev_pos,
        )
    with r2c2:
        render_kpi_card(
            label="Outstanding Balance",
            value=format_inr(outstanding_amt, decimals=0),
            icon="⚠️",
            accent_hex="#EF4444",
            caption=f"{unpaid_pct:.1f}% of revenue unpaid",
        )
    with r2c3:
        render_kpi_card(
            label="Collected Amount",
            value=format_inr(collected_amt, decimals=0),
            icon="💵",
            accent_hex="#22C55E",
            caption=f"{collected_pct:.1f}% collection rate",
        )
    with r2c4:
        turnaround_str = f"{float(avg_turnaround):.1f} days" if avg_turnaround is not None else "—"
        render_kpi_card(
            label="Avg. Repair Turnaround",
            value=turnaround_str,
            icon="⏱️",
            accent_hex="#8B5CF6",
            caption="Request to completion",
        )

    # -------------------------------------------------------------------------
    # 3. CHARTS ROW 1: REPAIR STATUS DONUT (40%) + MONTHLY REVENUE (60%)
    # -------------------------------------------------------------------------
    c_status, c_rev = st.columns([0.40, 0.60])

    with c_status:
        with st.container(border=True):
            st.markdown(
                """
                <div class="card-header">
                    <div class="card-title">Repair Status</div>
                    <div class="card-subtitle">Current workload breakdown across repair stages</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            try:
                status_df = get_repair_status_distribution(start_date, end_date)
                if not status_df.empty and status_df["JobCount"].sum() > 0:
                    status_df["JobCount"] = pd.to_numeric(status_df["JobCount"], errors="coerce").fillna(0).astype(int)
                    total_jobs = int(status_df["JobCount"].sum())

                    color_map = {
                        "Pending": "#F59E0B",
                        "Diagnosing": "#3B82F6",
                        "Repairing": "#8B5CF6",
                        "Completed": "#22C55E",
                    }
                    # Build custom legend labels: "Pending – 40 (20%)"
                    status_df["LegendLabel"] = status_df.apply(
                        lambda r: f"{r['JobStatus']} – {r['JobCount']:,} ({(r['JobCount'] / total_jobs * 100):.0f}%)",
                        axis=1,
                    )
                    legend_color_map = {
                        row["LegendLabel"]: color_map.get(row["JobStatus"], "#64748B")
                        for _, row in status_df.iterrows()
                    }

                    fig_status = px.pie(
                        status_df,
                        names="LegendLabel",
                        values="JobCount",
                        hole=0.66,
                        color="LegendLabel",
                        color_discrete_map=legend_color_map,
                    )
                    fig_status.update_traces(
                        textinfo="none",
                        hovertemplate="<b>%{label}</b><extra></extra>",
                        marker=dict(line=dict(color="#1A1D27", width=2)),
                    )
                    fig_status.update_layout(
                        height=310,
                        margin=dict(t=10, b=65, l=10, r=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        showlegend=True,
                        legend=dict(
                            orientation="h",
                            yanchor="top",
                            y=-0.06,
                            xanchor="center",
                            x=0.5,
                            font=dict(size=11.5, color="#CBD5E1"),
                        ),
                        annotations=[
                            dict(
                                text=f"<b>{total_jobs:,}</b><br><span style='font-size:12px;color:#94A3B8;'>Total</span>",
                                x=0.5,
                                y=0.5,
                                font=dict(size=22, color="#F8FAFC"),
                                showarrow=False,
                            )
                        ],
                    )
                    st.plotly_chart(fig_status, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No repairs in this date range.")
            except Exception as exc:
                st.error(f"Failed to load repair status chart: {exc}")

    with c_rev:
        with st.container(border=True):
            st.markdown(
                """
                <div class="card-header">
                    <div class="card-title">Monthly Revenue</div>
                    <div class="card-subtitle">Grouped Subtotal &amp; GST bars with Outstanding Balance trend</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            try:
                rev_df = get_monthly_revenue(start_date, end_date)
                if not rev_df.empty:
                    for col in ("SubtotalINR", "GSTAmountINR", "TotalRevenueINR", "CollectedINR"):
                        rev_df[col] = pd.to_numeric(rev_df[col], errors="coerce").fillna(0.0)
                    rev_df["OutstandingINR"] = (rev_df["TotalRevenueINR"] - rev_df["CollectedINR"]).clip(lower=0.0)

                    # Ensure clean month formatting ("Aug 2026")
                    rev_df["MonthDate"] = pd.to_datetime(rev_df["BillingMonth"])
                    rev_df = rev_df.sort_values("MonthDate")
                    rev_df["MonthLabel"] = rev_df["MonthDate"].dt.strftime("%b %Y")

                    fig_rev = go.Figure()
                    fig_rev.add_trace(
                        go.Bar(
                            x=rev_df["MonthLabel"],
                            y=rev_df["SubtotalINR"],
                            name="Subtotal",
                            marker_color="#4F8CFF",
                            customdata=[format_inr(v) for v in rev_df["SubtotalINR"]],
                            hovertemplate="<b>%{x}</b><br>Subtotal: %{customdata}<extra></extra>",
                        )
                    )
                    fig_rev.add_trace(
                        go.Bar(
                            x=rev_df["MonthLabel"],
                            y=rev_df["GSTAmountINR"],
                            name="GST",
                            marker_color="#14B8A6",
                            customdata=[format_inr(v) for v in rev_df["GSTAmountINR"]],
                            hovertemplate="<b>%{x}</b><br>GST: %{customdata}<extra></extra>",
                        )
                    )
                    fig_rev.add_trace(
                        go.Scatter(
                            x=rev_df["MonthLabel"],
                            y=rev_df["OutstandingINR"],
                            name="Outstanding",
                            mode="lines+markers",
                            line=dict(color="#F59E0B", width=2.5),
                            marker=dict(size=7, color="#F59E0B"),
                            customdata=[format_inr(v) for v in rev_df["OutstandingINR"]],
                            hovertemplate="<b>%{x}</b><br>Outstanding: %{customdata}<extra></extra>",
                        )
                    )

                    # Format Y-axis ticks in Lakhs (e.g., "8L")
                    max_val = max(
                        rev_df["SubtotalINR"].max(),
                        rev_df["OutstandingINR"].max(),
                        100000,
                    )
                    tick_step = max(int(round((max_val / 4) / 100000) * 100000), 100000)
                    tick_vals = list(range(0, int(max_val + tick_step), tick_step))
                    tick_text = [format_inr_lakhs(v) for v in tick_vals]

                    fig_rev.update_layout(
                        barmode="group",
                        height=310,
                        margin=dict(t=10, b=45, l=10, r=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis=dict(
                            title=None,
                            showgrid=False,
                            tickfont=dict(size=11.5, color="#94A3B8"),
                        ),
                        yaxis=dict(
                            title=dict(text="Revenue (₹)", font=dict(size=12, color="#94A3B8")),
                            tickvals=tick_vals,
                            ticktext=tick_text,
                            gridcolor="rgba(42, 46, 59, 0.55)",
                            zeroline=False,
                            tickfont=dict(size=11.5, color="#94A3B8"),
                        ),
                        legend=dict(
                            orientation="h",
                            yanchor="bottom",
                            y=1.02,
                            xanchor="right",
                            x=1.0,
                            font=dict(size=11.5, color="#CBD5E1"),
                        ),
                    )
                    st.plotly_chart(fig_rev, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No invoice revenue records in this date range.")
            except Exception as exc:
                st.error(f"Failed to load monthly revenue chart: {exc}")

    # -------------------------------------------------------------------------
    # 4. CHARTS ROW 2: REQUESTS TREND + TOP PRODUCT CATEGORIES / ISSUES
    # -------------------------------------------------------------------------
    c_trend, c_cat = st.columns(2)

    with c_trend:
        with st.container(border=True):
            st.markdown(
                """
                <div class="card-header">
                    <div class="card-title">Requests Trend</div>
                    <div class="card-subtitle">Monthly volume of incoming service requests</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            try:
                trend_df = get_requests_trend(start_date, end_date)
                if not trend_df.empty:
                    trend_df["MonthDate"] = pd.to_datetime(trend_df["RequestMonth"])
                    trend_df = trend_df.sort_values("MonthDate")
                    trend_df["MonthLabel"] = trend_df["MonthDate"].dt.strftime("%b %Y")
                    trend_df["RequestCount"] = pd.to_numeric(trend_df["RequestCount"], errors="coerce").fillna(0).astype(int)

                    fig_trend = px.area(
                        trend_df,
                        x="MonthLabel",
                        y="RequestCount",
                        markers=True,
                    )
                    fig_trend.update_traces(
                        line=dict(color="#14B8A6", width=2.5),
                        fillcolor="rgba(20, 184, 166, 0.14)",
                        marker=dict(size=7, color="#14B8A6"),
                        hovertemplate="<b>%{x}</b><br>Requests: %{y:,}<extra></extra>",
                    )
                    fig_trend.update_layout(
                        height=270,
                        margin=dict(t=10, b=25, l=10, r=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis=dict(title=None, showgrid=False, tickfont=dict(size=11.5, color="#94A3B8")),
                        yaxis=dict(
                            title=dict(text="Requests", font=dict(size=12, color="#94A3B8")),
                            tickformat=",d",
                            gridcolor="rgba(42, 46, 59, 0.55)",
                            zeroline=False,
                            tickfont=dict(size=11.5, color="#94A3B8"),
                        ),
                    )
                    st.plotly_chart(fig_trend, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No service requests recorded in this date range.")
            except Exception as exc:
                st.error(f"Failed to load requests trend: {exc}")

    with c_cat:
        with st.container(border=True):
            st.markdown(
                """
                <div class="card-header">
                    <div class="card-title">Top Product Categories</div>
                    <div class="card-subtitle">Top 5 categories generating the highest repair volume</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            try:
                cat_df = get_top_product_categories(start_date, end_date, limit=5)
                if not cat_df.empty:
                    cat_df["RequestCount"] = pd.to_numeric(cat_df["RequestCount"], errors="coerce").fillna(0).astype(int)
                    cat_df = cat_df.sort_values("RequestCount", ascending=True)

                    fig_cat = px.bar(
                        cat_df,
                        x="RequestCount",
                        y="CategoryName",
                        orientation="h",
                        text="RequestCount",
                    )
                    fig_cat.update_traces(
                        marker_color="#4F8CFF",
                        textposition="outside",
                        textfont=dict(color="#CBD5E1", size=11.5),
                        hovertemplate="<b>%{y}</b><br>Requests: %{x:,}<extra></extra>",
                    )
                    fig_cat.update_layout(
                        height=270,
                        margin=dict(t=10, b=25, l=10, r=35),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis=dict(
                            title=dict(text="Service Requests", font=dict(size=12, color="#94A3B8")),
                            tickformat=",d",
                            gridcolor="rgba(42, 46, 59, 0.55)",
                            zeroline=False,
                            tickfont=dict(size=11.5, color="#94A3B8"),
                        ),
                        yaxis=dict(title=None, showgrid=False, tickfont=dict(size=11.5, color="#E2E8F0")),
                    )
                    st.plotly_chart(fig_cat, use_container_width=True, config=PLOTLY_CONFIG)
                else:
                    st.info("No product category data in this date range.")
            except Exception as exc:
                st.error(f"Failed to load product categories: {exc}")

    # -------------------------------------------------------------------------
    # 5. TECHNICIAN PERFORMANCE (HORIZONTAL CHART + FORMATTED DATAFRAME)
    # -------------------------------------------------------------------------
    with st.container(border=True):
        st.markdown(
            """
            <div class="card-header">
                <div class="card-title">Technician Performance</div>
                <div class="card-subtitle">Top 10 technicians ranked by generated labour revenue</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        try:
            tech_df = get_technician_performance(start_date, end_date)
            if not tech_df.empty:
                tech_df["TotalJobs"] = pd.to_numeric(tech_df.get("TotalJobs", tech_df["CompletedJobs"]), errors="coerce").fillna(0).astype(int)
                tech_df["CompletedJobs"] = pd.to_numeric(tech_df["CompletedJobs"], errors="coerce").fillna(0).astype(int)
                tech_df["LabourRevenueINR"] = pd.to_numeric(tech_df["LabourRevenueINR"], errors="coerce").fillna(0.0)
                tech_df["CleanName"] = tech_df["TechnicianName"].apply(clean_technician_name)

                # Sort descending by Labour Revenue and take top 10
                tech_df = tech_df.sort_values("LabourRevenueINR", ascending=False).reset_index(drop=True)
                top10 = tech_df.head(10).copy()

                t_chart_col, t_table_col = st.columns([0.48, 0.52])

                with t_chart_col:
                    chart_df = top10.sort_values("LabourRevenueINR", ascending=True)
                    fig_tech = px.bar(
                        chart_df,
                        x="LabourRevenueINR",
                        y="CleanName",
                        color="Specialization",
                        orientation="h",
                        color_discrete_sequence=["#14B8A6", "#4F8CFF", "#8B5CF6", "#F59E0B", "#EC4899"],
                    )
                    fig_tech.update_traces(
                        customdata=[format_inr(v) for v in chart_df["LabourRevenueINR"]],
                        hovertemplate="<b>%{y}</b><br>Labour Revenue: %{customdata}<extra></extra>",
                    )
                    fig_tech.update_layout(
                        height=370,
                        margin=dict(t=10, b=30, l=10, r=15),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        xaxis=dict(
                            title=dict(text="Labour Revenue (₹)", font=dict(size=12, color="#94A3B8")),
                            tickformat=",.0f",
                            gridcolor="rgba(42, 46, 59, 0.55)",
                            zeroline=False,
                            tickfont=dict(size=11, color="#94A3B8"),
                        ),
                        yaxis=dict(title=None, showgrid=False, tickfont=dict(size=11.5, color="#E2E8F0")),
                        legend=dict(
                            title=None,
                            orientation="h",
                            yanchor="bottom",
                            y=1.02,
                            xanchor="left",
                            x=0,
                            font=dict(size=11, color="#CBD5E1"),
                        ),
                    )
                    st.plotly_chart(fig_tech, use_container_width=True, config=PLOTLY_CONFIG)

                with t_table_col:
                    table_df = top10.copy()
                    table_df["Rank"] = [f"#{i}" for i in range(1, len(table_df) + 1)]
                    table_df["CompletionRate"] = table_df.apply(
                        lambda r: (r["CompletedJobs"] / r["TotalJobs"] * 100.0) if r["TotalJobs"] > 0 else 0.0,
                        axis=1,
                    )
                    table_df["LabourRevenueFormatted"] = table_df["LabourRevenueINR"].apply(lambda v: format_inr(v, 0))

                    display_cols = [
                        "Rank",
                        "CleanName",
                        "Specialization",
                        "TotalJobs",
                        "CompletionRate",
                        "LabourRevenueFormatted",
                    ]
                    if "TechnicianID" in table_df.columns:
                        display_cols.append("TechnicianID")

                    st.dataframe(
                        table_df[display_cols],
                        use_container_width=True,
                        hide_index=True,
                        height=370,
                        column_config={
                            "Rank": st.column_config.TextColumn("Rank", width="small"),
                            "CleanName": st.column_config.TextColumn("Technician", width="medium"),
                            "Specialization": st.column_config.TextColumn("Specialization", width="medium"),
                            "TotalJobs": st.column_config.NumberColumn("Total Jobs", format="%d"),
                            "CompletionRate": st.column_config.ProgressColumn(
                                "Completed",
                                format="%.0f%%",
                                min_value=0,
                                max_value=100,
                            ),
                            "LabourRevenueFormatted": st.column_config.TextColumn("Labour Revenue"),
                            "TechnicianID": st.column_config.TextColumn("Tech ID", width="small"),
                        },
                    )
            else:
                st.info("No technician performance data available in this date range.")
        except Exception as exc:
            st.error(f"Failed to load technician performance: {exc}")

    # -------------------------------------------------------------------------
    # 6. OPERATIONAL WIDGETS (3-COLUMN ROW)
    # -------------------------------------------------------------------------
    op1, op2, op3 = st.columns([1.35, 0.82, 0.83])

    # Widget 1: Recent Service Requests (Last 8)
    with op1:
        with st.container(border=True):
            h_left, h_right = st.columns([3, 1], vertical_alignment="center")
            h_left.markdown(
                '<div class="card-title">Recent Service Requests</div>'
                '<div class="card-subtitle">Latest 8 incoming tickets</div>',
                unsafe_allow_html=True,
            )
            if h_right.button("View all →", key="btn_view_requests"):
                st.session_state["active_page"] = "Service Requests"
                st.rerun()

            try:
                recent_df = get_recent_service_requests(start_date, end_date, limit=8)
                if not recent_df.empty:
                    for _, row in recent_df.iterrows():
                        status = str(row.get("Status", "Pending"))
                        badge_cls = "badge-amber"
                        if status.lower() in ("in progress", "diagnosing", "repairing"):
                            badge_cls = "badge-blue"
                        elif status.lower() == "completed":
                            badge_cls = "badge-green"

                        req_date = pd.to_datetime(row.get("RequestDate")).strftime("%d %b") if pd.notna(row.get("RequestDate")) else ""
                        st.markdown(
                            f"""
                            <div class="op-row">
                                <div style="max-width:68%;">
                                    <div style="color:#F8FAFC; font-weight:600;">
                                        #{row.get('RequestID', '')} • {row.get('CustomerName', 'Unknown')}
                                    </div>
                                    <div style="color:#94A3B8; font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                        {row.get('ProductName', '')} — {row.get('IssueDescription', '')}
                                    </div>
                                </div>
                                <div style="text-align:right;">
                                    <span class="badge {badge_cls}">{status}</span>
                                    <div style="color:#64748B; font-size:11px; margin-top:3px;">{req_date}</div>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                else:
                    st.info("No recent service requests in this date range.")
            except Exception as exc:
                st.error(f"Could not load recent requests: {exc}")

    # Widget 2: Low Stock Spare Parts (< 10 qty)
    with op2:
        with st.container(border=True):
            h_left, h_right = st.columns([2.2, 1.2], vertical_alignment="center")
            h_left.markdown(
                '<div class="card-title">Low Stock Parts</div>'
                '<div class="card-subtitle">Below 10 units</div>',
                unsafe_allow_html=True,
            )
            if h_right.button("View inventory →", key="btn_view_inventory"):
                st.session_state["active_page"] = "Spare Parts"
                st.rerun()

            try:
                low_stock_df = get_low_stock_parts(threshold=10, limit=7)
                if not low_stock_df.empty:
                    for _, row in low_stock_df.iterrows():
                        qty = int(row.get("StockQuantity", 0))
                        badge_cls = "badge-red" if qty <= 3 else "badge-amber"
                        label_txt = "Critical" if qty <= 3 else "Low"
                        st.markdown(
                            f"""
                            <div class="op-row">
                                <div style="max-width:65%;">
                                    <div style="color:#F8FAFC; font-weight:500;">{row.get('PartName', 'Part')}</div>
                                    <div style="color:#64748B; font-size:11px;">SKU: {row.get('PartCode', '—')}</div>
                                </div>
                                <div style="text-align:right;">
                                    <span class="badge {badge_cls}">{qty} left • {label_txt}</span>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                else:
                    st.success("All spare parts are adequately stocked.")
            except Exception as exc:
                st.error(f"Could not load inventory alerts: {exc}")

    # Widget 3: Unpaid Invoices (Top 5 by Outstanding Balance)
    with op3:
        with st.container(border=True):
            st.markdown(
                """
                <div class="card-header">
                    <div class="card-title">Unpaid Invoices</div>
                    <div class="card-subtitle">Top 5 balances due</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            try:
                unpaid_df = get_unpaid_invoices(start_date, end_date, limit=5)
                if not unpaid_df.empty:
                    for _, row in unpaid_df.iterrows():
                        bal = format_inr(row.get("OutstandingBalance", 0), decimals=0)
                        age_days = int(row.get("AgeDays", 0))
                        age_cls = "badge-red" if age_days > 30 else "badge-amber"
                        st.markdown(
                            f"""
                            <div class="op-row">
                                <div style="max-width:58%;">
                                    <div style="color:#F8FAFC; font-weight:600;">INV-{row.get('InvoiceID', '')}</div>
                                    <div style="color:#94A3B8; font-size:11.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                                        {row.get('CustomerName', 'Customer')}
                                    </div>
                                </div>
                                <div style="text-align:right;">
                                    <div style="color:#F87171; font-weight:700; font-size:13px;">{bal}</div>
                                    <span class="badge {age_cls}">{age_days}d overdue</span>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                else:
                    st.success("No unpaid invoices in this date range.")
            except Exception as exc:
                st.error(f"Could not load unpaid invoices: {exc}")


if __name__ == "__main__":
    render()