from datetime import date, timedelta
import pandas as pd
import streamlit as st

from config.db_connection import fetch_df


@st.cache_data(ttl=60)
def check_db_connection() -> bool:
    """Lightweight health check using fetch_df."""
    try:
        df = fetch_df("SELECT 1 AS OkVal;")
        return not df.empty
    except Exception:
        return False


def get_dashboard_kpis(start_date: date | None = None, end_date: date | None = None) -> dict[str, object]:
    """Fetches KPI metrics, prior-period comparisons, and average repair turnaround days."""
    if start_date is not None and end_date is not None:
        period_days = max((end_date - start_date).days, 1)
        prev_end = start_date - timedelta(days=1)
        prev_start = prev_end - timedelta(days=period_days)

        df = fetch_df(
            """
            SELECT
                (SELECT COUNT(*) FROM [dbo].[Customers]) AS TotalCustomers,
                (SELECT COUNT(*) FROM [dbo].[Products]) AS TotalProducts,
                (SELECT COUNT(*) FROM [dbo].[ServiceRequests]
                 WHERE CAST([RequestedAt] AS DATE) BETWEEN ? AND ?) AS TotalServiceRequests,
                (SELECT COUNT(*) FROM [dbo].[ServiceRequests]
                 WHERE CAST([RequestedAt] AS DATE) BETWEEN ? AND ?) AS PrevServiceRequests,
                (SELECT COUNT(*) FROM [dbo].[RepairJobs] rj
                 INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
                 WHERE rj.[JobStatus] IN ('Pending', 'Diagnosing', 'Repairing')
                   AND CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?) AS PendingRepairs,
                (SELECT COUNT(*) FROM [dbo].[RepairJobs] rj
                 INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
                 WHERE rj.[JobStatus] = 'Completed'
                   AND CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?) AS CompletedRepairs,
                ISNULL((SELECT SUM([TotalAmountINR]) FROM [dbo].[Invoices]
                 WHERE CAST([IssuedAt] AS DATE) BETWEEN ? AND ?), 0) AS TotalInvoiceRevenue,
                ISNULL((SELECT SUM([TotalAmountINR]) FROM [dbo].[Invoices]
                 WHERE CAST([IssuedAt] AS DATE) BETWEEN ? AND ?), 0) AS PrevInvoiceRevenue,
                ISNULL((SELECT SUM([TotalAmountINR] - [PaidAmountINR]) FROM [dbo].[Invoices]
                 WHERE CAST([IssuedAt] AS DATE) BETWEEN ? AND ?), 0) AS OutstandingInvoiceAmount,
                (SELECT AVG(CAST(DATEDIFF(HOUR, sr.[RequestedAt], rj.[CompletedAt]) AS FLOAT) / 24.0)
                 FROM [dbo].[RepairJobs] rj
                 INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
                 WHERE rj.[JobStatus] = 'Completed'
                   AND rj.[CompletedAt] IS NOT NULL
                   AND CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?) AS AvgTurnaroundDays
            """,
            (
                start_date, end_date,
                prev_start, prev_end,
                start_date, end_date,
                start_date, end_date,
                start_date, end_date,
                prev_start, prev_end,
                start_date, end_date,
                start_date, end_date,
            ),
        )
    else:
        df = fetch_df(
            """
            SELECT
                (SELECT COUNT(*) FROM [dbo].[Customers]) AS TotalCustomers,
                (SELECT COUNT(*) FROM [dbo].[Products]) AS TotalProducts,
                (SELECT COUNT(*) FROM [dbo].[ServiceRequests]) AS TotalServiceRequests,
                (SELECT COUNT(*) FROM [dbo].[RepairJobs] WHERE [JobStatus] IN ('Pending', 'Diagnosing', 'Repairing')) AS PendingRepairs,
                (SELECT COUNT(*) FROM [dbo].[RepairJobs] WHERE [JobStatus] = 'Completed') AS CompletedRepairs,
                ISNULL((SELECT SUM([TotalAmountINR]) FROM [dbo].[Invoices]), 0) AS TotalInvoiceRevenue,
                ISNULL((SELECT SUM([TotalAmountINR] - [PaidAmountINR]) FROM [dbo].[Invoices]), 0) AS OutstandingInvoiceAmount,
                (SELECT AVG(CAST(DATEDIFF(HOUR, sr.[RequestedAt], rj.[CompletedAt]) AS FLOAT) / 24.0)
                 FROM [dbo].[RepairJobs] rj
                 INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
                 WHERE rj.[JobStatus] = 'Completed'
                   AND rj.[CompletedAt] IS NOT NULL) AS AvgTurnaroundDays
            """
        )

    if df.empty:
        return {
            "TotalCustomers": 0,
            "TotalProducts": 0,
            "TotalServiceRequests": 0,
            "PrevServiceRequests": 0,
            "PendingRepairs": 0,
            "CompletedRepairs": 0,
            "TotalInvoiceRevenue": 0.0,
            "PrevInvoiceRevenue": 0.0,
            "OutstandingInvoiceAmount": 0.0,
            "AvgTurnaroundDays": None,
        }
    return df.iloc[0].to_dict()


