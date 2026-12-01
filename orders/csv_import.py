"""
Company CSV import service.

Company always comes from the caller (logged-in admin profile), never from CSV.
All files are validated first; nothing is written unless every row is valid.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import BinaryIO

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from accounts.helpers import for_company
from accounts.models import Company, UserProfile
from orders.models import Order, Product, RefundRequest

MAX_ROWS_PER_FILE = 5000
MAX_ERRORS = 50
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,30}$")

PRODUCT_COLUMNS = ("name", "category", "price", "in_stock", "description")
ORDER_COLUMNS = (
    "order_number",
    "username",
    "product_name",
    "amount",
    "status",
    "order_date",
    "tracking_number",
    "carrier",
)
REFUND_COLUMNS = (
    "order_number",
    "username",
    "reason",
    "status",
    "decision_reason",
)

ORDER_STATUS_MAP = {
    "pending": "pending",
    "dispatched": "dispatched",
    "delivered": "delivered",
    "cancelled": "cancelled",
}
REFUND_STATUS_MAP = {
    "pending": "pending",
    "approved": "approved",
    "denied": "denied",
}


@dataclass
class RowError:
    file_name: str
    row_number: int
    problem: str


@dataclass
class ImportResult:
    success: bool
    errors: list[RowError] = field(default_factory=list)
    products_created: int = 0
    orders_created: int = 0
    refunds_created: int = 0
    customers_created: int = 0


@dataclass
class _ProductRow:
    row_number: int
    name: str
    category: str
    price: Decimal
    in_stock: bool
    description: str


@dataclass
class _OrderRow:
    row_number: int
    order_number: str
    username: str
    product_name: str
    amount: Decimal
    status: str
    order_date: datetime
    tracking_number: str
    carrier: str
    delivered_date: date | None


@dataclass
class _RefundRow:
    row_number: int
    order_number: str
    username: str
    reason: str
    status: str
    decision_reason: str


def _add_error(
    errors: list[RowError],
    file_name: str,
    row_number: int,
    problem: str,
) -> None:
    if len(errors) < MAX_ERRORS:
        errors.append(
            RowError(
                file_name=file_name,
                row_number=row_number,
                problem=problem,
            )
        )


def _read_csv_rows(
    uploaded: BinaryIO,
    file_name: str,
    required_columns: tuple[str, ...],
    errors: list[RowError],
) -> list[dict[str, str]] | None:
    """
    Parse UTF-8 (with BOM) CSV. Returns list of trimmed row dicts, or None
    when the file itself is invalid (missing columns / too many rows).
    """
    raw = uploaded.read()
    if isinstance(raw, str):
        text = raw
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            _add_error(
                errors,
                file_name,
                0,
                "File must be UTF-8 encoded.",
            )
            return None

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        _add_error(errors, file_name, 0, "File has no header row.")
        return None

    headers = [((h or "").strip()) for h in reader.fieldnames]
    header_set = {h for h in headers if h}
    missing = [col for col in required_columns if col not in header_set]
    if missing:
        _add_error(
            errors,
            file_name,
            0,
            "Missing required column(s): " + ", ".join(missing) + ".",
        )
        return None

    rows: list[dict[str, str]] = []
    for index, raw_row in enumerate(reader, start=2):
        cleaned = {
            (key or "").strip(): (value or "").strip()
            for key, value in raw_row.items()
            if key is not None and (key or "").strip()
        }
        if not any(cleaned.get(col) for col in required_columns):
            continue
        rows.append(cleaned)
        if len(rows) > MAX_ROWS_PER_FILE:
            _add_error(
                errors,
                file_name,
                0,
                f"File has more than {MAX_ROWS_PER_FILE} data rows.",
            )
            return None

    # Re-number rows as CSV line numbers (header is line 1).
    # DictReader starts data at line 2; skipped blanks shift counts, so track
    # using enumerate over non-blank rows with approximate line via index.
    return rows


def _parse_bool(value: str) -> bool | None:
    lowered = value.strip().lower()
    if lowered in {"true", "yes", "1"}:
        return True
    if lowered in {"false", "no", "0"}:
        return False
    return None


def _parse_decimal(value: str) -> Decimal | None:
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError):
        return None
    return amount


def _parse_order_date(value: str) -> datetime | None:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            naive = datetime.strptime(value, fmt)
            if timezone.is_naive(naive):
                return timezone.make_aware(
                    naive,
                    timezone.get_current_timezone(),
                )
            return naive
        except ValueError:
            continue
    return None


def _parse_delivered_date(value: str) -> date | None:
    """Parse YYYY-MM-DD only. Empty string means unset (caller skips)."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _validate_username_format(username: str) -> str | None:
    if not USERNAME_RE.fullmatch(username):
        return (
            "Username must be 3 to 30 characters using only lowercase "
            "letters, digits, dot, underscore, or hyphen."
        )
    return None


