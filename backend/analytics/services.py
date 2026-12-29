"""Read-only sales, profit and stock reporting.

All figures follow docs/METRICS.md: Tashkent day boundaries, revenue on an accrual
basis (debt included), cash/card from payment rows, and gross profit using the
cost snapshot stored on each sale item.
"""

from decimal import Decimal
from io import BytesIO
from typing import Any

from django.db.models import (
    Case,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    Prefetch,
    Q,
    QuerySet,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.errors import ValidationError
from customers.services import list_debtors
from inventory.models import PurchasePayment, StockBalance
from inventory.services.purchases import payables_total, supplier_payables
from inventory.services.stock import low_stock
from sales.models import Payment, Sale, SaleItem
from sales.pricing import ZERO, round_money
from sales.services.dates import TASHKENT, apply_date_range
from sales.services.sales import list_sales
from shops.models import Shop

MONEY_FIELD = DecimalField(max_digits=24, decimal_places=2)
COST_FIELD = DecimalField(max_digits=24, decimal_places=6)
QUANTITY_FIELD = DecimalField(max_digits=24, decimal_places=3)


def _money(value: Decimal | None) -> str:
    return str(round_money(value or ZERO))


def _sale_items(sales: QuerySet[Sale]) -> QuerySet[SaleItem]:
    return SaleItem.objects.filter(sale__in=sales)


def summary(
    shop: Shop,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    sales = list_sales(shop, date_from=date_from, date_to=date_to)

    totals = sales.aggregate(
        revenue_gross=Coalesce(Sum("total_amount"), Value(ZERO, output_field=MONEY_FIELD)),
        refunds=Coalesce(Sum("refunded_amount"), Value(ZERO, output_field=MONEY_FIELD)),
    )
    revenue_gross = round_money(totals["revenue_gross"] or ZERO)
    refunds = round_money(totals["refunds"] or ZERO)
    revenue_net = round_money(revenue_gross - refunds)
    sales_count = sales.count()
    customers_count = sales.filter(customer__isnull=False).values("customer_id").distinct().count()

    item_stats = _sale_items(sales).aggregate(
        total_lines=Count("id"),
        costed_lines=Count("id", filter=Q(unit_cost__gt=ZERO)),
        cogs=Coalesce(
            Sum(
                ExpressionWrapper(
                    (F("quantity") - F("returned_quantity")) * F("unit_cost"),
                    output_field=COST_FIELD,
                )
            ),
            Value(ZERO, output_field=COST_FIELD),
        ),
    )
    cogs = round_money(item_stats["cogs"] or ZERO)
    gross_profit = round_money(revenue_net - cogs)
    total_lines = int(item_stats["total_lines"] or 0)
    costed_lines = int(item_stats["costed_lines"] or 0)
    cost_coverage = (
        (Decimal(costed_lines) * Decimal("100") / Decimal(total_lines)).quantize(Decimal("0.1"))
        if total_lines
        else Decimal("100.0")
    )

    payments = apply_date_range(
        Payment.objects.filter(shop=shop),
        "paid_at",
        date_from,
        date_to,
    )
    signed_payment = Case(
        When(
            reversal_of__isnull=False,
            then=ExpressionWrapper(-F("amount"), output_field=MONEY_FIELD),
        ),
        default=F("amount"),
        output_field=MONEY_FIELD,
    )
    payment_totals = {
        method: payments.filter(method=method).aggregate(
            total=Coalesce(Sum(signed_payment), Value(ZERO, output_field=MONEY_FIELD))
        )["total"]
        or ZERO
        for method in ("cash", "card")
    }
    cash_in_total = round_money(payment_totals["cash"] + payment_totals["card"])
    supplier_payments = apply_date_range(
        PurchasePayment.objects.filter(shop=shop),
        "paid_at",
        date_from,
        date_to,
    )
    supplier_paid_total = round_money(
        supplier_payments.aggregate(
            total=Coalesce(Sum("amount"), Value(ZERO, output_field=MONEY_FIELD)),
        )["total"]
        or ZERO,
    )
    net_cashflow = round_money(cash_in_total - supplier_paid_total)

    outstanding_expression = ExpressionWrapper(
        F("total_amount") - F("paid_amount") - F("refunded_amount"),
        output_field=MONEY_FIELD,
    )
    receivables = (
        Sale.objects.filter(shop=shop).aggregate(total=Sum(outstanding_expression))["total"] or ZERO
    )
    payables = payables_total(shop)

    stock_total = StockBalance.objects.filter(shop=shop, product__is_archived=False).aggregate(
        cost=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("product__cost_price"),
                    output_field=COST_FIELD,
                )
            ),
            Value(ZERO, output_field=COST_FIELD),
        ),
        retail=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("product__retail_price"),
                    output_field=COST_FIELD,
                )
            ),
            Value(ZERO, output_field=COST_FIELD),
        ),
    )

    daily_rows = (
        sales.annotate(day=TruncDate("created_at", tzinfo=TASHKENT))
        .values("day")
        .annotate(sales_count=Count("id"), revenue=Sum("total_amount"))
        .order_by("day")
    )
    daily = [
        {
            "date": row["day"].isoformat(),
            "sales_count": row["sales_count"],
            "revenue": _money(row["revenue"]),
        }
        for row in daily_rows
    ]

    average_sale = round_money(revenue_net / Decimal(sales_count)) if sales_count else ZERO

    return {
        "from": date_from,
        "to": date_to,
        "generated_at": timezone.now().isoformat(),
        "metrics": {
            "sales_count": sales_count,
            "customers_count": customers_count,
            "revenue_gross": str(revenue_gross),
            "refunds": str(refunds),
            "revenue_net": str(revenue_net),
            "cogs": str(cogs),
            "gross_profit": str(gross_profit),
            "cost_coverage_pct": str(cost_coverage),
            "cash_received": _money(payment_totals["cash"]),
            "card_received": _money(payment_totals["card"]),
            "cash_in_total": str(cash_in_total),
            "supplier_paid_total": str(supplier_paid_total),
            "net_cashflow": str(net_cashflow),
            "receivables_current": _money(receivables),
            "payables_current": _money(payables),
            "avg_sale_value": str(average_sale),
            "stock_value_cost": str(round_money(stock_total["cost"] or ZERO)),
            "stock_value_retail": str(round_money(stock_total["retail"] or ZERO)),
            "low_stock_count": low_stock(shop).count(),
        },
        "daily": daily,
    }


