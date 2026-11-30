"""Company Admin CSV import views."""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from accounts.decorators import company_admin_required
from orders.csv_import import (
    import_company_csvs,
    sample_orders_csv,
    sample_products_csv,
    sample_refunds_csv,
)
from orders.forms import CsvImportForm


@company_admin_required
def import_data(request: HttpRequest) -> HttpResponse:
    company = request.company
    form = CsvImportForm()

    if request.method == "POST":
        form = CsvImportForm(request.POST, request.FILES)
        if form.is_valid():
            products = form.cleaned_data.get("products_file")
            orders = form.cleaned_data.get("orders_file")
            refunds = form.cleaned_data.get("refunds_file")
            result = import_company_csvs(
                company=company,
                products_file=products,
                orders_file=orders,
                refunds_file=refunds,
                products_name=(
                    getattr(products, "name", None) or "products.csv"
                ),
                orders_name=getattr(orders, "name", None) or "orders.csv",
                refunds_name=(
                    getattr(refunds, "name", None) or "refunds.csv"
                ),
            )
            if result.success:
                messages.success(
                    request,
                    (
                        "Import completed: "
                        f"{result.products_created} products, "
                        f"{result.orders_created} orders, "
                        f"{result.refunds_created} refunds, "
                        f"{result.customers_created} new customers."
                    ),
                )
                return redirect("import_data")

            return render(
                request,
                "orders/import_data.html",
                {
                    "company": company,
                    "form": form,
                    "import_errors": result.errors,
                },
            )

    return render(
        request,
        "orders/import_data.html",
        {
            "company": company,
            "form": form,
            "import_errors": None,
        },
    )


@company_admin_required
@require_GET
def download_sample_csv(request: HttpRequest, kind: str) -> HttpResponse:
    samples = {
        "products": ("products.csv", sample_products_csv()),
        "orders": ("orders.csv", sample_orders_csv()),
        "refunds": ("refunds.csv", sample_refunds_csv()),
    }
    if kind not in samples:
        return redirect("import_data")
    filename, content = samples[kind]
    response = HttpResponse(content, content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