def _parse_products(
    uploaded: BinaryIO,
    file_name: str,
    errors: list[RowError],
) -> list[_ProductRow]:
    rows = _read_csv_rows(uploaded, file_name, PRODUCT_COLUMNS, errors)
    if rows is None:
        return []

    parsed: list[_ProductRow] = []
    # Line numbers: header=1, first data row after skipped blanks unknown;
    # use 2-based index among kept rows as display row (csv data order).
    for offset, row in enumerate(rows):
        row_number = offset + 2
        name = row.get("name", "")
        category = row.get("category", "")
        price_raw = row.get("price", "")
        stock_raw = row.get("in_stock", "")
        description = row.get("description", "")

        if not name:
            _add_error(errors, file_name, row_number, "name is required.")
            continue
        if not category:
            _add_error(errors, file_name, row_number, "category is required.")
            continue
        price = _parse_decimal(price_raw)
        if price is None:
            _add_error(
                errors,
                file_name,
                row_number,
                "price must be a number.",
            )
            continue
        if price < 0:
            _add_error(
                errors,
                file_name,
                row_number,
                "price must be greater than or equal to 0.",
            )
            continue
        in_stock = _parse_bool(stock_raw)
        if in_stock is None:
            _add_error(
                errors,
                file_name,
                row_number,
                "in_stock must be true/false, yes/no, or 1/0.",
            )
            continue

        parsed.append(
            _ProductRow(
                row_number=row_number,
                name=name,
                category=category,
                price=price,
                in_stock=in_stock,
                description=description,
            )
        )
    return parsed