def debt_overview(shop: Shop) -> dict[str, Any]:
    """All-time counterparty balances: customer receivables and supplier payables."""
    debtors = list_debtors(shop)
    payables = supplier_payables(shop)
    receivable_rows = [
        {
            "customer_id": str(row["customer_id"]),
            "name": row["name"],
            "phone": row["phone"],
            "sales_count": row["sales_count"],
            "outstanding": _money(row["outstanding"]),
            "is_archived": row["is_archived"],
        }
        for row in debtors
    ]
    receivables_total = sum((row["outstanding"] for row in debtors), ZERO)
    payables_sum = sum((Decimal(row["outstanding"]) for row in payables), ZERO)
    return {
        "receivables_total": _money(receivables_total),
        "payables_total": _money(payables_sum),
        "receivables": receivable_rows,
        "payables": payables,
    }


def top_products(
    shop: Shop,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    sort: str = "quantity",
    limit: int | None = 10,
) -> list[dict[str, Any]]:
    if sort not in {"quantity", "revenue"}:
        raise ValidationError("Hisobot saralash turi noto'g'ri")
    if limit is not None and (limit < 1 or limit > 1000):
        raise ValidationError("limit 1 dan 1000 gacha bo'lishi kerak")

    sales = list_sales(shop, date_from=date_from, date_to=date_to).order_by()
    rows = _sale_items(sales)
    grouped = (
        rows.values("product_id", "product__name")
        .annotate(
            quantity_sold=Coalesce(
                Sum(
                    ExpressionWrapper(
                        F("quantity") - F("returned_quantity"),
                        output_field=QUANTITY_FIELD,
                    )
                ),
                Value(ZERO, output_field=QUANTITY_FIELD),
            ),
            pairs_sold=Coalesce(
                Sum(
                    ExpressionWrapper(
                        (F("quantity") - F("returned_quantity")) * F("pack_size"),
                        output_field=QUANTITY_FIELD,
                    )
                ),
                Value(ZERO, output_field=QUANTITY_FIELD),
            ),
            sales_count=Count("sale_id", distinct=True),
            revenue=Coalesce(Sum("line_total"), Value(ZERO, output_field=MONEY_FIELD)),
            cogs=Coalesce(
                Sum(
                    ExpressionWrapper(
                        (F("quantity") - F("returned_quantity")) * F("unit_cost"),
                        output_field=COST_FIELD,
                    )
                ),
                Value(ZERO, output_field=COST_FIELD),
            ),
        )
        .filter(quantity_sold__gt=ZERO)
    )
    if sort == "revenue":
        grouped = grouped.order_by("-revenue", "-quantity_sold", "product__name")
    else:
        grouped = grouped.order_by("-quantity_sold", "-revenue", "product__name")
    if limit is not None:
        grouped = grouped[:limit]

    result: list[dict[str, Any]] = []
    for row in grouped:
        revenue = round_money(row["revenue"] or ZERO)
        cogs = round_money(row["cogs"] or ZERO)
        result.append(
            {
                "product_id": str(row["product_id"]),
                "product_name": str(row["product__name"]),
                "quantity_sold": str(row["quantity_sold"]),
                "pairs_sold": str(row["pairs_sold"]),
                "sales_count": row["sales_count"],
                "revenue": str(revenue),
                "cogs": str(cogs),
                "gross_profit": str(round_money(revenue - cogs)),
            }
        )
    return result