def get_repair_status_distribution(start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
    if start_date is not None and end_date is not None:
        return fetch_df(
            """
            SELECT
                rj.[JobStatus],
                COUNT(*) AS JobCount
            FROM [dbo].[RepairJobs] rj
            INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
            WHERE CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?
            GROUP BY rj.[JobStatus]
            ORDER BY JobCount DESC
            """,
            (start_date, end_date),
        )
    return fetch_df(
        """
        SELECT
            [JobStatus],
            COUNT(*) AS JobCount
        FROM [dbo].[RepairJobs]
        GROUP BY [JobStatus]
        ORDER BY JobCount DESC
        """
    )


def get_monthly_revenue(start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
    if start_date is not None and end_date is not None:
        return fetch_df(
            """
            SELECT
                DATEFROMPARTS(YEAR([IssuedAt]), MONTH([IssuedAt]), 1) AS BillingMonth,
                SUM([SubtotalINR]) AS SubtotalINR,
                SUM([GSTAmountINR]) AS GSTAmountINR,
                SUM([TotalAmountINR]) AS TotalRevenueINR,
                SUM([PaidAmountINR]) AS CollectedINR
            FROM [dbo].[Invoices]
            WHERE CAST([IssuedAt] AS DATE) BETWEEN ? AND ?
            GROUP BY DATEFROMPARTS(YEAR([IssuedAt]), MONTH([IssuedAt]), 1)
            ORDER BY BillingMonth
            """,
            (start_date, end_date),
        )
    return fetch_df(
        """
        SELECT
            DATEFROMPARTS(YEAR([IssuedAt]), MONTH([IssuedAt]), 1) AS BillingMonth,
            SUM([SubtotalINR]) AS SubtotalINR,
            SUM([GSTAmountINR]) AS GSTAmountINR,
            SUM([TotalAmountINR]) AS TotalRevenueINR,
            SUM([PaidAmountINR]) AS CollectedINR
        FROM [dbo].[Invoices]
        GROUP BY DATEFROMPARTS(YEAR([IssuedAt]), MONTH([IssuedAt]), 1)
        ORDER BY BillingMonth
        """
    )


def get_requests_trend(start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
    """Monthly volume of incoming service requests."""
    if start_date is not None and end_date is not None:
        return fetch_df(
            """
            SELECT
                DATEFROMPARTS(YEAR([RequestedAt]), MONTH([RequestedAt]), 1) AS RequestMonth,
                COUNT(*) AS RequestCount
            FROM [dbo].[ServiceRequests]
            WHERE CAST([RequestedAt] AS DATE) BETWEEN ? AND ?
            GROUP BY DATEFROMPARTS(YEAR([RequestedAt]), MONTH([RequestedAt]), 1)
            ORDER BY RequestMonth
            """,
            (start_date, end_date),
        )
    return fetch_df(
        """
        SELECT
            DATEFROMPARTS(YEAR([RequestedAt]), MONTH([RequestedAt]), 1) AS RequestMonth,
            COUNT(*) AS RequestCount
        FROM [dbo].[ServiceRequests]
        GROUP BY DATEFROMPARTS(YEAR([RequestedAt]), MONTH([RequestedAt]), 1)
        ORDER BY RequestMonth
        """
    )


def get_top_product_categories(
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 5,
) -> pd.DataFrame:
    """Top product categories by number of service requests."""
    if start_date is not None and end_date is not None:
        return fetch_df(
            f"""
            SELECT TOP ({int(limit)})
                ISNULL(p.[DeviceCategory], N'Uncategorized') AS CategoryName,
                COUNT(sr.[RequestID]) AS RequestCount
            FROM [dbo].[ServiceRequests] sr
            INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
            WHERE CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?
            GROUP BY ISNULL(p.[DeviceCategory], N'Uncategorized')
            ORDER BY RequestCount DESC, CategoryName ASC
            """,
            (start_date, end_date),
        )
    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            ISNULL(p.[DeviceCategory], N'Uncategorized') AS CategoryName,
            COUNT(sr.[RequestID]) AS RequestCount
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        GROUP BY ISNULL(p.[DeviceCategory], N'Uncategorized')
        ORDER BY RequestCount DESC, CategoryName ASC
        """
    )


def get_technician_performance(start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
    if start_date is not None and end_date is not None:
        return fetch_df(
            """
            SELECT
                t.[TechnicianID],
                t.[FullName] AS TechnicianName,
                t.[Specialization],
                COUNT(rj.[JobID]) AS TotalJobs,
                SUM(CASE WHEN rj.[JobStatus] = 'Completed' THEN 1 ELSE 0 END) AS CompletedJobs,
                ISNULL(SUM(rj.[LabourChargeINR]), 0) AS LabourRevenueINR
            FROM [dbo].[Technicians] t
            LEFT JOIN [dbo].[RepairJobs] rj ON t.[TechnicianID] = rj.[TechnicianID]
            LEFT JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
            WHERE sr.[RequestID] IS NULL OR CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?
            GROUP BY t.[TechnicianID], t.[FullName], t.[Specialization]
            ORDER BY LabourRevenueINR DESC, CompletedJobs DESC, t.[FullName]
            """,
            (start_date, end_date),
        )
    return fetch_df(
        """
        SELECT
            t.[TechnicianID],
            t.[FullName] AS TechnicianName,
            t.[Specialization],
            COUNT(rj.[JobID]) AS TotalJobs,
            SUM(CASE WHEN rj.[JobStatus] = 'Completed' THEN 1 ELSE 0 END) AS CompletedJobs,
            ISNULL(SUM(rj.[LabourChargeINR]), 0) AS LabourRevenueINR
        FROM [dbo].[Technicians] t
        LEFT JOIN [dbo].[RepairJobs] rj ON t.[TechnicianID] = rj.[TechnicianID]
        GROUP BY t.[TechnicianID], t.[FullName], t.[Specialization]
        ORDER BY LabourRevenueINR DESC, CompletedJobs DESC, t.[FullName]
        """
    )


def get_recent_service_requests(
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 8,
) -> pd.DataFrame:
    """Fetches recent service requests with customer, product, issue, date, and status."""
    if start_date is not None and end_date is not None:
        return fetch_df(
            f"""
            SELECT TOP ({int(limit)})
                sr.[RequestID],
                c.[FullName] AS CustomerName,
                p.[BrandName] + N' ' + p.[ModelName] AS ProductName,
                sr.[ComplaintDescription] AS IssueDescription,
                sr.[RequestedAt] AS RequestDate,
                ISNULL(rj.[JobStatus], sr.[RequestStatus]) AS Status
            FROM [dbo].[ServiceRequests] sr
            INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
            INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
            LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
            WHERE CAST(sr.[RequestedAt] AS DATE) BETWEEN ? AND ?
            ORDER BY sr.[RequestedAt] DESC, sr.[RequestID] DESC
            """,
            (start_date, end_date),
        )
    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            sr.[RequestID],
            c.[FullName] AS CustomerName,
            p.[BrandName] + N' ' + p.[ModelName] AS ProductName,
            sr.[ComplaintDescription] AS IssueDescription,
            sr.[RequestedAt] AS RequestDate,
            ISNULL(rj.[JobStatus], sr.[RequestStatus]) AS Status
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        ORDER BY sr.[RequestedAt] DESC, sr.[RequestID] DESC
        """
    )


def get_low_stock_parts(threshold: int | None = 10, limit: int = 7) -> pd.DataFrame:
    """Lists spare parts below a threshold (or at/below ReorderLevel if threshold is None)."""
    if threshold is not None:
        return fetch_df(
            f"""
            SELECT TOP ({int(limit)})
                [PartID],
                [PartCode],
                [PartName],
                [CompatibleCategory],
                [StockQuantity],
                [ReorderLevel]
            FROM [dbo].[SpareParts]
            WHERE [StockQuantity] < ?
            ORDER BY [StockQuantity] ASC, [PartName] ASC
            """,
            (int(threshold),),
        )

    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            [PartID],
            [PartCode],
            [PartName],
            [CompatibleCategory],
            [StockQuantity],
            [ReorderLevel]
        FROM [dbo].[SpareParts]
        WHERE [StockQuantity] <= [ReorderLevel]
        ORDER BY [StockQuantity] ASC, [PartName] ASC
        """
    )


def get_unpaid_invoices(
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 5,
) -> pd.DataFrame:
    """Top unpaid/partially paid invoices by remaining balance and age in days."""
    if start_date is not None and end_date is not None:
        return fetch_df(
            f"""
            SELECT TOP ({int(limit)})
                inv.[InvoiceID],
                inv.[InvoiceNumber],
                c.[FullName] AS CustomerName,
                CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS OutstandingBalance,
                DATEDIFF(DAY, inv.[IssuedAt], GETDATE()) AS AgeDays,
                inv.[PaymentStatus]
            FROM [dbo].[Invoices] inv
            INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
            INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
            INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
            INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
            WHERE (inv.[TotalAmountINR] - inv.[PaidAmountINR]) > 0
              AND CAST(inv.[IssuedAt] AS DATE) BETWEEN ? AND ?
            ORDER BY OutstandingBalance DESC, inv.[IssuedAt] ASC
            """,
            (start_date, end_date),
        )
    return fetch_df(
        f"""
        SELECT TOP ({int(limit)})
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            c.[FullName] AS CustomerName,
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS OutstandingBalance,
            DATEDIFF(DAY, inv.[IssuedAt], GETDATE()) AS AgeDays,
            inv.[PaymentStatus]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE (inv.[TotalAmountINR] - inv.[PaidAmountINR]) > 0
        ORDER BY OutstandingBalance DESC, inv.[IssuedAt] ASC
        """
    )


def get_customers(search: str = "") -> pd.DataFrame:
    if search.strip():
        pattern = f"%{search.strip()}%"
        return fetch_df(
            """
            SELECT
                [CustomerID], [FullName], [PhoneNumber], [Email],
                [City], [StateName], [StreetAddress], [GSTIN], [CreatedAt]
            FROM [dbo].[Customers]
            WHERE [FullName] LIKE ? OR [PhoneNumber] LIKE ? OR [Email] LIKE ? OR [City] LIKE ?
            ORDER BY [CustomerID] DESC
            """,
            (pattern, pattern, pattern, pattern),
        )
    return fetch_df(
        """
        SELECT
            [CustomerID], [FullName], [PhoneNumber], [Email],
            [City], [StateName], [StreetAddress], [GSTIN], [CreatedAt]
        FROM [dbo].[Customers]
        ORDER BY [CustomerID] DESC
        """
    )


def get_customer_products_detail(customer_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            [ProductID], [DeviceCategory], [BrandName], [ModelName],
            [SerialNumber], [PurchaseDate], [WarrantyExpiryDate]
        FROM [dbo].[Products]
        WHERE [CustomerID] = ?
        ORDER BY [ProductID] DESC
        """,
        (customer_id,),
    )


def get_customer_service_requests(customer_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            sr.[RequestID],
            sr.[RequestedAt],
            p.[ProductID],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            sr.[ComplaintDescription],
            sr.[PriorityLevel],
            sr.[RequestStatus]
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        WHERE p.[CustomerID] = ?
        ORDER BY sr.[RequestedAt] DESC
        """,
        (customer_id,),
    )


def get_customer_invoices_and_parts(customer_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[IssuedAt],
            rj.[JobID],
            t.[FullName] AS TechnicianName,
            p.[BrandName] + N' ' + p.[ModelName] AS ProductName,
            ISNULL(STRING_AGG(sp.[PartName] + N' (x' + CAST(rp.[QuantityUsed] AS NVARCHAR(10)) + N')', N', '), N'No Parts') AS PartsUsed,
            inv.[SubtotalINR],
            inv.[GSTAmountINR],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS OutstandingINR,
            inv.[PaymentStatus]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[RepairParts] rp ON rj.[JobID] = rp.[JobID]
        LEFT JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE p.[CustomerID] = ?
        GROUP BY
            inv.[InvoiceID], inv.[InvoiceNumber], inv.[IssuedAt], rj.[JobID],
            t.[FullName], p.[BrandName], p.[ModelName],
            inv.[SubtotalINR], inv.[GSTAmountINR], inv.[TotalAmountINR],
            inv.[PaidAmountINR], inv.[PaymentStatus]
        ORDER BY inv.[IssuedAt] DESC
        """,
        (customer_id,),
    )


def get_customer_repair_history(customer_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            sr.[RequestID],
            sr.[RequestedAt],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            sr.[ComplaintDescription],
            sr.[PriorityLevel],
            sr.[RequestStatus],
            rj.[JobID],
            rj.[JobStatus],
            rj.[LabourChargeINR],
            t.[FullName] AS TechnicianName,
            inv.[InvoiceNumber],
            inv.[TotalAmountINR],
            inv.[PaymentStatus]
        FROM [dbo].[Products] p
        INNER JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE p.[CustomerID] = ?
        ORDER BY sr.[RequestedAt] DESC
        """,
        (customer_id,),
    )


def get_products(serial_search: str = "", brand: str = "All", category: str = "All") -> pd.DataFrame:
    sql = """
        SELECT
            p.[ProductID],
            p.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[PhoneNumber] AS CustomerPhone,
            c.[City] AS CustomerCity,
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            p.[PurchaseDate],
            p.[WarrantyExpiryDate]
        FROM [dbo].[Products] p
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1
    """
    params: list[object] = []
    if serial_search.strip():
        sql += " AND p.[SerialNumber] LIKE ?"
        params.append(f"%{serial_search.strip()}%")
    if brand != "All":
        sql += " AND p.[BrandName] = ?"
        params.append(brand)
    if category != "All":
        sql += " AND p.[DeviceCategory] = ?"
        params.append(category)
    sql += " ORDER BY p.[ProductID] DESC"
    return fetch_df(sql, params)


def get_product_owner_detail(product_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            c.[CustomerID], c.[FullName], c.[PhoneNumber], c.[Email],
            c.[City], c.[StateName], c.[StreetAddress], c.[GSTIN]
        FROM [dbo].[Customers] c
        INNER JOIN [dbo].[Products] p ON c.[CustomerID] = p.[CustomerID]
        WHERE p.[ProductID] = ?
        """,
        (product_id,),
    )


def get_product_parts_and_invoices(product_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            sr.[RequestID],
            rj.[JobID],
            rj.[JobStatus],
            t.[FullName] AS TechnicianName,
            sp.[PartCode],
            sp.[PartName],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            inv.[InvoiceNumber],
            inv.[TotalAmountINR],
            inv.[PaymentStatus]
        FROM [dbo].[ServiceRequests] sr
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[RepairParts] rp ON rj.[JobID] = rp.[JobID]
        LEFT JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE sr.[ProductID] = ?
        ORDER BY sr.[RequestID] DESC
        """,
        (product_id,),
    )


def get_product_repair_history(product_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            sr.[RequestID],
            sr.[RequestedAt],
            sr.[ComplaintDescription],
            sr.[PriorityLevel],
            sr.[RequestStatus],
            rj.[JobID],
            rj.[DiagnosisNotes],
            rj.[RepairNotes],
            rj.[JobStatus],
            rj.[LabourChargeINR],
            t.[FullName] AS TechnicianName,
            inv.[InvoiceNumber],
            inv.[TotalAmountINR],
            inv.[PaymentStatus]
        FROM [dbo].[ServiceRequests] sr
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE sr.[ProductID] = ?
        ORDER BY sr.[RequestedAt] DESC
        """,
        (product_id,),
    )


def get_customer_products(customer_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT [ProductID], [DeviceCategory], [BrandName], [ModelName], [SerialNumber]
        FROM [dbo].[Products]
        WHERE [CustomerID] = ?
        ORDER BY [ProductID] DESC
        """,
        (customer_id,),
    )


def get_service_requests(status_filter: str = "All", priority_filter: str = "All") -> pd.DataFrame:
    sql = """
        SELECT
            sr.[RequestID],
            sr.[RequestedAt],
            c.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[PhoneNumber] AS CustomerPhone,
            c.[City] AS CustomerCity,
            p.[ProductID],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            sr.[ComplaintDescription],
            sr.[PriorityLevel],
            sr.[RequestStatus]
        FROM [dbo].[ServiceRequests] sr
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE 1=1
    """
    params: list[object] = []
    if status_filter != "All":
        sql += " AND sr.[RequestStatus] = ?"
        params.append(status_filter)
    if priority_filter != "All":
        sql += " AND sr.[PriorityLevel] = ?"
        params.append(priority_filter)
    sql += " ORDER BY sr.[RequestID] DESC"
    return fetch_df(sql, params)


def get_request_linked_jobs_and_invoices(request_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            rj.[JobID],
            rj.[JobStatus],
            rj.[AssignedAt],
            rj.[CompletedAt],
            rj.[LabourChargeINR],
            t.[TechnicianID],
            t.[FullName] AS TechnicianName,
            t.[Specialization],
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            inv.[PaymentStatus]
        FROM [dbo].[RepairJobs] rj
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE rj.[RequestID] = ?
        ORDER BY rj.[JobID] DESC
        """,
        (request_id,),
    )


def get_technicians(search: str = "", specialization: str = "All") -> pd.DataFrame:
    sql = """
        SELECT
            [TechnicianID], [FullName], [PhoneNumber], [Specialization],
            [ExperienceYears], [AvailabilityStatus], [CreatedAt]
        FROM [dbo].[Technicians]
        WHERE 1=1
    """
    params: list[object] = []
    if search.strip():
        sql += " AND ([FullName] LIKE ? OR [PhoneNumber] LIKE ?)"
        pat = f"%{search.strip()}%"
        params.extend([pat, pat])
    if specialization != "All":
        sql += " AND [Specialization] = ?"
        params.append(specialization)
    sql += " ORDER BY [TechnicianID] DESC"
    return fetch_df(sql, params)


def get_technician_jobs(technician_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            rj.[JobID],
            rj.[RequestID],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            c.[FullName] AS CustomerName,
            c.[City] AS CustomerCity,
            rj.[AssignedAt],
            rj.[CompletedAt],
            rj.[LabourChargeINR],
            rj.[JobStatus],
            inv.[InvoiceNumber],
            inv.[TotalAmountINR],
            inv.[PaymentStatus],
            rj.[DiagnosisNotes],
            rj.[RepairNotes]
        FROM [dbo].[RepairJobs] rj
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE rj.[TechnicianID] = ?
        ORDER BY rj.[JobID] DESC
        """,
        (technician_id,),
    )


def get_technician_parts_used(technician_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            rj.[JobID],
            sp.[PartCode],
            sp.[PartName],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2)) AS LineSubtotalINR
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE rj.[TechnicianID] = ?
        ORDER BY rj.[JobID] DESC
        """,
        (technician_id,),
    )


def get_repair_jobs(status_filter: str = "All") -> pd.DataFrame:
    sql = """
        SELECT
            rj.[JobID],
            rj.[RequestID],
            c.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[PhoneNumber] AS CustomerPhone,
            p.[ProductID],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            t.[TechnicianID],
            t.[FullName] AS TechnicianName,
            t.[Specialization],
            sr.[ComplaintDescription],
            sr.[PriorityLevel],
            rj.[DiagnosisNotes],
            rj.[RepairNotes],
            rj.[AssignedAt],
            rj.[CompletedAt],
            rj.[LabourChargeINR],
            rj.[JobStatus]
        FROM [dbo].[RepairJobs] rj
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE 1=1
    """
    params: list[object] = []
    if status_filter != "All":
        sql += " AND rj.[JobStatus] = ?"
        params.append(status_filter)
    sql += " ORDER BY rj.[JobID] DESC"
    return fetch_df(sql, params)


def get_job_invoice_detail(job_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            [InvoiceID], [InvoiceNumber], [IssuedAt], [SubtotalINR],
            [GSTAmountINR], [TotalAmountINR], [PaidAmountINR],
            CAST([TotalAmountINR] - [PaidAmountINR] AS DECIMAL(12,2)) AS OutstandingINR,
            [PaymentStatus]
        FROM [dbo].[Invoices]
        WHERE [JobID] = ?
        """,
        (job_id,),
    )


def get_spare_parts(search: str = "", category: str = "All", low_stock_only: bool = False) -> pd.DataFrame:
    sql = """
        SELECT
            [PartID], [PartCode], [PartName], [CompatibleCategory],
            [UnitPriceINR], [GSTRatePercent], [StockQuantity], [ReorderLevel],
            CASE WHEN [StockQuantity] <= [ReorderLevel] THEN 'Low Stock' ELSE 'OK' END AS StockStatus
        FROM [dbo].[SpareParts]
        WHERE 1=1
    """
    params: list[object] = []
    if search.strip():
        sql += " AND ([PartCode] LIKE ? OR [PartName] LIKE ?)"
        pat = f"%{search.strip()}%"
        params.extend([pat, pat])
    if category != "All":
        sql += " AND [CompatibleCategory] = ?"
        params.append(category)
    if low_stock_only:
        sql += " AND [StockQuantity] <= [ReorderLevel]"
    sql += " ORDER BY [PartID] DESC"
    return fetch_df(sql, params)


def get_part_linked_jobs_and_customers(part_id: int) -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            rp.[RepairPartID],
            rj.[JobID],
            rj.[JobStatus],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            rp.[GSTRatePercent],
            t.[FullName] AS TechnicianName,
            c.[FullName] AS CustomerName,
            p.[BrandName] + N' ' + p.[ModelName] AS ProductName,
            inv.[InvoiceNumber],
            inv.[PaymentStatus]
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[RepairJobs] rj ON rp.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        WHERE rp.[PartID] = ?
        ORDER BY rp.[RepairPartID] DESC
        """,
        (part_id,),
    )


def get_repair_parts_usage(job_id: int | None = None) -> pd.DataFrame:
    if job_id is not None:
        return fetch_df(
            """
            SELECT
                rp.[RepairPartID],
                rp.[JobID],
                rp.[PartID],
                sp.[PartCode],
                sp.[PartName],
                rp.[QuantityUsed],
                rp.[UnitPriceINR],
                rp.[GSTRatePercent],
                CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2)) AS LineSubtotalINR
            FROM [dbo].[RepairParts] rp
            INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
            WHERE rp.[JobID] = ?
            ORDER BY rp.[RepairPartID] DESC
            """,
            (job_id,),
        )
    return fetch_df(
        """
        SELECT
            rp.[RepairPartID],
            rp.[JobID],
            rp.[PartID],
            sp.[PartCode],
            sp.[PartName],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            rp.[GSTRatePercent],
            CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2)) AS LineSubtotalINR
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        ORDER BY rp.[RepairPartID] DESC
        """
    )


def get_job_billing_breakdown(job_id: int) -> dict[str, object]:
    job_df = fetch_df(
        "SELECT [JobID], [LabourChargeINR], [JobStatus] FROM [dbo].[RepairJobs] WHERE [JobID] = ?",
        (job_id,),
    )
    parts_df = fetch_df(
        """
        SELECT
            rp.[RepairPartID],
            sp.[PartCode],
            sp.[PartName],
            rp.[QuantityUsed],
            rp.[UnitPriceINR],
            rp.[GSTRatePercent],
            CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2)) AS PartSubtotalINR,
            CAST(ROUND(rp.[QuantityUsed] * rp.[UnitPriceINR] * rp.[GSTRatePercent] / 100.0, 2) AS DECIMAL(12,2)) AS PartGSTINR
        FROM [dbo].[RepairParts] rp
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE rp.[JobID] = ?
        """,
        (job_id,),
    )
    return {"job": job_df, "parts": parts_df}


def get_invoices(search: str = "", status_filter: str = "All") -> pd.DataFrame:
    sql = """
        SELECT
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[JobID],
            c.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[PhoneNumber] AS CustomerPhone,
            c.[City] AS CustomerCity,
            p.[ProductID],
            p.[DeviceCategory],
            p.[BrandName],
            p.[ModelName],
            p.[SerialNumber],
            t.[FullName] AS TechnicianName,
            inv.[IssuedAt],
            inv.[SubtotalINR],
            inv.[GSTAmountINR],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS OutstandingAmountINR,
            inv.[PaymentStatus]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE 1=1
    """
    params: list[object] = []
    if search.strip():
        sql += " AND (inv.[InvoiceNumber] LIKE ? OR c.[FullName] LIKE ? OR p.[SerialNumber] LIKE ?)"
        pat = f"%{search.strip()}%"
        params.extend([pat, pat, pat])
    if status_filter != "All":
        sql += " AND inv.[PaymentStatus] = ?"
        params.append(status_filter)
    sql += " ORDER BY inv.[InvoiceID] DESC"
    return fetch_df(sql, params)


def get_invoice_full_context(invoice_id: int) -> dict[str, pd.DataFrame]:
    customer_df = fetch_df(
        """
        SELECT DISTINCT
            c.[CustomerID], c.[FullName], c.[PhoneNumber], c.[Email],
            c.[City], c.[StateName], c.[StreetAddress], c.[GSTIN]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE inv.[InvoiceID] = ?
        """,
        (invoice_id,),
    )
    job_product_df = fetch_df(
        """
        SELECT
            rj.[JobID], rj.[JobStatus], rj.[LabourChargeINR], rj.[DiagnosisNotes], rj.[RepairNotes],
            t.[FullName] AS TechnicianName, t.[Specialization],
            p.[ProductID], p.[DeviceCategory], p.[BrandName], p.[ModelName], p.[SerialNumber],
            sr.[RequestID], sr.[ComplaintDescription]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Technicians] t ON rj.[TechnicianID] = t.[TechnicianID]
        WHERE inv.[InvoiceID] = ?
        """,
        (invoice_id,),
    )
    parts_df = fetch_df(
        """
        SELECT
            sp.[PartCode], sp.[PartName], rp.[QuantityUsed], rp.[UnitPriceINR], rp.[GSTRatePercent],
            CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2)) AS LineSubtotalINR
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairParts] rp ON inv.[JobID] = rp.[JobID]
        INNER JOIN [dbo].[SpareParts] sp ON rp.[PartID] = sp.[PartID]
        WHERE inv.[InvoiceID] = ?
        """,
        (invoice_id,),
    )
    return {
        "customer": customer_df,
        "job_product": job_product_df,
        "parts": parts_df,
    }


def get_report_customer_repairs() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            c.[CustomerID],
            c.[FullName] AS CustomerName,
            c.[City],
            COUNT(DISTINCT p.[ProductID]) AS RegisteredProducts,
            COUNT(sr.[RequestID]) AS ServiceRequests,
            COUNT(rj.[JobID]) AS RepairJobs,
            ISNULL(SUM(inv.[TotalAmountINR]), 0) AS TotalBilledINR
        FROM [dbo].[Customers] c
        LEFT JOIN [dbo].[Products] p ON c.[CustomerID] = p.[CustomerID]
        LEFT JOIN [dbo].[ServiceRequests] sr ON p.[ProductID] = sr.[ProductID]
        LEFT JOIN [dbo].[RepairJobs] rj ON sr.[RequestID] = rj.[RequestID]
        LEFT JOIN [dbo].[Invoices] inv ON rj.[JobID] = inv.[JobID]
        GROUP BY c.[CustomerID], c.[FullName], c.[City]
        ORDER BY TotalBilledINR DESC, RepairJobs DESC
        """
    )


def get_report_spare_parts_usage() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            sp.[PartID],
            sp.[PartCode],
            sp.[PartName],
            sp.[CompatibleCategory],
            sp.[StockQuantity] AS CurrentStock,
            COUNT(rp.[RepairPartID]) AS JobsCount,
            ISNULL(SUM(rp.[QuantityUsed]), 0) AS TotalQuantityUsed,
            ISNULL(SUM(CAST(rp.[QuantityUsed] * rp.[UnitPriceINR] AS DECIMAL(12,2))), 0) AS TotalPartValueINR
        FROM [dbo].[SpareParts] sp
        LEFT JOIN [dbo].[RepairParts] rp ON sp.[PartID] = rp.[PartID]
        GROUP BY sp.[PartID], sp.[PartCode], sp.[PartName], sp.[CompatibleCategory], sp.[StockQuantity]
        ORDER BY TotalQuantityUsed DESC, TotalPartValueINR DESC
        """
    )


def get_report_unpaid_invoices() -> pd.DataFrame:
    return fetch_df(
        """
        SELECT
            inv.[InvoiceID],
            inv.[InvoiceNumber],
            inv.[JobID],
            c.[FullName] AS CustomerName,
            c.[PhoneNumber],
            inv.[IssuedAt],
            inv.[TotalAmountINR],
            inv.[PaidAmountINR],
            CAST(inv.[TotalAmountINR] - inv.[PaidAmountINR] AS DECIMAL(12,2)) AS OutstandingINR,
            inv.[PaymentStatus]
        FROM [dbo].[Invoices] inv
        INNER JOIN [dbo].[RepairJobs] rj ON inv.[JobID] = rj.[JobID]
        INNER JOIN [dbo].[ServiceRequests] sr ON rj.[RequestID] = sr.[RequestID]
        INNER JOIN [dbo].[Products] p ON sr.[ProductID] = p.[ProductID]
        INNER JOIN [dbo].[Customers] c ON p.[CustomerID] = c.[CustomerID]
        WHERE inv.[PaymentStatus] IN ('Unpaid', 'Partially Paid')
        ORDER BY OutstandingINR DESC, inv.[IssuedAt] ASC
        """
    )