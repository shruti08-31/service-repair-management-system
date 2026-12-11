-- File: database/02_create_tables.sql
-- Purpose: Create all 8 tables in dependency order with PK, FK, UNIQUE, CHECK, and DEFAULT constraints.

USE [ServiceRepairDB];
GO

-- 1. Customers (Independent parent table)
CREATE TABLE [dbo].[Customers] (
    [CustomerID]    INT IDENTITY(1,1) NOT NULL,
    [FullName]      NVARCHAR(120)     NOT NULL,
    [PhoneNumber]   VARCHAR(15)       NOT NULL,
    [Email]         NVARCHAR(120)     NULL,
    [City]          NVARCHAR(80)      NOT NULL CONSTRAINT [DF_Customers_City] DEFAULT (N'Haridwar'),
    [StateName]     NVARCHAR(80)      NOT NULL CONSTRAINT [DF_Customers_State] DEFAULT (N'Uttarakhand'),
    [StreetAddress] NVARCHAR(250)     NOT NULL,
    [GSTIN]         VARCHAR(15)       NULL,
    [CreatedAt]     DATETIME2(0)      NOT NULL CONSTRAINT [DF_Customers_CreatedAt] DEFAULT (SYSUTCDATETIME()),
    CONSTRAINT [PK_Customers] PRIMARY KEY CLUSTERED ([CustomerID] ASC),
    CONSTRAINT [UQ_Customers_Phone] UNIQUE ([PhoneNumber]),
    CONSTRAINT [UQ_Customers_Email] UNIQUE ([Email]),
    CONSTRAINT [CK_Customers_FullName] CHECK (LEN(LTRIM(RTRIM([FullName]))) > 0),
    CONSTRAINT [CK_Customers_Phone] CHECK ([PhoneNumber] LIKE '[6-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]'),
    CONSTRAINT [CK_Customers_Email] CHECK ([Email] IS NULL OR [Email] LIKE '%_@_%.__%'),
    CONSTRAINT [CK_Customers_City] CHECK (LEN(LTRIM(RTRIM([City]))) > 0),
    CONSTRAINT [CK_Customers_State] CHECK (LEN(LTRIM(RTRIM([StateName]))) > 0),
    CONSTRAINT [CK_Customers_Address] CHECK (LEN(LTRIM(RTRIM([StreetAddress]))) > 0),
    CONSTRAINT [CK_Customers_GSTIN] CHECK ([GSTIN] IS NULL OR LEN([GSTIN]) = 15)
);
GO

-- 2. Technicians (Independent parent table)
CREATE TABLE [dbo].[Technicians] (
    [TechnicianID]       INT IDENTITY(1,1) NOT NULL,
    [FullName]           NVARCHAR(120)     NOT NULL,
    [PhoneNumber]        VARCHAR(15)       NOT NULL,
    [Specialization]     NVARCHAR(80)      NOT NULL,
    [ExperienceYears]    INT               NOT NULL CONSTRAINT [DF_Technicians_Experience] DEFAULT (1),
    [AvailabilityStatus] VARCHAR(20)       NOT NULL CONSTRAINT [DF_Technicians_Availability] DEFAULT ('Available'),
    [CreatedAt]          DATETIME2(0)      NOT NULL CONSTRAINT [DF_Technicians_CreatedAt] DEFAULT (SYSUTCDATETIME()),
    CONSTRAINT [PK_Technicians] PRIMARY KEY CLUSTERED ([TechnicianID] ASC),
    CONSTRAINT [UQ_Technicians_Phone] UNIQUE ([PhoneNumber]),
    CONSTRAINT [CK_Technicians_FullName] CHECK (LEN(LTRIM(RTRIM([FullName]))) > 0),
    CONSTRAINT [CK_Technicians_Phone] CHECK ([PhoneNumber] LIKE '[6-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]'),
    CONSTRAINT [CK_Technicians_Specialization] CHECK ([Specialization] IN (
        N'Laptop & Mobile',
        N'Television & Display',
        N'Refrigeration & AC',
        N'Washing Machine & Kitchen',
        N'General Electronics'
    )),
    CONSTRAINT [CK_Technicians_Experience] CHECK ([ExperienceYears] >= 0 AND [ExperienceYears] <= 50),
    CONSTRAINT [CK_Technicians_Availability] CHECK ([AvailabilityStatus] IN ('Available', 'Busy', 'On Leave', 'Inactive'))
);
GO