def report_sales(
    shop: Shop,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    q: str | None = None,
    status: str | None = None,
) -> QuerySet[Sale]:
    return list_sales(
        shop,
        date_from=date_from,
        date_to=date_to,
        status=status,
        q=q,
    ).prefetch_related(
        Prefetch(
            "items",
            queryset=SaleItem.objects.select_related("variant", "pack_template").prefetch_related(
                "pack_template__composition"
            ),
        )
    )


def sale_cogs(sale: Sale) -> Decimal:
    total = sum(
        ((item.quantity - item.returned_quantity) * item.unit_cost for item in sale.items.all()),
        ZERO,
    )
    return round_money(total)


def sale_gross_profit(sale: Sale) -> Decimal:
    return round_money(sale.total_amount - sale.refunded_amount - sale_cogs(sale))


def stock_value(shop: Shop) -> dict[str, Any]:
    totals = StockBalance.objects.filter(shop=shop, product__is_archived=False).aggregate(
        cost=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("product__cost_price"),
                    output_field=COST_FIELD,
                )
            ),
            Value(ZERO, output_field=COST_FIELD),
        ),
        retail=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("product__retail_price"),
                    output_field=COST_FIELD,
                )
            ),
            Value(ZERO, output_field=COST_FIELD),
        ),
    )
    return {
        "stock_value_cost": str(round_money(totals["cost"] or ZERO)),
        "stock_value_retail": str(round_money(totals["retail"] or ZERO)),
        "low_stock_count": low_stock(shop).count(),
    }


def _style_sheet(ws: Any, header_row: int, widths: list[int]) -> None:
    header_fill = PatternFill("solid", fgColor="111827")
    for column in range(1, len(widths) + 1):
        cell = ws.cell(row=header_row, column=column)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width
    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(widths))}{ws.max_row}"


