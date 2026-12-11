-- File: database/04_create_indexes.sql
-- Purpose: Create non-clustered indexes for foreign keys, status filters, and reporting queries.

USE [ServiceRepairDB];
GO

CREATE NONCLUSTERED INDEX [IX_Products_CustomerID]
    ON [dbo].[Products] ([CustomerID]);
GO

CREATE NONCLUSTERED INDEX [IX_Products_DeviceCategory]
    ON [dbo].[Products] ([DeviceCategory]);
GO

CREATE NONCLUSTERED INDEX [IX_ServiceRequests_ProductID]
    ON [dbo].[ServiceRequests] ([ProductID]);
GO

CREATE NONCLUSTERED INDEX [IX_ServiceRequests_Status_Priority]
    ON [dbo].[ServiceRequests] ([RequestStatus], [PriorityLevel], [RequestedAt]);
GO

CREATE NONCLUSTERED INDEX [IX_RepairJobs_RequestID]
    ON [dbo].[RepairJobs] ([RequestID]);
GO

CREATE NONCLUSTERED INDEX [IX_RepairJobs_TechnicianID]
    ON [dbo].[RepairJobs] ([TechnicianID]);
GO

CREATE NONCLUSTERED INDEX [IX_RepairJobs_Status]
    ON [dbo].[RepairJobs] ([JobStatus]);
GO

CREATE NONCLUSTERED INDEX [IX_RepairParts_PartID]
    ON [dbo].[RepairParts] ([PartID]);
GO

CREATE NONCLUSTERED INDEX [IX_SpareParts_Category]
    ON [dbo].[SpareParts] ([CompatibleCategory]);
GO

CREATE NONCLUSTERED INDEX [IX_Invoices_PaymentStatus_IssuedAt]
    ON [dbo].[Invoices] ([PaymentStatus], [IssuedAt]);
GO

-- Verify non-clustered indexes
SELECT
    OBJECT_NAME(i.object_id) AS TableName,
    i.name AS IndexName,
    i.type_desc AS IndexType,
    COL_NAME(ic.object_id, ic.column_id) AS ColumnName
FROM sys.indexes i
INNER JOIN sys.index_columns ic
    ON i.object_id = ic.object_id
   AND i.index_id = ic.index_id
WHERE i.is_primary_key = 0
  AND i.is_unique_constraint = 0
  AND i.type_desc = 'NONCLUSTERED'
  AND OBJECT_SCHEMA_NAME(i.object_id) = 'dbo'
ORDER BY TableName, IndexName;
GO