def _parse_orders(
    uploaded: BinaryIO,
    file_name: str,
    company: Company,
    errors: list[RowError],
) -> list[_OrderRow]:
    rows = _read_csv_rows(uploaded, file_name, ORDER_COLUMNS, errors)
    if rows is None:
        return []

    seen_numbers: set[str] = set()
    existing_numbers = set(
        for_company(Order, company).values_list("order_number", flat=True)
    )
    parsed: list[_OrderRow] = []

    for offset, row in enumerate(rows):
        row_number = offset + 2
        order_number = row.get("order_number", "")
        username = row.get("username", "")
        product_name = row.get("product_name", "")
        amount_raw = row.get("amount", "")
        status_raw = row.get("status", "")
        order_date_raw = row.get("order_date", "")
        tracking_number = row.get("tracking_number", "")
        carrier = row.get("carrier", "")
        # Optional column: missing key is fine; blank value means unset.
        delivered_date_raw = row.get("delivered_date")
        has_delivered_date_col = "delivered_date" in row

        row_ok = True
        if not order_number:
            _add_error(
                errors,
                file_name,
                row_number,
                "order_number is required.",
            )
            row_ok = False
        elif order_number in seen_numbers:
            _add_error(
                errors,
                file_name,
                row_number,
                f"Duplicate order_number '{order_number}' in this file.",
            )
            row_ok = False
        elif order_number in existing_numbers:
            _add_error(
                errors,
                file_name,
                row_number,
                f"order_number '{order_number}' already exists for this company.",
            )
            row_ok = False
        else:
            seen_numbers.add(order_number)

        if not username:
            _add_error(
                errors,
                file_name,
                row_number,
                "username is required.",
            )
            row_ok = False
        else:
            format_error = _validate_username_format(username)
            if format_error:
                _add_error(errors, file_name, row_number, format_error)
                row_ok = False
            else:
                ownership_error = _username_company_error(username, company)
                if ownership_error:
                    _add_error(
                        errors,
                        file_name,
                        row_number,
                        ownership_error,
                    )
                    row_ok = False

        if not product_name:
            _add_error(
                errors,
                file_name,
                row_number,
                "product_name is required.",
            )
            row_ok = False

        amount = _parse_decimal(amount_raw)
        if amount is None:
            _add_error(
                errors,
                file_name,
                row_number,
                "amount must be a number.",
            )
            row_ok = False
        elif amount < 0:
            _add_error(
                errors,
                file_name,
                row_number,
                "amount must be greater than or equal to 0.",
            )
            row_ok = False

        status = ORDER_STATUS_MAP.get(status_raw.lower())
        if status is None:
            _add_error(
                errors,
                file_name,
                row_number,
                "status must be Pending, Dispatched, Delivered, or Cancelled.",
            )
            row_ok = False

        order_date = _parse_order_date(order_date_raw)
        if order_date is None:
            _add_error(
                errors,
                file_name,
                row_number,
                "order_date must be YYYY-MM-DD or YYYY-MM-DD HH:MM.",
            )
            row_ok = False

        delivered_date: date | None = None
        if has_delivered_date_col and (delivered_date_raw or "").strip():
            delivered_date = _parse_delivered_date(
                (delivered_date_raw or "").strip(),
            )
            if delivered_date is None:
                _add_error(
                    errors,
                    file_name,
                    row_number,
                    "delivered_date must be YYYY-MM-DD.",
                )
                row_ok = False

        if not row_ok:
            continue

        parsed.append(
            _OrderRow(
                row_number=row_number,
                order_number=order_number,
                username=username,
                product_name=product_name,
                amount=amount,
                status=status,
                order_date=order_date,
                tracking_number=tracking_number,
                carrier=carrier,
                delivered_date=delivered_date,
            )
        )
    return parsed


def _username_company_error(username: str, company: Company) -> str | None:
    """Return an error if username exists under another company."""
    try:
        user = User.objects.get(username=username)
    except User.DoesNotExist:
        return None

    try:
        profile = user.userprofile
    except UserProfile.DoesNotExist:
        return None

    if profile.company_id != company.pk:
        return (
            f"Username '{username}' belongs to another company."
        )
    return None


