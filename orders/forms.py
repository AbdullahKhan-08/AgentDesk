from django import forms


class CsvImportForm(forms.Form):
    products_file = forms.FileField(
        label="products.csv",
        required=False,
        help_text="Optional. Columns: name, category, price, in_stock, description",
    )
    orders_file = forms.FileField(
        label="orders.csv",
        required=False,
        help_text=(
            "Optional. Columns: order_number, username, product_name, amount, "
            "status, order_date, tracking_number, carrier"
        ),
    )
    refunds_file = forms.FileField(
        label="refunds.csv",
        required=False,
        help_text=(
            "Optional. Columns: order_number, username, reason, status, "
            "decision_reason"
        ),
    )

    def clean(self):
        cleaned = super().clean()
        if not any(
            [
                cleaned.get("products_file"),
                cleaned.get("orders_file"),
                cleaned.get("refunds_file"),
            ]
        ):
            raise forms.ValidationError(
                "Upload at least one CSV file (products, orders, or refunds)."
            )
        return cleaned
