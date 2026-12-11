import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


def to_decimal(value: Any, default: str = "0.00") -> Decimal:
    """Safely converts inputs into a 2-decimal-place Decimal using ROUND_HALF_UP."""
    fallback = Decimal(default).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value is None or value == "":
        return fallback
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return fallback
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return fallback


def round_inr(amount: Any) -> Decimal:
    """Rounds an INR amount to 2 decimal places."""
    return to_decimal(amount)


def format_inr(amount: Any, decimals: int = 2) -> str:
    """
    Formats a value in Indian numbering (e.g., ₹13,29,185.00 or ₹13,29,185 when decimals=0).
    Defaults to 2 decimal places to preserve existing invoice/accounting behavior.
    """
    val = to_decimal(amount)
    sign = "-" if val < Decimal("0.00") else ""
    abs_val = abs(val)

    if decimals <= 0:
        whole = str(abs_val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        frac_suffix = ""
    else:
        q = Decimal("10") ** (-decimals)
        rounded = abs_val.quantize(q, rounding=ROUND_HALF_UP)
        whole, frac = f"{rounded:.{decimals}f}".split(".")
        frac_suffix = f".{frac}"

    if len(whole) <= 3:
        grouped = whole
    else:
        last_three = whole[-3:]
        remaining = whole[:-3]
        parts: list[str] = []
        while len(remaining) > 2:
            parts.append(remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            parts.append(remaining)
        parts.reverse()
        grouped = ",".join(parts) + "," + last_three

    return f"{sign}₹{grouped}{frac_suffix}"


def format_inr_lakhs(amount: Any) -> str:
    """Formats axis ticks concisely in Lakhs (e.g., 800000 -> 8L)."""
    val = float(to_decimal(amount))
    if val == 0:
        return "0"
    lakhs = val / 100000.0
    return f"{lakhs:.0f}L" if lakhs.is_integer() else f"{lakhs:.1f}L"


def clean_technician_name(raw_name: str | None) -> str:
    """Strips trailing ID suffixes like ' - Tech-19' or '(Tech-19)' for clean chart labels."""
    if not raw_name:
        return "Unknown"
    cleaned = re.sub(r"\s*[-–(]?\s*Tech-\d+\)?$", "", str(raw_name), flags=re.IGNORECASE)
    return cleaned.strip() or "Unknown"


def is_valid_indian_phone(phone: str | None) -> bool:
    """Validates a 10-digit Indian mobile number starting with 6-9."""
    if not phone:
        return False
    return bool(re.fullmatch(r"[6-9][0-9]{9}", phone.strip()))


def is_valid_gstin(gstin: str | None) -> bool:
    """Validates an optional 15-character Indian GSTIN format."""
    if gstin is None or gstin.strip() == "":
        return True
    cleaned = gstin.strip().upper()
    return bool(re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", cleaned))


def is_valid_email(email: str | None) -> bool:
    """Validates an optional email address."""
    if email is None or email.strip() == "":
        return True
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()))


def calculate_gst_amount(taxable_amount: Any, gst_rate_percent: Any) -> Decimal:
    """Calculates rounded GST amount from taxable amount and percentage rate."""
    return round_inr((to_decimal(taxable_amount) * to_decimal(gst_rate_percent)) / Decimal("100.00"))


def derive_payment_status(total_amount: Any, paid_amount: Any) -> str:
    """Derives invoice payment status: Unpaid, Partially Paid, or Paid."""
    total = round_inr(total_amount)
    paid = round_inr(paid_amount)
    if paid <= Decimal("0.00"):
        return "Unpaid"
    if paid >= total and total > Decimal("0.00"):
        return "Paid"
    return "Partially Paid"


def safe_date_str(d: date | None) -> str | None:
    """Converts a date object to ISO YYYY-MM-DD string or None."""
    return d.isoformat() if d is not None else None