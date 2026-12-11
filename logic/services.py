from datetime import date, datetime
from decimal import Decimal

import pyodbc

from config.db_connection import execute_in_transaction
from utils.helpers import (
    calculate_gst_amount,
    derive_payment_status,
    is_valid_email,
    is_valid_gstin,
    is_valid_indian_phone,
    round_inr,
    safe_date_str,
    to_decimal,
)


def create_customer(
    full_name: str,
    phone_number: str,
    email: str | None,
    city: str,
    state_name: str,
    street_address: str,
    gstin: str | None = None,
) -> int:
    name = (full_name or "").strip()
    phone = (phone_number or "").strip()
    city_clean = (city or "").strip()
    state_clean = (state_name or "").strip()
    addr_clean = (street_address or "").strip()
    email_clean = email.strip() if email and email.strip() else None
    gstin_clean = gstin.strip().upper() if gstin and gstin.strip() else None

    if not name:
        raise ValueError("Customer full name is required.")
    if not is_valid_indian_phone(phone):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9.")
    if not is_valid_email(email_clean):
        raise ValueError("Enter a valid email address.")
    if not city_clean or not state_clean or not addr_clean:
        raise ValueError("City, State, and Street Address are required.")
    if not is_valid_gstin(gstin_clean):
        raise ValueError("Enter a valid 15-character GSTIN or leave it blank.")

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute(
            """
            INSERT INTO [dbo].[Customers]
                ([FullName], [PhoneNumber], [Email], [City], [StateName], [StreetAddress], [GSTIN])
            OUTPUT INSERTED.[CustomerID]
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (name, phone, email_clean, city_clean, state_clean, addr_clean, gstin_clean),
        )
        row = cursor.fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve newly created CustomerID.")
        return int(row[0])

    return execute_in_transaction(_op)


def update_customer(
    customer_id: int,
    full_name: str,
    phone_number: str,
    email: str | None,
    city: str,
    state_name: str,
    street_address: str,
    gstin: str | None = None,
) -> None:
    name = (full_name or "").strip()
    phone = (phone_number or "").strip()
    city_clean = (city or "").strip()
    state_clean = (state_name or "").strip()
    addr_clean = (street_address or "").strip()
    email_clean = email.strip() if email and email.strip() else None
    gstin_clean = gstin.strip().upper() if gstin and gstin.strip() else None

    if customer_id <= 0:
        raise ValueError("Select a valid customer.")
    if not name:
        raise ValueError("Customer full name is required.")
    if not is_valid_indian_phone(phone):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6–9.")
    if not is_valid_email(email_clean):
        raise ValueError("Enter a valid email address.")
    if not city_clean or not state_clean or not addr_clean:
        raise ValueError("City, State, and Street Address are required.")
    if not is_valid_gstin(gstin_clean):
        raise ValueError("Enter a valid 15-character GSTIN or leave it blank.")

    def _op(cursor: pyodbc.Cursor) -> None:
        cursor.execute(
            """
            UPDATE [dbo].[Customers]
            SET [FullName] = ?,
                [PhoneNumber] = ?,
                [Email] = ?,
                [City] = ?,
                [StateName] = ?,
                [StreetAddress] = ?,
                [GSTIN] = ?
            WHERE [CustomerID] = ?
            """,
            (name, phone, email_clean, city_clean, state_clean, addr_clean, gstin_clean, customer_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"CustomerID {customer_id} not found.")

    execute_in_transaction(_op)


def register_product(
    customer_id: int,
    device_category: str,
    brand_name: str,
    model_name: str,
    serial_number: str,
    purchase_date: date,
    warranty_expiry_date: date | None,
) -> int:
    brand = (brand_name or "").strip()
    model = (model_name or "").strip()
    serial = (serial_number or "").strip()

    if customer_id <= 0:
        raise ValueError("Select a valid customer.")
    if not brand or not model or not serial:
        raise ValueError("Brand, Model, and Serial Number are required.")
    if purchase_date > date.today():
        raise ValueError("Purchase date cannot be in the future.")
    if warranty_expiry_date is not None and warranty_expiry_date < purchase_date:
        raise ValueError("Warranty expiry date cannot be earlier than purchase date.")

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute("SELECT 1 FROM [dbo].[Customers] WHERE [CustomerID] = ?", (customer_id,))
        if not cursor.fetchone():
            raise ValueError("Selected customer does not exist.")

        cursor.execute(
            """
            INSERT INTO [dbo].[Products]
                ([CustomerID], [DeviceCategory], [BrandName], [ModelName], [SerialNumber], [PurchaseDate], [WarrantyExpiryDate])
            OUTPUT INSERTED.[ProductID]
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                customer_id,
                device_category,
                brand,
                model,
                serial,
                safe_date_str(purchase_date),
                safe_date_str(warranty_expiry_date),
            ),
        )
        row = cursor.fetchone()
        return int(row[0])

    return execute_in_transaction(_op)


