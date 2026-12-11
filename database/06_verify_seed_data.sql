-- File: database/06_verify_seed_data.sql
-- Purpose: Comprehensive post-seed verification for ServiceRepairDB.

USE [ServiceRepairDB];
GO

-- 1. Row count per table & total records across all 8 tables
WITH Counts AS (
    SELECT 'Customers' AS TableName, COUNT(*) AS [RecordCount] FROM [dbo].[Customers]
    UNION ALL SELECT 'Products', COUNT(*) FROM [dbo].[Products]
    UNION ALL SELECT 'Technicians', COUNT(*) FROM [dbo].[Technicians]
    UNION ALL SELECT 'ServiceRequests', COUNT(*) FROM [dbo].[ServiceRequests]
    UNION ALL SELECT 'RepairJobs', COUNT(*) FROM [dbo].[RepairJobs]
    UNION ALL SELECT 'SpareParts', COUNT(*) FROM [dbo].[SpareParts]
    UNION ALL SELECT 'RepairParts', COUNT(*) FROM [dbo].[RepairParts]
    UNION ALL SELECT 'Invoices', COUNT(*) FROM [dbo].[Invoices]
)
SELECT
    TableName,
    [RecordCount],
    CASE WHEN [RecordCount] BETWEEN 100 AND 200 THEN 'PASS (100-200)' ELSE 'FAIL' END AS RangeCheck
FROM Counts
UNION ALL
SELECT
    'TOTAL_ALL_8_TABLES',
    SUM([RecordCount]),
    CASE WHEN SUM([RecordCount]) = 1300 THEN 'PASS (1300)' ELSE 'CHECK' END
FROM Counts;
GO

-- 2. Duplicate checks on natural/business unique fields
SELECT
    (SELECT COUNT(*) - COUNT(DISTINCT PhoneNumber) FROM [dbo].[Customers]) AS DupCustomerPhones,
    (SELECT COUNT(*) - COUNT(DISTINCT Email) FROM [dbo].[Customers] WHERE Email IS NOT NULL) AS DupCustomerEmails,
    (SELECT COUNT(*) - COUNT(DISTINCT SerialNumber) FROM [dbo].[Products]) AS DupProductSerials,
    (SELECT COUNT(*) - COUNT(DISTINCT PhoneNumber) FROM [dbo].[Technicians]) AS DupTechnicianPhones,
    (SELECT COUNT(*) - COUNT(DISTINCT PartCode) FROM [dbo].[SpareParts]) AS DupPartCodes,
    (SELECT COUNT(*) - COUNT(DISTINCT InvoiceNumber) FROM [dbo].[Invoices]) AS DupInvoiceNumbers,
    (SELECT COUNT(*) - COUNT(DISTINCT JobID) FROM [dbo].[Invoices]) AS DupInvoiceJobIDs;
GO

-- 3. Foreign-key integrity & missing relationship checks
SELECT
    (SELECT COUNT(*) FROM [dbo].[Products] p WHERE NOT EXISTS (SELECT 1 FROM [dbo].[Customers] c WHERE c.CustomerID = p.CustomerID)) AS InvalidProductCustomerFK,
    (SELECT COUNT(*) FROM [dbo].[ServiceRequests] sr WHERE NOT EXISTS (SELECT 1 FROM [dbo].[Products] p WHERE p.ProductID = sr.ProductID)) AS InvalidRequestProductFK,
    (SELECT COUNT(*) FROM [dbo].[RepairJobs] rj WHERE NOT EXISTS (SELECT 1 FROM [dbo].[ServiceRequests] sr WHERE sr.RequestID = rj.RequestID)) AS InvalidJobRequestFK,
    (SELECT COUNT(*) FROM [dbo].[RepairJobs] rj WHERE NOT EXISTS (SELECT 1 FROM [dbo].[Technicians] t WHERE t.TechnicianID = rj.TechnicianID)) AS InvalidJobTechFK,
    (SELECT COUNT(*) FROM [dbo].[RepairParts] rp WHERE NOT EXISTS (SELECT 1 FROM [dbo].[RepairJobs] rj WHERE rj.JobID = rp.JobID)) AS InvalidRPJobFK,
    (SELECT COUNT(*) FROM [dbo].[RepairParts] rp WHERE NOT EXISTS (SELECT 1 FROM [dbo].[SpareParts] sp WHERE sp.PartID = rp.PartID)) AS InvalidRPPartFK,
    (SELECT COUNT(*) FROM [dbo].[Invoices] i WHERE NOT EXISTS (SELECT 1 FROM [dbo].[RepairJobs] rj WHERE rj.JobID = i.JobID)) AS InvalidInvoiceJobFK;
GO

-- 4. Invalid invoice calculations & payment status consistency check
WITH ExpectedInv AS (
    SELECT
        rj.JobID,
        CAST(rj.LabourChargeINR + ISNULL(SUM(rp.QuantityUsed * rp.UnitPriceINR), 0) AS DECIMAL(12,2)) AS ExpSubtotal,
        CAST(ROUND(rj.LabourChargeINR * 0.18, 2) + ISNULL(SUM(ROUND(rp.QuantityUsed * rp.UnitPriceINR * rp.GSTRatePercent / 100.0, 2)), 0) AS DECIMAL(12,2)) AS ExpGST
    FROM [dbo].[RepairJobs] rj
    LEFT JOIN [dbo].[RepairParts] rp ON rp.JobID = rj.JobID
    GROUP BY rj.JobID, rj.LabourChargeINR
)
SELECT COUNT(*) AS InvalidInvoiceRows
FROM [dbo].[Invoices] i
INNER JOIN ExpectedInv e ON e.JobID = i.JobID
WHERE ABS(i.SubtotalINR - e.ExpSubtotal) > 0.01
   OR ABS(i.GSTAmountINR - e.ExpGST) > 0.01
   OR ABS(i.TotalAmountINR - (i.SubtotalINR + i.GSTAmountINR)) > 0.01
   OR (i.PaymentStatus = 'Paid' AND i.PaidAmountINR <> i.TotalAmountINR)
   OR (i.PaymentStatus = 'Partially Paid' AND (i.PaidAmountINR <= 0 OR i.PaidAmountINR >= i.TotalAmountINR))
   OR (i.PaymentStatus = 'Unpaid' AND i.PaidAmountINR <> 0);
GO

-- 5. Invalid dates & invalid stock/quantity checks
SELECT
    (SELECT COUNT(*) FROM [dbo].[Products] WHERE WarrantyExpiryDate IS NOT NULL AND WarrantyExpiryDate < PurchaseDate) AS InvalidWarrantyDates,
    (SELECT COUNT(*) FROM [dbo].[RepairJobs] WHERE CompletedAt IS NOT NULL AND CompletedAt < AssignedAt) AS InvalidJobDates,
    (SELECT COUNT(*) FROM [dbo].[SpareParts] WHERE StockQuantity < 0 OR ReorderLevel < 0 OR UnitPriceINR < 0) AS InvalidSparePartValues,
    (SELECT COUNT(*) FROM [dbo].[RepairParts] WHERE QuantityUsed <= 0 OR UnitPriceINR < 0) AS InvalidRepairPartValues;
GO