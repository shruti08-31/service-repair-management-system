-- File: database/05_seed_data.sql
-- Purpose: Populate ServiceRepairDB with realistic Indian seed data across all 8 tables.
-- Counts: Customers=150, Products=150, Technicians=100, ServiceRequests=200,
--         RepairJobs=150, SpareParts=150, RepairParts=200, Invoices=150.

USE [ServiceRepairDB];
GO

SET NOCOUNT ON;
BEGIN TRY
    BEGIN TRANSACTION;

    -- 1. Customers (150)
    ;WITH N AS (
        SELECT TOP (150) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    )
    INSERT INTO [dbo].[Customers] ([FullName], [PhoneNumber], [Email], [City], [StateName], [StreetAddress], [GSTIN], [CreatedAt])
    SELECT
        CHOOSE((n % 10) + 1,
            N'Aarav Patel', N'Priya Sharma', N'Rohan Mehta', N'Ananya Joshi', N'Vikram Desai',
            N'Sneha Kulkarni', N'Aditya Verma', N'Kavya Nair', N'Rahul Gupta', N'Pooja Agarwal'
        ) + N' #' + CAST(n AS NVARCHAR(10)),
        CAST(9000000000 + (n * 7919) % 999999999 AS VARCHAR(15)),
        N'customer' + RIGHT(N'000' + CAST(n AS NVARCHAR(10)), 3) + N'@servicecenter.in',
        CHOOSE((n % 7) + 1,
            N'Vadodara', N'Ahmedabad', N'Surat', N'Mumbai', N'Delhi', N'Pune', N'Jaipur'
        ),
        CHOOSE((n % 7) + 1,
            N'Gujarat', N'Gujarat', N'Gujarat', N'Maharashtra', N'Delhi', N'Maharashtra', N'Rajasthan'
        ),
        CAST(100 + n AS NVARCHAR(10)) + N', MG Road, Sector ' + CAST((n % 20) + 1 AS NVARCHAR(5)),
        CASE WHEN n % 12 = 0 THEN RIGHT(N'00' + CAST((n % 37) + 1 AS VARCHAR(2)), 2) + N'AABCS' + RIGHT(N'0000' + CAST(n AS VARCHAR(4)), 4) + N'K1Z5' ELSE NULL END,
        DATEADD(DAY, -300 + n, CAST(SYSUTCDATETIME() AS DATETIME2(0)))
    FROM N;

    -- 2. Technicians (100)
    ;WITH N AS (
        SELECT TOP (100) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    )
    INSERT INTO [dbo].[Technicians] ([FullName], [PhoneNumber], [Specialization], [ExperienceYears], [AvailabilityStatus], [CreatedAt])
    SELECT
        CHOOSE((n % 10) + 1,
            N'Suresh Yadav', N'Mahesh Chauhan', N'Deepak Tiwari', N'Nikhil Rathore', N'Kiran Bhatia',
            N'Manish Trivedi', N'Gaurav Kapoor', N'Harsh Malhotra', N'Rajesh Pandey', N'Arjun Iyer'
        ) + N' Tech-' + CAST(n AS NVARCHAR(10)),
        CAST(8000000000 + (n * 6571) % 999999999 AS VARCHAR(15)),
        CHOOSE((n % 5) + 1,
            N'Laptop & Mobile',
            N'Television & Display',
            N'Refrigeration & AC',
            N'Washing Machine & Kitchen',
            N'General Electronics'
        ),
        1 + (n % 15),
        CHOOSE((n % 4) + 1, N'Available', N'Busy', N'On Leave', N'Available'),
        DATEADD(DAY, -365 + n * 2, CAST(SYSUTCDATETIME() AS DATETIME2(0)))
    FROM N;

    -- 3. SpareParts (150)
    ;WITH N AS (
        SELECT TOP (150) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    )
    INSERT INTO [dbo].[SpareParts] ([PartCode], [PartName], [CompatibleCategory], [UnitPriceINR], [GSTRatePercent], [StockQuantity], [ReorderLevel])
    SELECT
        N'PRT-' + RIGHT(N'0000' + CAST(n AS NVARCHAR(10)), 4),
        CHOOSE((n % 9) + 1,
            N'Laptop Li-Ion Battery',
            N'NVMe 512GB SSD',
            N'8GB DDR4 RAM Module',
            N'Mobile AMOLED Display',
            N'USB-C Charging Port Assembly',
            N'Laptop Backlit Keyboard',
            N'Washing Machine Drum Motor',
            N'Refrigerator Inverter Compressor',
            N'Switch Mode Power Supply'
        ) + N' - Model ' + CAST((n % 25) + 1 AS NVARCHAR(10)),
        CHOOSE((n % 9) + 1,
            N'Laptop', N'Laptop', N'Laptop', N'Mobile Phone', N'Mobile Phone',
            N'Laptop', N'Washing Machine', N'Refrigerator', N'Television'
        ),
        CAST(550.00 + ((n * 195) % 6500) AS DECIMAL(10,2)),
        CASE WHEN (n % 9) IN (7, 8) THEN CAST(28.00 AS DECIMAL(5,2)) ELSE CAST(18.00 AS DECIMAL(5,2)) END,
        15 + ((n * 7) % 40),
        5 + (n % 8)
    FROM N;

    -- 4. Products (150)
    ;WITH N AS (
        SELECT TOP (150) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    )
    INSERT INTO [dbo].[Products] ([CustomerID], [DeviceCategory], [BrandName], [ModelName], [SerialNumber], [PurchaseDate], [WarrantyExpiryDate])
    SELECT
        ((n - 1) % 150) + 1,
        CHOOSE((n % 8) + 1,
            N'Laptop', N'Mobile Phone', N'Television', N'Refrigerator',
            N'Washing Machine', N'Microwave', N'Air Conditioner', N'Other'
        ),
        CHOOSE((n % 8) + 1,
            N'Dell', N'Apple', N'Sony', N'LG',
            N'Whirlpool', N'Samsung', N'HP', N'Lenovo'
        ),
        CHOOSE((n % 8) + 1,
            N'Inspiron 15-3520', N'iPhone 15 128GB', N'Bravia 55X74L', N'GL-T292RPZY',
            N'Stainwash 8kg', N'MC28T5026VK', N'Split Inverter 1.5T', N'ThinkPad E14'
        ),
        N'SER-IN-' + RIGHT(N'00000' + CAST(n AS NVARCHAR(10)), 5),
        DATEADD(DAY, -700 + (n * 3), CAST(SYSUTCDATETIME() AS DATE)),
        DATEADD(DAY, -335 + (n * 3), CAST(SYSUTCDATETIME() AS DATE))
    FROM N;

    -- 5. ServiceRequests (200)
    ;WITH N AS (
        SELECT TOP (200) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    )
    INSERT INTO [dbo].[ServiceRequests] ([ProductID], [ComplaintDescription], [RequestedAt], [PriorityLevel], [RequestStatus])
    SELECT
        ((n - 1) % 150) + 1,
        CHOOSE((n % 8) + 1,
            N'Screen cracked with flickering lines after accidental drop.',
            N'Battery drains rapidly and fails to hold charge past 20%.',
            N'Motherboard dead; no power LED response when power button pressed.',
            N'Charging port loose; intermittent charging connection.',
            N'Software OS crash and boot loop during startup.',
            N'Liquid/water spill causing key malfunction and corrosion.',
            N'Washing machine motor makes grinding noise and stops spinning.',
            N'Refrigerator cooling weak; compressor runs continuously without chilling.'
        ),
        DATEADD(HOUR, -3000 + (n * 12), CAST(SYSUTCDATETIME() AS DATETIME2(0))),
        CHOOSE((n % 4) + 1, N'Low', N'Medium', N'High', N'Urgent'),
        CHOOSE((n % 6) + 1, N'Open', N'Assigned', N'In Progress', N'Resolved', N'Closed', N'Cancelled')
    FROM N;

    -- 6. RepairJobs (150)
    ;WITH N AS (
        SELECT TOP (150) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    )
    INSERT INTO [dbo].[RepairJobs] ([RequestID], [TechnicianID], [DiagnosisNotes], [RepairNotes], [AssignedAt], [CompletedAt], [LabourChargeINR], [JobStatus])
    SELECT
        n,
        ((n - 1) % 100) + 1,
        CHOOSE((n % 5) + 1,
            N'Faulty power rail IC and degraded battery cells detected.',
            N'Display panel flex cable and backlight driver fault found.',
            N'Motor bearing wear and drive belt tension issue diagnosed.',
            N'Refrigerant low pressure and defrost sensor fault identified.',
            N'Charging jack wear and mainboard power circuit fault found.'
        ),
        CHOOSE((n % 4) + 1,
            N'Replaced faulty module, cleaned board, and completed bench test.',
            N'Installed replacement part, calibrated unit, and verified operation.',
            N'Re-soldered worn contacts, replaced component, and tested load.',
            N'Performed full diagnostic check, replaced part, and cleared fault.'
        ),
        DATEADD(HOUR, -2950 + (n * 12), CAST(SYSUTCDATETIME() AS DATETIME2(0))),
        CASE WHEN n % 3 <> 0 THEN DATEADD(HOUR, -2920 + (n * 12), CAST(SYSUTCDATETIME() AS DATETIME2(0))) ELSE NULL END,
        CAST(400.00 + ((n * 85) % 1600) AS DECIMAL(10,2)),
        CHOOSE((n % 5) + 1, N'Pending', N'Diagnosing', N'Repairing', N'Completed', N'Completed')
    FROM N;

    -- 7. RepairParts (200: first 100 jobs get 1 part each, jobs 1..100 get a second distinct part)
    ;WITH N AS (
        SELECT TOP (200) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    ),
    PartPairs AS (
        SELECT
            n,
            CASE WHEN n <= 100 THEN n ELSE n - 100 END AS JobID,
            CASE WHEN n <= 100 THEN ((n - 1) % 150) + 1 ELSE ((n + 19) % 150) + 1 END AS PartID,
            CASE WHEN n % 4 = 0 THEN 2 ELSE 1 END AS QuantityUsed
        FROM N
    )
    INSERT INTO [dbo].[RepairParts] ([JobID], [PartID], [QuantityUsed], [UnitPriceINR], [GSTRatePercent])
    SELECT
        pp.JobID,
        pp.PartID,
        pp.QuantityUsed,
        sp.UnitPriceINR,
        sp.GSTRatePercent
    FROM PartPairs pp
    INNER JOIN [dbo].[SpareParts] sp ON sp.PartID = pp.PartID;

    -- 8. Invoices (150: one per RepairJob, with exact INR + GST math)
    ;WITH JobTotals AS (
        SELECT
            rj.JobID,
            rj.AssignedAt,
            rj.LabourChargeINR,
            ISNULL(SUM(CAST(rp.QuantityUsed * rp.UnitPriceINR AS DECIMAL(12,2))), CAST(0.00 AS DECIMAL(12,2))) AS PartsSubtotalINR,
            CAST(ROUND(rj.LabourChargeINR * 0.18, 2) AS DECIMAL(12,2))
                + ISNULL(SUM(CAST(ROUND(rp.QuantityUsed * rp.UnitPriceINR * rp.GSTRatePercent / 100.0, 2) AS DECIMAL(12,2))), CAST(0.00 AS DECIMAL(12,2))) AS TotalGSTINR
        FROM [dbo].[RepairJobs] rj
        LEFT JOIN [dbo].[RepairParts] rp ON rp.JobID = rj.JobID
        GROUP BY rj.JobID, rj.AssignedAt, rj.LabourChargeINR
    ),
    Computed AS (
        SELECT
            JobID,
            AssignedAt,
            CAST(LabourChargeINR + PartsSubtotalINR AS DECIMAL(12,2)) AS SubtotalINR,
            CAST(TotalGSTINR AS DECIMAL(12,2)) AS GSTAmountINR,
            CAST(LabourChargeINR + PartsSubtotalINR + TotalGSTINR AS DECIMAL(12,2)) AS TotalAmountINR
        FROM JobTotals
    )
    INSERT INTO [dbo].[Invoices] ([JobID], [InvoiceNumber], [IssuedAt], [SubtotalINR], [GSTAmountINR], [TotalAmountINR], [PaidAmountINR], [PaymentStatus])
    SELECT
        JobID,
        N'INV-2026-' + RIGHT(N'0000' + CAST(JobID AS NVARCHAR(10)), 4),
        DATEADD(DAY, 1, AssignedAt),
        SubtotalINR,
        GSTAmountINR,
        TotalAmountINR,
        CASE
            WHEN JobID % 3 = 1 THEN TotalAmountINR
            WHEN JobID % 3 = 2 THEN CAST(ROUND(TotalAmountINR * 0.50, 2) AS DECIMAL(12,2))
            ELSE CAST(0.00 AS DECIMAL(12,2))
        END AS PaidAmountINR,
        CASE
            WHEN JobID % 3 = 1 THEN 'Paid'
            WHEN JobID % 3 = 2 THEN 'Partially Paid'
            ELSE 'Unpaid'
        END AS PaymentStatus
    FROM Computed;

    COMMIT TRANSACTION;
    PRINT 'All 8 tables populated with realistic Indian seed data.';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO