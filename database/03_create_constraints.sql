-- File: database/03_create_constraints.sql
-- Purpose: Add cross-column payment consistency check and audit/inspect all constraints, keys, and relationships.
-- Note: Base PK, FK, UNIQUE, CHECK, and DEFAULT constraints are already defined in 02_create_tables.sql.

USE [ServiceRepairDB];
GO

ALTER TABLE [dbo].[Invoices]
ADD CONSTRAINT [CK_Invoices_PaymentStatus_Amount] CHECK (
    ([PaymentStatus] = 'Unpaid' AND [PaidAmountINR] = 0.00)
    OR ([PaymentStatus] = 'Partially Paid' AND [PaidAmountINR] > 0.00 AND [PaidAmountINR] < [TotalAmountINR])
    OR ([PaymentStatus] = 'Paid' AND [TotalAmountINR] > 0.00 AND [PaidAmountINR] = [TotalAmountINR])
);
GO

-- 1. Verify all 8 tables exist
SELECT
    TABLE_SCHEMA,
    TABLE_NAME
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_TYPE = 'BASE TABLE'
ORDER BY TABLE_NAME;
GO

-- 2. Inspect Primary Keys, Foreign Keys, Unique Constraints, Check Constraints, and Defaults
SELECT
    t.name AS TableName,
    c.name AS ConstraintName,
    c.type_desc AS ConstraintType,
    COL_NAME(ic.object_id, ic.column_id) AS ColumnName
FROM sys.objects c
INNER JOIN sys.tables t
    ON c.parent_object_id = t.object_id
LEFT JOIN sys.index_columns ic
    ON c.parent_object_id = ic.object_id
   AND c.name = OBJECT_NAME(ic.object_id)
LEFT JOIN sys.key_constraints kc
    ON c.object_id = kc.parent_object_id
   AND c.name = kc.name
LEFT JOIN sys.index_columns kic
    ON kc.parent_object_id = kic.object_id
   AND kc.unique_index_id = kic.index_id
WHERE c.type IN ('PK', 'F', 'UQ', 'C', 'D')
ORDER BY t.name, c.type_desc, c.name;
GO

-- 3. Inspect Foreign Key relationships and delete actions in detail
SELECT
    fk.name AS ForeignKeyName,
    OBJECT_SCHEMA_NAME(fk.parent_object_id) + '.' + OBJECT_NAME(fk.parent_object_id) AS ChildTable,
    COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS ChildColumn,
    OBJECT_SCHEMA_NAME(fk.referenced_object_id) + '.' + OBJECT_NAME(fk.referenced_object_id) AS ParentTable,
    COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS ParentColumn,
    fk.delete_referential_action_desc AS DeleteAction
FROM sys.foreign_keys fk
INNER JOIN sys.foreign_key_columns fkc
    ON fk.object_id = fkc.constraint_object_id
ORDER BY ChildTable, ForeignKeyName;
GO