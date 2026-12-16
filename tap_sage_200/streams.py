"""Stream type classes for tap-sage-200."""

from __future__ import annotations

from datetime import timedelta

from hotglue_singer_sdk import typing as th
from typing_extensions import override

from tap_sage_200.client import Sage200Stream

S, N, B, I, D = th.StringType, th.NumberType, th.BooleanType, th.IntegerType, th.DateTimeType

RECEIPT_TYPE = "TradingAccountEntryTypePurchasePaymentSalesReceipt"


def props(*names: str, kind=S) -> list[th.Property]:
    return [th.Property(name, kind) for name in names]


TIMESTAMPS = props("date_time_created", "date_time_updated", kind=D)

ADDRESS = th.ObjectType(
    th.Property("id", I),
    *props("contact_name", "address_1", "address_2", "address_3", "address_4"),
    *props("city", "county", "postcode", "country"),
    th.Property("address_country_code", th.ObjectType(*props("code", "name"))),
)

CONTACT = th.ObjectType(
    th.Property("id", I),
    *props("name", "first_name", "last_name", "default_telephone", "default_email"),
    th.Property("is_default", B),
)

# Shared by customers and suppliers: the trading account fields.
TRADER_PROPERTIES = [
    th.Property("id", I),
    *props("reference", "name", "short_name", "account_status_type", "status_reason"),
    th.Property("on_hold", B),
    *props("balance", "credit_limit", kind=N),
    th.Property("currency_id", I),
    *props("telephone_country_code", "telephone_area_code", "telephone_subscriber_number"),
    *props("website", "vat_number", "trading_terms", "payment_terms_basis"),
    th.Property("payment_terms_days", I),
    th.Property("default_tax_code_id", I),
    *props(
        "default_nominal_code_reference",
        "default_nominal_code_cost_centre",
        "default_nominal_code_department",
    ),
    *props("analysis_code_1", "analysis_code_2", "analysis_code_3"),
    th.Property("main_address", ADDRESS),
    th.Property("contacts", th.ArrayType(CONTACT)),
    *TIMESTAMPS,
]


class CustomersStream(Sage200Stream):
    name = "customers"
    path = "/customers"
    primary_keys = ["id"]
    replication_key = None
    expand = "main_address,contacts"
    schema = th.PropertiesList(*TRADER_PROPERTIES).to_dict()


class SuppliersStream(Sage200Stream):
    name = "suppliers"
    path = "/suppliers"
    primary_keys = ["id"]
    replication_key = None
    expand = "main_address,contacts"
    schema = th.PropertiesList(*TRADER_PROPERTIES).to_dict()


class NominalCodesStream(Sage200Stream):
    """Nominal accounts; one row per reference + cost centre + department."""

    name = "nominal_codes"
    path = "/nominal_codes"
    primary_keys = ["id"]
    replication_key = None
    schema = th.PropertiesList(
        th.Property("id", I),
        *props("reference", "name", "cost_centre_code", "department_code"),
        th.Property("cost_centre_id", I),
        th.Property("department_id", I),
        *props("nominal_account_type", "account_status_type"),
        th.Property("report_category_id", I),
        *TIMESTAMPS,
    ).to_dict()


class NominalReportCategoriesStream(Sage200Stream):
    """Report categories; tell income (sales) accounts from expense (purchase) ones."""

    name = "nominal_report_categories"
    path = "/nominal_report_categories"
    primary_keys = ["id"]
    replication_key = None
    schema = th.PropertiesList(
        th.Property("id", I),
        *props("code", "description", "account_report_type", "account_report_category_type"),
        *TIMESTAMPS,
    ).to_dict()


class TaxCodesStream(Sage200Stream):
    name = "tax_codes"
    path = "/tax_codes"
    primary_keys = ["id"]
    replication_key = None
    schema = th.PropertiesList(
        th.Property("id", I),
        th.Property("code", I),
        th.Property("name", S),
        th.Property("tax_rate", N),
        *TIMESTAMPS,
    ).to_dict()


class CostCentresStream(Sage200Stream):
    name = "cost_centres"
    path = "/cost_centres"
    primary_keys = ["id"]
    replication_key = None
    schema = th.PropertiesList(
        th.Property("id", I), *props("code", "name", "contact_name"), *TIMESTAMPS
    ).to_dict()


class DepartmentsStream(Sage200Stream):
    name = "departments"
    path = "/departments"
    primary_keys = ["id"]
    replication_key = None
    schema = th.PropertiesList(
        th.Property("id", I), *props("code", "name", "contact_name"), *TIMESTAMPS
    ).to_dict()


ALLOCATION_ITEM = th.ObjectType(
    th.Property("urn", I),
    *props("ledger_type", "trader_transaction_type", "reference", "user_name"),
    th.Property("allocation_date", D),
    *props("value", "allocation_value", kind=N),
)


class SalesReceiptsStream(Sage200Stream):
    """Customer receipts with the invoices each one was allocated to.

    Receipts can be allocated after they are posted, so every sync re-reads a
    lookback window before the bookmark; the target skips payments it already
    created. Sage's date_time_updated is not reliable here (it can predate
    date_time_created), so the bookmark is the transaction date.
    """

    name = "sales_receipts"
    path = "/sales_posted_transactions"
    primary_keys = ["id"]
    replication_key = "transaction_date"
    filters = (f"trader_transaction_type eq '{RECEIPT_TYPE}'",)
    expand = "allocation_session_items,bank_items"

    schema = th.PropertiesList(
        th.Property("id", I),
        th.Property("customer_id", I),
        *props("trader_transaction_type", "reference", "second_reference", "user_name"),
        th.Property("urn", I),
        *props("transaction_date", "posted_date", "full_settlement_date", kind=D),
        *props("document_gross_value", "document_allocated_value", kind=N),
        *props("document_outstanding_value", "exchange_rate", kind=N),
        th.Property(
            "bank_items",
            th.ArrayType(
                th.ObjectType(
                    *props("bank_code", "name", "bank_entry_type", "reference"),
                    th.Property("cheque_value", N),
                )
            ),
        ),
        th.Property("allocation_session_items", th.ArrayType(ALLOCATION_ITEM)),
        *TIMESTAMPS,
    ).to_dict()

    @override
    def odata_filters(self, context: dict | None) -> list[str]:
        filters = list(self.filters)
        start = self.get_starting_timestamp(context)
        if start:
            start -= timedelta(days=int(self.config.get("receipt_lookback_days", 30)))
            filters.append(f"transaction_date ge {start.strftime('%Y-%m-%dT%H:%M:%SZ')}")
        return filters
