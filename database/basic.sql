USE [ServiceRepairDB];
GO

SELECT TOP (5)
    RequestID,
    ProductID,
    PriorityLevel,
    RequestStatus,
    RequestedAt,
    ComplaintDescription
FROM [dbo].[ServiceRequests]
WHERE PriorityLevel IN ('Urgent', 'High')
  AND RequestStatus IN ('Open', 'Assigned', 'In Progress')
ORDER BY RequestedAt DESC;




SELECT TOP (5)
    c.FullName AS CustomerName,
    c.City,
    p.DeviceCategory,
    p.BrandName,
    t.FullName AS TechnicianName,
    rj.JobStatus,
    inv.InvoiceNumber,
    inv.TotalAmountINR,
    inv.PaymentStatus
FROM [dbo].[Invoices] inv
INNER JOIN [dbo].[RepairJobs] rj
    ON inv.JobID = rj.JobID
INNER JOIN [dbo].[ServiceRequests] sr
    ON rj.RequestID = sr.RequestID
INNER JOIN [dbo].[Products] p
    ON sr.ProductID = p.ProductID
INNER JOIN [dbo].[Customers] c
    ON p.CustomerID = c.CustomerID
INNER JOIN [dbo].[Technicians] t
    ON rj.TechnicianID = t.TechnicianID
ORDER BY inv.InvoiceID ASC;



SELECT
    PaymentStatus,
    COUNT(*) AS InvoiceCount,
    SUM(SubtotalINR) AS TotalSubtotalINR,
    SUM(GSTAmountINR) AS TotalGSTCollectedINR,
    SUM(TotalAmountINR) AS TotalBilledINR,
    SUM(PaidAmountINR) AS TotalReceivedINR,
    SUM(TotalAmountINR - PaidAmountINR) AS BalanceDueINR,
    CAST(AVG(TotalAmountINR) AS DECIMAL(12,2)) AS AvgInvoiceValueINR
FROM [dbo].[Invoices]
GROUP BY PaymentStatus
ORDER BY PaymentStatus;


SELECT TOP (5)
    sp.PartCode,
    sp.PartName,
    sp.CompatibleCategory,
    sp.UnitPriceINR,
    sp.StockQuantity
FROM [dbo].[SpareParts] sp
WHERE sp.UnitPriceINR > (
    SELECT AVG(sub.UnitPriceINR)
    FROM [dbo].[SpareParts] sub
    WHERE sub.CompatibleCategory = sp.CompatibleCategory
)
ORDER BY sp.CompatibleCategory, sp.UnitPriceINR DESC;



BEGIN TRANSACTION;

-- Example: Customer pays an additional INR 500.00 on an Unpaid invoice (say InvoiceID = 3)
UPDATE [dbo].[Invoices]
SET
    PaidAmountINR = CASE
        WHEN PaidAmountINR + 500.00 >= TotalAmountINR THEN TotalAmountINR
        ELSE PaidAmountINR + 500.00
    END,
    PaymentStatus = CASE
        WHEN PaidAmountINR + 500.00 >= TotalAmountINR THEN 'Paid'
        ELSE 'Partially Paid'
    END
WHERE InvoiceID = 3
  AND PaymentStatus <> 'Paid';

SELECT
    InvoiceID,
    InvoiceNumber,
    SubtotalINR,
    GSTAmountINR,
    TotalAmountINR,
    PaidAmountINR,
    PaymentStatus
FROM [dbo].[Invoices]
WHERE InvoiceID = 3;

COMMIT TRANSACTION;
GO





BEGIN TRANSACTION;

-- Only deletes service requests marked 'Cancelled' that have NO RepairJobs (and therefore no Invoices)
DELETE FROM [dbo].[ServiceRequests]
WHERE RequestStatus = 'Cancelled'
  AND RequestID NOT IN (
      SELECT DISTINCT RequestID
      FROM [dbo].[RepairJobs]
  );

SELECT @@ROWCOUNT AS DeletedCancelledRequestsWithoutJobs;

-- Roll back in a report/test run if you want to keep all 200 seeded rows intact
ROLLBACK TRANSACTION;
GO