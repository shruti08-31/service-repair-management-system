# Service & Repair Management System (`ServiceRepairDB`)

A multi-page Streamlit web application backed by Microsoft SQL Server (`ServiceRepairDB`) via Python and `pyodbc`, using Pandas for tabular data processing and Plotly for interactive visualizations. It centralizes customer profiles, registered products, service requests, technician repair jobs, spare-part usage, and Goods and Services Tax (GST) invoicing while enforcing role-based access control (RBAC) across Customer, Technician, and Administrator portals.

---

## Project Structure

```text
service-repair-management-system/
├── app.py
├── config/
│   └── db_connection.py
├── data/
├── database/
├── logic/
├── utils/
│   └── role_access.py
├── pages/
│   ├── login.py
│   ├── my_repair_jobs.py
│   ├── service_requests.py
│   ├── technician_spare_parts.py
│   ├── my_products.py
│   ├── my_service_requests.py
│   ├── my_invoices.py
│   ├── customers.py
│   └── invoices.py
├── photos/
└── README.md
```[cite: 8]

---

## Key Features & Role-Based Workflows

Role-based routing in `app.py` (`st.navigation` and `st.Page`) directs users across role-scoped modules under `pages/`:

- **Customer Portal** (*My Profile & History*, *My Products*, *My Service Requests*, *My Invoices*): Inspect customer profile snapshot and full profile, filter registered products and warranty status, raise and track service requests, and review invoices, GST, and spare parts used.
- **Technician Portal** (*My Repair Jobs*, *Service Requests*, *Spare Parts & Usage*): Filter and update assigned repair jobs (status, diagnosis notes, repair notes, and labour charge), inspect service requests linked to assigned jobs while picking or terminating open requests from an open-jobs side queue, and review or export spare-part usage with line-item cost breakdowns and CSV export.
- **Administrator & Billing Workflows** (*Customers*, *Service Requests*, *Invoices*): Manage customer records with search, snapshot, and grid views; create service requests; generate GST invoices for completed unbilled jobs; record payments with balance and overpayment checks; view charts; and export invoice details as PDF.
- **Data & Query Reliability**: Uses parameterized SQL queries (`WHERE [CustomerID] = ?` and `WHERE [TechnicianID] = ?`), `@st.cache_data` read caching, transactional writes (`execute_in_transaction`), dynamic stock status evaluation (`CASE WHEN` over `StockQuantity` and `ReorderLevel`), safe numeric casting, and `None`/`NaN` note handling.

---

## Database Design & Normalization (`ServiceRepairDB`)

The database is structured in Third Normal Form (3NF) across **8 normalized tables**:

| Table | Primary Key (PK) | Foreign Keys (FK) | Key Attributes |
| :--- | :--- | :--- | :--- |
| `Customers` | `CustomerID` | None | `FullName`, `PhoneNumber`, `Email`, `City`, `StateName`, `StreetAddress`, `GSTIN`, `CreatedAt` |
| `Products` | `ProductID` | `CustomerID` -> `Customers(CustomerID)` | `DeviceCategory`, `BrandName`, `ModelName`, `SerialNumber`, `PurchaseDate`, `WarrantyExpiryDate` |
| `ServiceRequests` | `RequestID` | `ProductID` -> `Products(ProductID)` | `RequestedAt`, `RequestStatus`, `PriorityLevel`, `ComplaintDescription` |
| `Technicians` | `TechnicianID` | None | `FullName`, `PhoneNumber`, `Specialization` |
| `RepairJobs` | `JobID` | `RequestID` -> `ServiceRequests(RequestID)`, `TechnicianID` -> `Technicians(TechnicianID)` | `JobStatus`, `AssignedAt`, `CompletedAt`, `DiagnosisNotes`, `RepairNotes`, `LabourChargeINR` |
| `SpareParts` | `PartID` | None | `PartCode` (`UQ`), `PartName`, `CompatibleCategory`, `UnitPriceINR`, `GSTRatePercent`, `StockQuantity`, `ReorderLevel` |
| `RepairParts` | `RepairPartID` | `JobID` -> `RepairJobs(JobID)`, `PartID` -> `SpareParts(PartID)` | `QuantityUsed`, `UnitPriceINR`, `GSTRatePercent` |
| `Invoices` | `InvoiceID` | `JobID` -> `RepairJobs(JobID)` | `InvoiceNumber` (`UQ`), `IssuedAt`, `SubtotalINR`, `GSTAmountINR`, `TotalAmountINR`, `PaidAmountINR`, `PaymentStatus` |

### ER, Relational Schema & Normalization Diagrams

![ServiceRepairDB Entity-Relationship Diagram](photos/ER.png)