def create_service_request(
    product_id: int,
    complaint_description: str,
    priority_level: str,
    request_status: str = "Open",
    requested_at: datetime | None = None,
) -> int:
    complaint = (complaint_description or "").strip()
    if product_id <= 0:
        raise ValueError("Select a valid registered product.")
    if not complaint:
        raise ValueError("Complaint description cannot be empty.")

    req_dt = (requested_at or datetime.now()).replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute("SELECT 1 FROM [dbo].[Products] WHERE [ProductID] = ?", (product_id,))
        if not cursor.fetchone():
            raise ValueError("Selected product does not exist.")

        cursor.execute(
            """
            INSERT INTO [dbo].[ServiceRequests]
                ([ProductID], [ComplaintDescription], [RequestedAt], [PriorityLevel], [RequestStatus])
            OUTPUT INSERTED.[RequestID]
            VALUES (?, ?, ?, ?, ?)
            """,
            (product_id, complaint, req_dt, priority_level, request_status),
        )
        row = cursor.fetchone()
        return int(row[0])

    return execute_in_transaction(_op)


def update_service_request_status(request_id: int, new_status: str) -> None:
    if request_id <= 0:
        raise ValueError("Select a valid service request.")

    def _op(cursor: pyodbc.Cursor) -> None:
        cursor.execute(
            "UPDATE [dbo].[ServiceRequests] SET [RequestStatus] = ? WHERE [RequestID] = ?",
            (new_status, request_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"Service Request #{request_id} not found.")

    execute_in_transaction(_op)


def add_technician(
    full_name: str,
    phone_number: str,
    specialization: str,
    experience_years: int,
    availability_status: str = "Available",
) -> int:
    name = (full_name or "").strip()
    phone = (phone_number or "").strip()
    if not name:
        raise ValueError("Technician name is required.")
    if not is_valid_indian_phone(phone):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6–9.")
    if experience_years < 0 or experience_years > 50:
        raise ValueError("Experience years must be between 0 and 50.")

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute(
            """
            INSERT INTO [dbo].[Technicians]
                ([FullName], [PhoneNumber], [Specialization], [ExperienceYears], [AvailabilityStatus])
            OUTPUT INSERTED.[TechnicianID]
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, phone, specialization, int(experience_years), availability_status),
        )
        row = cursor.fetchone()
        return int(row[0])

    return execute_in_transaction(_op)


def create_repair_job(
    request_id: int,
    technician_id: int,
    diagnosis_notes: str | None,
    repair_notes: str | None,
    labour_charge_inr: Decimal | float | str,
    job_status: str = "Pending",
) -> int:
    labour = to_decimal(labour_charge_inr)
    if request_id <= 0 or technician_id <= 0:
        raise ValueError("Select both a valid service request and technician.")
    if labour < Decimal("0.00"):
        raise ValueError("Labour charge cannot be negative.")

    diag = diagnosis_notes.strip() if diagnosis_notes and diagnosis_notes.strip() else None
    rep = repair_notes.strip() if repair_notes and repair_notes.strip() else None
    now_str = datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    comp_str = now_str if job_status == "Completed" else None

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute("SELECT 1 FROM [dbo].[ServiceRequests] WHERE [RequestID] = ?", (request_id,))
        if not cursor.fetchone():
            raise ValueError("Service request does not exist.")
        cursor.execute("SELECT 1 FROM [dbo].[Technicians] WHERE [TechnicianID] = ?", (technician_id,))
        if not cursor.fetchone():
            raise ValueError("Technician does not exist.")

        cursor.execute(
            """
            INSERT INTO [dbo].[RepairJobs]
                ([RequestID], [TechnicianID], [DiagnosisNotes], [RepairNotes], [AssignedAt], [CompletedAt], [LabourChargeINR], [JobStatus])
            OUTPUT INSERTED.[JobID]
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (request_id, technician_id, diag, rep, now_str, comp_str, labour, job_status),
        )
        row = cursor.fetchone()
        job_id = int(row[0])

        if job_status in ("Pending", "Diagnosing", "Repairing"):
            cursor.execute(
                "UPDATE [dbo].[ServiceRequests] SET [RequestStatus] = 'In Progress' WHERE [RequestID] = ? AND [RequestStatus] IN ('Open', 'Assigned')",
                (request_id,),
            )
        elif job_status == "Completed":
            cursor.execute(
                "UPDATE [dbo].[ServiceRequests] SET [RequestStatus] = 'Resolved' WHERE [RequestID] = ?",
                (request_id,),
            )
        return job_id

    return execute_in_transaction(_op)


def update_repair_job(
    job_id: int,
    technician_id: int,
    diagnosis_notes: str | None,
    repair_notes: str | None,
    labour_charge_inr: Decimal | float | str,
    job_status: str,
) -> None:
    labour = to_decimal(labour_charge_inr)
    if job_id <= 0 or technician_id <= 0:
        raise ValueError("Select a valid repair job and technician.")
    if labour < Decimal("0.00"):
        raise ValueError("Labour charge cannot be negative.")

    diag = diagnosis_notes.strip() if diagnosis_notes and diagnosis_notes.strip() else None
    rep = repair_notes.strip() if repair_notes and repair_notes.strip() else None

    def _op(cursor: pyodbc.Cursor) -> None:
        cursor.execute(
            "SELECT [AssignedAt], [CompletedAt], [RequestID] FROM [dbo].[RepairJobs] WHERE [JobID] = ?",
            (job_id,),
        )
        existing = cursor.fetchone()
        if not existing:
            raise ValueError(f"Repair Job #{job_id} not found.")

        assigned_at = existing[0]
        existing_completed = existing[1]
        request_id = int(existing[2])

        now_dt = datetime.now().replace(microsecond=0)
        if isinstance(assigned_at, datetime) and now_dt < assigned_at:
            now_dt = assigned_at

        if job_status == "Completed":
            completed_val = existing_completed if existing_completed is not None else now_dt.strftime("%Y-%m-%d %H:%M:%S")
        else:
            completed_val = None

        cursor.execute(
            """
            UPDATE [dbo].[RepairJobs]
            SET [TechnicianID] = ?,
                [DiagnosisNotes] = ?,
                [RepairNotes] = ?,
                [CompletedAt] = ?,
                [LabourChargeINR] = ?,
                [JobStatus] = ?
            WHERE [JobID] = ?
            """,
            (technician_id, diag, rep, completed_val, labour, job_status, job_id),
        )

        if job_status == "Completed":
            cursor.execute(
                "UPDATE [dbo].[ServiceRequests] SET [RequestStatus] = 'Resolved' WHERE [RequestID] = ?",
                (request_id,),
            )

    execute_in_transaction(_op)


def add_spare_part(
    part_code: str,
    part_name: str,
    compatible_category: str,
    unit_price_inr: Decimal | float | str,
    gst_rate_percent: Decimal | float | str,
    stock_quantity: int,
    reorder_level: int,
) -> int:
    code = (part_code or "").strip().upper()
    name = (part_name or "").strip()
    price = to_decimal(unit_price_inr)
    gst_rate = to_decimal(gst_rate_percent)

    if not code or not name:
        raise ValueError("Part code and part name are required.")
    if price < Decimal("0.00"):
        raise ValueError("Unit price cannot be negative.")
    if gst_rate < Decimal("0.00") or gst_rate > Decimal("100.00"):
        raise ValueError("GST rate must be between 0% and 100%.")
    if stock_quantity < 0 or reorder_level < 0:
        raise ValueError("Stock quantity and reorder level cannot be negative.")

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute(
            """
            INSERT INTO [dbo].[SpareParts]
                ([PartCode], [PartName], [CompatibleCategory], [UnitPriceINR], [GSTRatePercent], [StockQuantity], [ReorderLevel])
            OUTPUT INSERTED.[PartID]
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (code, name, compatible_category, price, gst_rate, int(stock_quantity), int(reorder_level)),
        )
        row = cursor.fetchone()
        return int(row[0])

    return execute_in_transaction(_op)


def restock_spare_part(part_id: int, add_quantity: int, new_unit_price: Decimal | float | str | None = None) -> None:
    if part_id <= 0:
        raise ValueError("Select a valid spare part.")
    if add_quantity < 0:
        raise ValueError("Added quantity cannot be negative.")

    price_dec = to_decimal(new_unit_price) if new_unit_price is not None else None
    if price_dec is not None and price_dec < Decimal("0.00"):
        raise ValueError("Unit price cannot be negative.")

    def _op(cursor: pyodbc.Cursor) -> None:
        if price_dec is not None:
            cursor.execute(
                """
                UPDATE [dbo].[SpareParts]
                SET [StockQuantity] = [StockQuantity] + ?,
                    [UnitPriceINR] = ?
                WHERE [PartID] = ?
                """,
                (int(add_quantity), price_dec, part_id),
            )
        else:
            cursor.execute(
                """
                UPDATE [dbo].[SpareParts]
                SET [StockQuantity] = [StockQuantity] + ?
                WHERE [PartID] = ?
                """,
                (int(add_quantity), part_id),
            )
        if cursor.rowcount == 0:
            raise ValueError(f"Spare Part #{part_id} not found.")

    execute_in_transaction(_op)


def record_repair_part_usage(job_id: int, part_id: int, quantity_used: int) -> None:
    if job_id <= 0 or part_id <= 0:
        raise ValueError("Select both a valid repair job and spare part.")
    if quantity_used <= 0:
        raise ValueError("Quantity used must be greater than zero.")

    def _op(cursor: pyodbc.Cursor) -> None:
        cursor.execute("SELECT 1 FROM [dbo].[RepairJobs] WHERE [JobID] = ?", (job_id,))
        if not cursor.fetchone():
            raise ValueError(f"Repair Job #{job_id} does not exist.")

        cursor.execute(
            """
            SELECT [StockQuantity], [UnitPriceINR], [GSTRatePercent], [PartName]
            FROM [dbo].[SpareParts]
            WHERE [PartID] = ?
            """,
            (part_id,),
        )
        part_row = cursor.fetchone()
        if not part_row:
            raise ValueError(f"Spare Part #{part_id} does not exist.")

        current_stock = int(part_row[0])
        unit_price = to_decimal(part_row[1])
        gst_rate = to_decimal(part_row[2])
        part_name = str(part_row[3])

        if quantity_used > current_stock:
            raise ValueError(
                f"Insufficient stock for '{part_name}'. Requested: {quantity_used}, Available: {current_stock}."
            )

        cursor.execute(
            """
            UPDATE [dbo].[SpareParts]
            SET [StockQuantity] = [StockQuantity] - ?
            WHERE [PartID] = ? AND [StockQuantity] >= ?
            """,
            (int(quantity_used), part_id, int(quantity_used)),
        )
        if cursor.rowcount == 0:
            raise ValueError("Stock update failed because available stock was insufficient.")

        cursor.execute(
            "SELECT [RepairPartID], [QuantityUsed] FROM [dbo].[RepairParts] WHERE [JobID] = ? AND [PartID] = ?",
            (job_id, part_id),
        )
        existing_rp = cursor.fetchone()
        if existing_rp:
            rp_id = int(existing_rp[0])
            new_qty = int(existing_rp[1]) + int(quantity_used)
            cursor.execute(
                """
                UPDATE [dbo].[RepairParts]
                SET [QuantityUsed] = ?
                WHERE [RepairPartID] = ?
                """,
                (new_qty, rp_id),
            )
        else:
            cursor.execute(
                """
                INSERT INTO [dbo].[RepairParts]
                    ([JobID], [PartID], [QuantityUsed], [UnitPriceINR], [GSTRatePercent])
                VALUES (?, ?, ?, ?, ?)
                """,
                (job_id, part_id, int(quantity_used), unit_price, gst_rate),
            )

    execute_in_transaction(_op)


def generate_invoice_for_job(
    job_id: int,
    invoice_number: str,
    paid_amount_inr: Decimal | float | str = Decimal("0.00"),
) -> int:
    inv_no = (invoice_number or "").strip().upper()
    paid_amt = to_decimal(paid_amount_inr)

    if job_id <= 0:
        raise ValueError("Select a valid repair job.")
    if not inv_no:
        raise ValueError("Invoice number is required.")
    if paid_amt < Decimal("0.00"):
        raise ValueError("Paid amount cannot be negative.")

    def _op(cursor: pyodbc.Cursor) -> int:
        cursor.execute(
            "SELECT [LabourChargeINR], [JobStatus] FROM [dbo].[RepairJobs] WHERE [JobID] = ?",
            (job_id,),
        )
        job_row = cursor.fetchone()
        if not job_row:
            raise ValueError(f"Repair Job #{job_id} does not exist.")

        labour_inr = to_decimal(job_row[0])
        job_status = str(job_row[1])
        if job_status == "Cancelled":
            raise ValueError("Cannot generate an invoice for a Cancelled repair job.")

        cursor.execute("SELECT 1 FROM [dbo].[Invoices] WHERE [JobID] = ?", (job_id,))
        if cursor.fetchone():
            raise ValueError(f"An invoice already exists for Repair Job #{job_id}.")

        cursor.execute(
            """
            SELECT [QuantityUsed], [UnitPriceINR], [GSTRatePercent]
            FROM [dbo].[RepairParts]
            WHERE [JobID] = ?
            """,
            (job_id,),
        )
        part_rows = cursor.fetchall()

        parts_subtotal = Decimal("0.00")
        parts_gst = Decimal("0.00")
        for qty_raw, price_raw, rate_raw in part_rows:
            qty_dec = Decimal(str(qty_raw))
            price_dec = to_decimal(price_raw)
            rate_dec = to_decimal(rate_raw)
            line_sub = round_inr(qty_dec * price_dec)
            line_gst = calculate_gst_amount(line_sub, rate_dec)
            parts_subtotal = round_inr(parts_subtotal + line_sub)
            parts_gst = round_inr(parts_gst + line_gst)

        labour_gst = calculate_gst_amount(labour_inr, Decimal("18.00"))
        subtotal_inr = round_inr(labour_inr + parts_subtotal)
        gst_amount_inr = round_inr(labour_gst + parts_gst)
        total_amount_inr = round_inr(subtotal_inr + gst_amount_inr)

        if paid_amt > total_amount_inr:
            raise ValueError(
                f"Paid amount ({paid_amt}) cannot exceed total invoice amount ({total_amount_inr})."
            )

        payment_status = derive_payment_status(total_amount_inr, paid_amt)
        issued_str = datetime.now().replace(microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute(
            """
            INSERT INTO [dbo].[Invoices]
                ([JobID], [InvoiceNumber], [IssuedAt], [SubtotalINR], [GSTAmountINR], [TotalAmountINR], [PaidAmountINR], [PaymentStatus])
            OUTPUT INSERTED.[InvoiceID]
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, inv_no, issued_str, subtotal_inr, gst_amount_inr, total_amount_inr, paid_amt, payment_status),
        )
        row = cursor.fetchone()
        return int(row[0])

    return execute_in_transaction(_op)


def record_invoice_payment(invoice_id: int, additional_payment_inr: Decimal | float | str) -> None:
    add_pay = to_decimal(additional_payment_inr)
    if invoice_id <= 0:
        raise ValueError("Select a valid invoice.")
    if add_pay <= Decimal("0.00"):
        raise ValueError("Payment amount must be greater than zero.")

    def _op(cursor: pyodbc.Cursor) -> None:
        cursor.execute(
            "SELECT [TotalAmountINR], [PaidAmountINR] FROM [dbo].[Invoices] WHERE [InvoiceID] = ?",
            (invoice_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError(f"Invoice #{invoice_id} not found.")

        total_amt = to_decimal(row[0])
        current_paid = to_decimal(row[1])
        new_paid = round_inr(current_paid + add_pay)

        if new_paid > total_amt:
            raise ValueError(
                f"Total paid ({new_paid}) would exceed invoice total ({total_amt})."
            )

        new_status = derive_payment_status(total_amt, new_paid)
        cursor.execute(
            """
            UPDATE [dbo].[Invoices]
            SET [PaidAmountINR] = ?,
                [PaymentStatus] = ?
            WHERE [InvoiceID] = ?
            """,
            (new_paid, new_status, invoice_id),
        )

    execute_in_transaction(_op)