def _parse_refunds(
    uploaded: BinaryIO,
    file_name: str,
    company: Company,
    pending_order_numbers: set[str],
    errors: list[RowError],
) -> list[_RefundRow]:
    rows = _read_csv_rows(uploaded, file_name, REFUND_COLUMNS, errors)
    if rows is None:
        return []

    existing_orders = {
        order.order_number: order
        for order in for_company(Order, company).select_related("user")
    }
    parsed: list[_RefundRow] = []
    pending_in_file: set[str] = set()

    for offset, row in enumerate(rows):
        row_number = offset + 2
        order_number = row.get("order_number", "")
        username = row.get("username", "")
        reason = row.get("reason", "")
        status_raw = row.get("status", "")
        decision_reason = row.get("decision_reason", "")

        row_ok = True
        if not order_number:
            _add_error(
                errors,
                file_name,
                row_number,
                "order_number is required.",
            )
            row_ok = False
        elif (
            order_number not in existing_orders
            and order_number not in pending_order_numbers
        ):
            _add_error(
                errors,
                file_name,
                row_number,
                f"order_number '{order_number}' was not found for this company.",
            )
            row_ok = False

        if not username:
            _add_error(
                errors,
                file_name,
                row_number,
                "username is required.",
            )
            row_ok = False
        else:
            format_error = _validate_username_format(username)
            if format_error:
                _add_error(errors, file_name, row_number, format_error)
                row_ok = False

        if not reason:
            _add_error(
                errors,
                file_name,
                row_number,
                "reason is required.",
            )
            row_ok = False

        status = REFUND_STATUS_MAP.get(status_raw.lower())
        if status is None:
            _add_error(
                errors,
                file_name,
                row_number,
                "status must be Pending, Approved, or Denied.",
            )
            row_ok = False

        if row_ok and order_number in existing_orders:
            order = existing_orders[order_number]
            if order.user.username != username:
                _add_error(
                    errors,
                    file_name,
                    row_number,
                    (
                        f"username '{username}' does not match the customer "
                        f"for order_number '{order_number}'."
                    ),
                )
                row_ok = False
            elif status == "pending":
                if for_company(RefundRequest, company).filter(
                    order=order,
                    status="pending",
                ).exists():
                    _add_error(
                        errors,
                        file_name,
                        row_number,
                        (
                            f"order_number '{order_number}' already has a "
                            "Pending refund."
                        ),
                    )
                    row_ok = False
                elif order_number in pending_in_file:
                    _add_error(
                        errors,
                        file_name,
                        row_number,
                        (
                            f"Duplicate Pending refund for order_number "
                            f"'{order_number}' in this file."
                        ),
                    )
                    row_ok = False
                else:
                    pending_in_file.add(order_number)

        if not row_ok:
            continue

        # For refunds tied to orders created in the same import, customer
        # match is checked again at apply time against the order username.
        if (
            row_ok
            and order_number in pending_order_numbers
            and status == "pending"
        ):
            if order_number in pending_in_file:
                _add_error(
                    errors,
                    file_name,
                    row_number,
                    (
                        f"Duplicate Pending refund for order_number "
                        f"'{order_number}' in this file."
                    ),
                )
                continue
            pending_in_file.add(order_number)

        parsed.append(
            _RefundRow(
                row_number=row_number,
                order_number=order_number,
                username=username,
                reason=reason,
                status=status,
                decision_reason=decision_reason,
            )
        )
    return parsed