-- 3. SpareParts (Independent parent table)
CREATE TABLE [dbo].[SpareParts] (
    [PartID]             INT IDENTITY(1,1) NOT NULL,
    [PartCode]           VARCHAR(40)       NOT NULL,
    [PartName]           NVARCHAR(120)     NOT NULL,
    [CompatibleCategory] NVARCHAR(60)      NOT NULL,
    [UnitPriceINR]       DECIMAL(10,2)     NOT NULL CONSTRAINT [DF_SpareParts_UnitPrice] DEFAULT (0.00),
    [GSTRatePercent]     DECIMAL(5,2)      NOT NULL CONSTRAINT [DF_SpareParts_GSTRate] DEFAULT (18.00),
    [StockQuantity]      INT               NOT NULL CONSTRAINT [DF_SpareParts_StockQty] DEFAULT (0),
    [ReorderLevel]       INT               NOT NULL CONSTRAINT [DF_SpareParts_ReorderLevel] DEFAULT (5),
    CONSTRAINT [PK_SpareParts] PRIMARY KEY CLUSTERED ([PartID] ASC),
    CONSTRAINT [UQ_SpareParts_PartCode] UNIQUE ([PartCode]),
    CONSTRAINT [CK_SpareParts_PartCode] CHECK (LEN(LTRIM(RTRIM([PartCode]))) > 0),
    CONSTRAINT [CK_SpareParts_PartName] CHECK (LEN(LTRIM(RTRIM([PartName]))) > 0),
    CONSTRAINT [CK_SpareParts_Category] CHECK ([CompatibleCategory] IN (
        N'Laptop',
        N'Mobile Phone',
        N'Television',
        N'Refrigerator',
        N'Washing Machine',
        N'Microwave',
        N'Air Conditioner',
        N'Other'
    )),
    CONSTRAINT [CK_SpareParts_UnitPrice] CHECK ([UnitPriceINR] >= 0.00),
    CONSTRAINT [CK_SpareParts_GSTRate] CHECK ([GSTRatePercent] >= 0.00 AND [GSTRatePercent] <= 100.00),
    CONSTRAINT [CK_SpareParts_StockQty] CHECK ([StockQuantity] >= 0),
    CONSTRAINT [CK_SpareParts_ReorderLevel] CHECK ([ReorderLevel] >= 0)
);
GO

-- 4. Products (Depends on Customers)
CREATE TABLE [dbo].[Products] (
    [ProductID]          INT IDENTITY(1,1) NOT NULL,
    [CustomerID]         INT               NOT NULL,
    [DeviceCategory]     NVARCHAR(60)      NOT NULL,
    [BrandName]          NVARCHAR(80)      NOT NULL,
    [ModelName]          NVARCHAR(100)     NOT NULL,
    [SerialNumber]       VARCHAR(80)       NOT NULL,
    [PurchaseDate]       DATE              NOT NULL,
    [WarrantyExpiryDate] DATE              NULL,
    CONSTRAINT [PK_Products] PRIMARY KEY CLUSTERED ([ProductID] ASC),
    CONSTRAINT [FK_Products_Customers] FOREIGN KEY ([CustomerID])
        REFERENCES [dbo].[Customers] ([CustomerID])
        ON DELETE NO ACTION,
    CONSTRAINT [UQ_Products_Serial] UNIQUE ([SerialNumber]),
    CONSTRAINT [CK_Products_Category] CHECK ([DeviceCategory] IN (
        N'Laptop',
        N'Mobile Phone',
        N'Television',
        N'Refrigerator',
        N'Washing Machine',
        N'Microwave',
        N'Air Conditioner',
        N'Other'
    )),
    CONSTRAINT [CK_Products_Brand] CHECK (LEN(LTRIM(RTRIM([BrandName]))) > 0),
    CONSTRAINT [CK_Products_Model] CHECK (LEN(LTRIM(RTRIM([ModelName]))) > 0),
    CONSTRAINT [CK_Products_Serial] CHECK (LEN(LTRIM(RTRIM([SerialNumber]))) > 0),
    CONSTRAINT [CK_Products_PurchaseDate] CHECK ([PurchaseDate] <= CAST(SYSUTCDATETIME() AS DATE)),
    CONSTRAINT [CK_Products_WarrantyDate] CHECK ([WarrantyExpiryDate] IS NULL OR [WarrantyExpiryDate] >= [PurchaseDate])
);
GO

