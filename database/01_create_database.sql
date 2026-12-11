CREATE DATABASE [ServiceRepairDB];


USE [ServiceRepairDB];
GO

-- Database verification
SELECT
    name AS DatabaseName,
    database_id AS DatabaseId,
    state_desc AS StateDescription,
    recovery_model_desc AS RecoveryModel,
    create_date AS CreatedDate
FROM sys.databases
WHERE name = N'ServiceRepairDB';
GO