def _resolve_or_create_customer(
    username: str,
    company: Company,
) -> tuple[User, bool]:
    """
    Return (user, created). New users get an unusable password and a
    customer profile for this company.
    """
    try:
        user = User.objects.get(username=username)
    except User.DoesNotExist:
        user = User(username=username)
        user.set_unusable_password()
        user.save()
        UserProfile.objects.create(
            user=user,
            company=company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        return user, True

    try:
        profile = user.userprofile
    except UserProfile.DoesNotExist:
        UserProfile.objects.create(
            user=user,
            company=company,
            role=UserProfile.ROLE_CUSTOMER,
        )
        return user, False

    if profile.company_id != company.pk:
        raise ValueError(
            f"Username '{username}' belongs to another company."
        )
    return user, False


def import_company_csvs(
    company: Company,
    products_file: BinaryIO | None = None,
    orders_file: BinaryIO | None = None,
    refunds_file: BinaryIO | None = None,
    products_name: str = "products.csv",
    orders_name: str = "orders.csv",
    refunds_name: str = "refunds.csv",
) -> ImportResult:
    """
    Validate and import any combination of the three CSV files.
    Returns success=False with up to 50 errors when anything is invalid.
    """
    if not products_file and not orders_file and not refunds_file:
        return ImportResult(
            success=False,
            errors=[
                RowError(
                    file_name="-",
                    row_number=0,
                    problem="Upload at least one CSV file.",
                )
            ],
        )

    errors: list[RowError] = []
    product_rows: list[_ProductRow] = []
    order_rows: list[_OrderRow] = []
    refund_rows: list[_RefundRow] = []

    if products_file is not None:
        product_rows = _parse_products(products_file, products_name, errors)

    pending_order_numbers: set[str] = set()
    if orders_file is not None:
        order_rows = _parse_orders(
            orders_file,
            orders_name,
            company,
            errors,
        )
        pending_order_numbers = {row.order_number for row in order_rows}

    if refunds_file is not None:
        refund_rows = _parse_refunds(
            refunds_file,
            refunds_name,
            company,
            pending_order_numbers,
            errors,
        )
        # Cross-check refunds against orders in the same import batch.
        order_username = {
            row.order_number: row.username for row in order_rows
        }
        for refund in list(refund_rows):
            if refund.order_number in order_username:
                if refund.username != order_username[refund.order_number]:
                    _add_error(
                        errors,
                        refunds_name,
                        refund.row_number,
                        (
                            f"username '{refund.username}' does not match "
                            f"the customer for order_number "
                            f"'{refund.order_number}'."
                        ),
                    )

    if errors:
        return ImportResult(success=False, errors=errors[:MAX_ERRORS])

    products_created = 0
    orders_created = 0
    refunds_created = 0
    customers_created = 0

    with transaction.atomic():
        product_by_name = {
            p.name: p
            for p in for_company(Product, company)
        }
        for row in product_rows:
            existing = product_by_name.get(row.name)
            if existing is not None:
                existing.category = row.category
                existing.price = row.price
                existing.in_stock = row.in_stock
                existing.description = row.description
                existing.save(
                    update_fields=[
                        "category",
                        "price",
                        "in_stock",
                        "description",
                    ]
                )
            else:
                created = Product.objects.create(
                    company=company,
                    name=row.name,
                    category=row.category,
                    price=row.price,
                    in_stock=row.in_stock,
                    description=row.description,
                )
                product_by_name[row.name] = created
                products_created += 1

        # Refresh product map after creates.
        product_by_name = {
            p.name: p
            for p in for_company(Product, company)
        }
        created_orders: dict[str, Order] = {}

        for row in order_rows:
            user, was_created = _resolve_or_create_customer(
                row.username,
                company,
            )
            if was_created:
                customers_created += 1
            product = product_by_name.get(row.product_name)
            order = Order.objects.create(
                company=company,
                user=user,
                order_number=row.order_number,
                product=product,
                product_name=row.product_name,
                amount=row.amount,
                status=row.status,
                tracking_number=row.tracking_number,
                carrier=row.carrier,
                delivered_date=row.delivered_date,
                created_at=row.order_date,
            )
            created_orders[row.order_number] = order
            orders_created += 1

        for row in refund_rows:
            order = created_orders.get(row.order_number)
            if order is None:
                order = for_company(Order, company).select_related(
                    "user",
                ).filter(order_number=row.order_number).first()
            if order is None:
                raise ValueError(
                    f"Order '{row.order_number}' missing during apply."
                )
            if order.user.username != row.username:
                raise ValueError(
                    f"Username mismatch for order '{row.order_number}'."
                )
            decided_at = None
            if row.status in {"approved", "denied"}:
                decided_at = timezone.now()
            RefundRequest.objects.create(
                company=company,
                order=order,
                user=order.user,
                reason=row.reason,
                status=row.status,
                customer_safe_reason=row.decision_reason,
                created_at=timezone.now(),
                decided_at=decided_at,
            )
            refunds_created += 1

    return ImportResult(
        success=True,
        products_created=products_created,
        orders_created=orders_created,
        refunds_created=refunds_created,
        customers_created=customers_created,
    )


def sample_products_csv() -> str:
    return (
        "name,category,price,in_stock,description\n"
        "Demo Split AC,AC,42999.00,true,1.5 ton inverter split AC\n"
        "Demo Stabilizer,Accessory,4999.00,yes,5KVA voltage stabilizer\n"
    )


def sample_orders_csv() -> str:
    return (
        "order_number,username,product_name,amount,status,order_date,"
        "tracking_number,carrier,delivered_date\n"
        "ORD-1001,customer_demo_1,Demo Split AC,42999.00,Pending,"
        "2026-01-15,,,\n"
        "ORD-1002,customer_demo_1,Demo Stabilizer,4999.00,Delivered,"
        "2026-01-16 14:30,TRK123,BlueDart,2026-01-20\n"
    )


def sample_refunds_csv() -> str:
    return (
        "order_number,username,reason,status,decision_reason\n"
        "ORD-1001,customer_demo_1,Changed my mind,Pending,\n"
    )