def export_workbook(
    shop: Shop,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
) -> tuple[bytes, str]:
    data = summary(shop, date_from=date_from, date_to=date_to)
    metrics = data["metrics"]
    products = top_products(
        shop,
        date_from=date_from,
        date_to=date_to,
        limit=None,
    )
    sales = list(report_sales(shop, date_from=date_from, date_to=date_to))

    workbook = Workbook()
    overview = workbook.active
    overview.title = "Xulosa"
    overview["A1"] = "SavdoOS — Buxgalteriya hisoboti"
    overview["A1"].font = Font(bold=True, size=14)
    overview["A3"] = "Do'kon"
    overview["B3"] = shop.name
    overview["A4"] = "Davr"
    overview["B4"] = (
        f"{date_from or 'Barcha vaqt'} — {date_to or 'bugun'}"
        if date_from or date_to
        else "Barcha vaqt"
    )
    overview["A5"] = "Tashkil etilgan vaqt"
    overview["B5"] = timezone.localtime().strftime("%d.%m.%Y %H:%M")
    overview.append([])
    overview.append(["Ko'rsatkich", "Qiymat"])
    metric_rows = [
        ("Sotuvlar soni", metrics["sales_count"]),
        ("Mijozlar soni", metrics["customers_count"]),
        ("Yalpi savdo (qaytarimlardan oldin)", float(metrics["revenue_gross"])),
        ("Qaytarimlar", float(metrics["refunds"])),
        ("Sof savdo tushumi", float(metrics["revenue_net"])),
        ("Sotilgan mahsulotlar tannarxi", float(metrics["cogs"])),
        ("Yalpi foyda", float(metrics["gross_profit"])),
        ("Tannarx qoplami (%)", float(metrics["cost_coverage_pct"])),
        ("Naqd tushum", float(metrics["cash_received"])),
        ("Karta tushum", float(metrics["card_received"])),
        ("Mijozlardan jami kirim", float(metrics["cash_in_total"])),
        ("Yetkazib beruvchilarga to'lovlar", float(metrics["supplier_paid_total"])),
        ("Sof pul oqimi", float(metrics["net_cashflow"])),
        ("Joriy qarzdorlik", float(metrics["receivables_current"])),
        ("Yetkazib beruvchilarga qarz", float(metrics["payables_current"])),
        ("O'rtacha sotuv", float(metrics["avg_sale_value"])),
        ("Ombor qiymati (tannarx)", float(metrics["stock_value_cost"])),
        ("Ombor qiymati (savdo narxi)", float(metrics["stock_value_retail"])),
        ("Kam qolgan mahsulotlar", metrics["low_stock_count"]),
    ]
    for label, value in metric_rows:
        overview.append([label, value])
    overview.column_dimensions["A"].width = 38
    overview.column_dimensions["B"].width = 28
    overview["A1"].alignment = Alignment(horizontal="left")
    for row in range(7, overview.max_row + 1):
        overview.cell(row=row, column=1).alignment = Alignment(horizontal="left")
        if row == 7:
            continue
        overview.cell(row=row, column=2).number_format = "#,##0.00"

    sales_sheet = workbook.create_sheet("Sotuvlar")
    sales_sheet.append(
        [
            "Sana",
            "Sotuv raqami",
            "Mijoz",
            "Holat",
            "Mahsulotlar",
            "Jami",
            "To'langan",
            "Qaytarilgan",
            "Qarz",
            "Tannarx",
            "Yalpi foyda",
        ]
    )
    for sale in sales:
        items = sale.items.all()
        products_text = ", ".join(
            f"{item.product_name} x {item.quantity.normalize()} pachka" for item in items
        )
        sales_sheet.append(
            [
                timezone.localtime(sale.created_at, TASHKENT).strftime("%d.%m.%Y %H:%M"),
                sale.number,
                sale.customer.name if sale.customer else "Chakana mijoz",
                sale.get_status_display(),
                products_text,
                float(sale.total_amount),
                float(sale.paid_amount),
                float(sale.refunded_amount),
                float(sale.outstanding),
                float(sale_cogs(sale)),
                float(sale_gross_profit(sale)),
            ]
        )
    _style_sheet(sales_sheet, 1, [18, 18, 24, 20, 42, 14, 14, 14, 14, 14, 14])
    for row in range(2, sales_sheet.max_row + 1):
        for column in range(6, 12):
            sales_sheet.cell(row=row, column=column).number_format = "#,##0.00"

    product_sheet = workbook.create_sheet("Mahsulotlar")
    product_sheet.append(
        [
            "O'rin",
            "Mahsulot",
            "Sotilgan (pachka)",
            "Sotuvlar soni",
            "Savdo summasi",
            "Tannarx",
            "Yalpi foyda",
        ]
    )
    for index, product in enumerate(products, start=1):
        product_sheet.append(
            [
                index,
                product["product_name"],
                float(product["quantity_sold"]),
                product["sales_count"],
                float(product["revenue"]),
                float(product["cogs"]),
                float(product["gross_profit"]),
            ]
        )
    _style_sheet(product_sheet, 1, [8, 32, 18, 15, 16, 16, 16])
    for row in range(2, product_sheet.max_row + 1):
        for column in range(5, 8):
            product_sheet.cell(row=row, column=column).number_format = "#,##0.00"

    daily_sheet = workbook.create_sheet("Kunlik")
    daily_sheet.append(["Sana", "Sotuvlar soni", "Savdo tushumi"])
    for day in data["daily"]:
        daily_sheet.append([day["date"], day["sales_count"], float(day["revenue"])])
    _style_sheet(daily_sheet, 1, [16, 16, 18])
    for row in range(2, daily_sheet.max_row + 1):
        daily_sheet.cell(row=row, column=3).number_format = "#,##0.00"

    buffer = BytesIO()
    workbook.save(buffer)
    filename = f"savdoos-hisobot-{timezone.localdate():%Y-%m-%d}.xlsx"
    return buffer.getvalue(), filename
