USE [ServiceRepairDB];
GO

SELECT @@VERSION AS SQLServerVersion;

SELECT
    name AS DatabaseName,
    create_date AS CreatedDate,
    collation_name AS CollationName
FROM sys.databases
WHERE name = N'ServiceRepairDB';



SELECT 'Customers' AS TableName, COUNT(*) AS [RecordCount] FROM [dbo].[Customers]
UNION ALL SELECT 'Products', COUNT(*) FROM [dbo].[Products]
UNION ALL SELECT 'Technicians', COUNT(*) FROM [dbo].[Technicians]
UNION ALL SELECT 'ServiceRequests', COUNT(*) FROM [dbo].[ServiceRequests]
UNION ALL SELECT 'RepairJobs', COUNT(*) FROM [dbo].[RepairJobs]
UNION ALL SELECT 'SpareParts', COUNT(*) FROM [dbo].[SpareParts]
UNION ALL SELECT 'RepairParts', COUNT(*) FROM [dbo].[RepairParts]
UNION ALL SELECT 'Invoices', COUNT(*) FROM [dbo].[Invoices];



SELECT
    OBJECT_NAME(parent_object_id) AS TableName,
    name AS ConstraintName,
    type_desc AS ConstraintType
FROM sys.objects
WHERE type IN ('PK', 'F', 'UQ', 'C', 'D')
  AND OBJECT_SCHEMA_NAME(parent_object_id) = 'dbo'
ORDER BY TableName, type_desc, name;

SELECT TOP 10 * FROM [dbo].[Customers] ORDER BY CustomerID;
SELECT TOP 10 * FROM [dbo].[Products] ORDER BY ProductID;
SELECT TOP 10 * FROM [dbo].[RepairParts] ORDER BY RepairPartID;
SELECT TOP 10 * FROM [dbo].[Invoices] ORDER BY InvoiceID;