-- 5. ServiceRequests (Depends on Products)
CREATE TABLE [dbo].[ServiceRequests] (
    [RequestID]            INT IDENTITY(1,1) NOT NULL,
    [ProductID]            INT               NOT NULL,
    [ComplaintDescription] NVARCHAR(500)     NOT NULL,
    [RequestedAt]          DATETIME2(0)      NOT NULL CONSTRAINT [DF_ServiceRequests_RequestedAt] DEFAULT (SYSUTCDATETIME()),
    [PriorityLevel]        VARCHAR(15)       NOT NULL CONSTRAINT [DF_ServiceRequests_Priority] DEFAULT ('Medium'),
    [RequestStatus]        VARCHAR(20)       NOT NULL CONSTRAINT [DF_ServiceRequests_Status] DEFAULT ('Open'),
    CONSTRAINT [PK_ServiceRequests] PRIMARY KEY CLUSTERED ([RequestID] ASC),
    CONSTRAINT [FK_ServiceRequests_Products] FOREIGN KEY ([ProductID])
        REFERENCES [dbo].[Products] ([ProductID])
        ON DELETE NO ACTION,
    CONSTRAINT [CK_ServiceRequests_Complaint] CHECK (LEN(LTRIM(RTRIM([ComplaintDescription]))) > 0),
    CONSTRAINT [CK_ServiceRequests_Priority] CHECK ([PriorityLevel] IN ('Low', 'Medium', 'High', 'Urgent')),
    CONSTRAINT [CK_ServiceRequests_Status] CHECK ([RequestStatus] IN ('Open', 'Assigned', 'In Progress', 'Resolved', 'Closed', 'Cancelled'))
);
GO

-- 6. RepairJobs (Depends on ServiceRequests and Technicians)
CREATE TABLE [dbo].[RepairJobs] (
    [JobID]           INT IDENTITY(1,1) NOT NULL,
    [RequestID]       INT               NOT NULL,
    [TechnicianID]    INT               NOT NULL,
    [DiagnosisNotes]  NVARCHAR(500)     NULL,
    [RepairNotes]     NVARCHAR(500)     NULL,
    [AssignedAt]      DATETIME2(0)      NOT NULL CONSTRAINT [DF_RepairJobs_AssignedAt] DEFAULT (SYSUTCDATETIME()),
    [CompletedAt]     DATETIME2(0)      NULL,
    [LabourChargeINR] DECIMAL(10,2)     NOT NULL CONSTRAINT [DF_RepairJobs_LabourCharge] DEFAULT (0.00),
    [JobStatus]       VARCHAR(20)       NOT NULL CONSTRAINT [DF_RepairJobs_Status] DEFAULT ('Pending'),
    CONSTRAINT [PK_RepairJobs] PRIMARY KEY CLUSTERED ([JobID] ASC),
    CONSTRAINT [FK_RepairJobs_ServiceRequests] FOREIGN KEY ([RequestID])
        REFERENCES [dbo].[ServiceRequests] ([RequestID])
        ON DELETE NO ACTION,
    CONSTRAINT [FK_RepairJobs_Technicians] FOREIGN KEY ([TechnicianID])
        REFERENCES [dbo].[Technicians] ([TechnicianID])
        ON DELETE NO ACTION,
    CONSTRAINT [CK_RepairJobs_CompletedAt] CHECK ([CompletedAt] IS NULL OR [CompletedAt] >= [AssignedAt]),
    CONSTRAINT [CK_RepairJobs_LabourCharge] CHECK ([LabourChargeINR] >= 0.00),
    CONSTRAINT [CK_RepairJobs_Status] CHECK ([JobStatus] IN ('Pending', 'Diagnosing', 'Repairing', 'Completed', 'Unrepairable', 'Cancelled'))
);
GO