![ServiceRepairDB Relational Schema](photos/Schema.png)

![ServiceRepairDB Normalization Progression](photos/Normalization.png)[cite: 8]

---

## Application & SQL Verification Screenshots

### Role-Scoped Application Views

![Technician My Repair Jobs](photos/tech_jobs.png)

![Service Requests and Open Queue](photos/service_requests.png)

![Technician Spare Parts and Usage](photos/spare_parts.png)

![Customer Portal View](photos/customer_view.png)

![Admin Billing and Invoices](photos/Admin%20Billing%20&%20Invoices.png)[cite: 8]

### Database & SQL Query Execution in SSMS

![Database Info](photos/database%20info.png)

![Inspect Constraints](photos/Inspect%20constraints%20(PK,%20FK,%20UQ,%20CK,%20DF).png)

![Sample Records](photos/sample%20records.png)

![All 8 Tables and Current Record Counts](photos/all%208%20tables%20and%20current%20record%20counts.png)

![Basic SELECT and WHERE](photos/Basic%20SELECT%20and%20WHERE.png)

![Multi-Table JOIN](photos/Multi-Table%20JOIN.png)

![Aggregate Functions](photos/Aggregate%20Functions.png)

![Nested Query Subquery](photos/Nested%20Query%20Subquery.png)

![UPDATE Operation](photos/UPDATE%20Operation.png)

![DELETE Operation](photos/DELETE%20Operation.png)

![Additional Screenshot 1](photos/Screenshot%202026-12-12%20013626.png)

![Additional Screenshot 2](photos/Screenshot%202026-12-12%20014508.png)[cite: 8]

---

## Tech Stack & Software Requirements

- **Operating System**: Windows PC (used in development) or Linux/macOS with SQL Server / ODBC support
- **Programming Language**: Python 3.x (in a `venv` or `conda` virtual environment)
- **Database Engine & Driver**: Microsoft SQL Server and the Microsoft ODBC Driver for SQL Server
- **Python Libraries**: `streamlit`, `pyodbc`, `pandas`, `plotly` (plus any PDF generation package used by the invoice view, if applicable)
- **Development & Administration Tools**: Visual Studio Code, Command Prompt or PowerShell, and SQL Server Management Studio (SSMS)

---

## Configuration & Setup

1. **Create & Populate `ServiceRepairDB`**: In SSMS (or via a SQL script), create the `ServiceRepairDB` database and its 8 normalized tables with primary keys, foreign keys, check/unique/default constraints, and seed/sample records.
2. **Configure `config/db_connection.py`**: Ensure `get_db_connection`, `fetch_df`, and `execute_in_transaction` reference your SQL Server instance name, `ServiceRepairDB` database, and authentication credentials or ODBC driver.
3. **Verify Role & Auth Mappings (`utils/role_access.py`)**: Confirm that Customer, Technician, and Admin logins populate `customer_id`, `technician_id`, and `role` (`ROLE_CUSTOMER`, `ROLE_TECHNICIAN`, `ROLE_ADMIN`) in session state.
4. **Open Project & Create Virtual Environment**: Navigate to the project root directory in VS Code, Command Prompt, or PowerShell, then create and activate a virtual environment:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

5. **Install Dependencies**:

   ```bash
   pip install streamlit pyodbc pandas plotly
   ```

6. **Verify Page & Router Files**: Confirm `app.py` and the modules under `pages/` are saved in place and properly imported.

---

## Running the Application

1. **Start SQL Server**: Ensure the SQL Server service is running and `ServiceRepairDB` is reachable (`SELECT 1 AS OkVal;` succeeds).
2. **Launch Streamlit**: From the project root with the virtual environment active, run:

   ```bash
   streamlit run app.py
   ```

3. **Sign In & Test Workflows**: Open the local URL shown in the terminal (typically `http://localhost:8501`), sign in using the test/demo credentials below, and navigate across the sidebar pages to verify scoped queries, repair job updates, service request picking/termination, spare-parts usage, and invoice/payment workflows:

| Role | Identifier / Username | Credential / Session Detail |
| :--- | :--- | :--- |
| Customer | Phone: `+91 9001187850` | Customer session (`ROLE_CUSTOMER`) |
| Technician | Phone: `8000657100` | Technician ID: `100` (`ROLE_TECHNICIAN`) |
| Administrator | Username: `admin` | Password: `123` (`ROLE_ADMIN`) |

---

## Known Limitations

- Dismissed open-request IDs in the technician open-jobs queue are stored in `st.session_state` rather than persisted per technician in SQL Server.
- Static documentation exports do not execute live SQL Server queries or capture interactive UI states automatically.
- Role boundaries restrict administrative, customer billing, and technician screens strictly to authorized actions and records.