-- 7. RepairParts (Depends on RepairJobs and SpareParts)
CREATE TABLE [dbo].[RepairParts] (
    [RepairPartID]   INT IDENTITY(1,1) NOT NULL,
    [JobID]          INT               NOT NULL,
    [PartID]         INT               NOT NULL,
    [QuantityUsed]   INT               NOT NULL CONSTRAINT [DF_RepairParts_QtyUsed] DEFAULT (1),
    [UnitPriceINR]   DECIMAL(10,2)     NOT NULL CONSTRAINT [DF_RepairParts_UnitPrice] DEFAULT (0.00),
    [GSTRatePercent] DECIMAL(5,2)      NOT NULL CONSTRAINT [DF_RepairParts_GSTRate] DEFAULT (18.00),
    CONSTRAINT [PK_RepairParts] PRIMARY KEY CLUSTERED ([RepairPartID] ASC),
    CONSTRAINT [FK_RepairParts_RepairJobs] FOREIGN KEY ([JobID])
        REFERENCES [dbo].[RepairJobs] ([JobID])
        ON DELETE NO ACTION,
    CONSTRAINT [FK_RepairParts_SpareParts] FOREIGN KEY ([PartID])
        REFERENCES [dbo].[SpareParts] ([PartID])
        ON DELETE NO ACTION,
    CONSTRAINT [UQ_RepairParts_Job_Part] UNIQUE ([JobID], [PartID]),
    CONSTRAINT [CK_RepairParts_QtyUsed] CHECK ([QuantityUsed] > 0),
    CONSTRAINT [CK_RepairParts_UnitPrice] CHECK ([UnitPriceINR] >= 0.00),
    CONSTRAINT [CK_RepairParts_GSTRate] CHECK ([GSTRatePercent] >= 0.00 AND [GSTRatePercent] <= 100.00)
);
GO

-- 8. Invoices (Depends on RepairJobs)
CREATE TABLE [dbo].[Invoices] (
    [InvoiceID]      INT IDENTITY(1,1) NOT NULL,
    [JobID]          INT               NOT NULL,
    [InvoiceNumber]  VARCHAR(30)       NOT NULL,
    [IssuedAt]       DATETIME2(0)      NOT NULL CONSTRAINT [DF_Invoices_IssuedAt] DEFAULT (SYSUTCDATETIME()),
    [SubtotalINR]    DECIMAL(12,2)     NOT NULL CONSTRAINT [DF_Invoices_Subtotal] DEFAULT (0.00),
    [GSTAmountINR]   DECIMAL(12,2)     NOT NULL CONSTRAINT [DF_Invoices_GSTAmount] DEFAULT (0.00),
    [TotalAmountINR] DECIMAL(12,2)     NOT NULL CONSTRAINT [DF_Invoices_TotalAmount] DEFAULT (0.00),
    [PaidAmountINR]  DECIMAL(12,2)     NOT NULL CONSTRAINT [DF_Invoices_PaidAmount] DEFAULT (0.00),
    [PaymentStatus]  VARCHAR(15)       NOT NULL CONSTRAINT [DF_Invoices_PaymentStatus] DEFAULT ('Unpaid'),
    CONSTRAINT [PK_Invoices] PRIMARY KEY CLUSTERED ([InvoiceID] ASC),
    CONSTRAINT [FK_Invoices_RepairJobs] FOREIGN KEY ([JobID])
        REFERENCES [dbo].[RepairJobs] ([JobID])
        ON DELETE NO ACTION,
    CONSTRAINT [UQ_Invoices_JobID] UNIQUE ([JobID]),
    CONSTRAINT [UQ_Invoices_InvoiceNumber] UNIQUE ([InvoiceNumber]),
    CONSTRAINT [CK_Invoices_InvNumber] CHECK (LEN(LTRIM(RTRIM([InvoiceNumber]))) > 0),
    CONSTRAINT [CK_Invoices_Subtotal] CHECK ([SubtotalINR] >= 0.00),
    CONSTRAINT [CK_Invoices_GSTAmount] CHECK ([GSTAmountINR] >= 0.00),
    CONSTRAINT [CK_Invoices_TotalAmount] CHECK ([TotalAmountINR] >= [SubtotalINR]),
    CONSTRAINT [CK_Invoices_PaidAmount] CHECK ([PaidAmountINR] >= 0.00 AND [PaidAmountINR] <= [TotalAmountINR]),
    CONSTRAINT [CK_Invoices_PaymentStatus] CHECK ([PaymentStatus] IN ('Paid', 'Partially Paid', 'Unpaid'))
);
GO