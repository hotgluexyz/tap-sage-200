"""Sage 200 tap class."""

from __future__ import annotations

from typing import Any

from hotglue_singer_sdk import Stream, Tap
from hotglue_singer_sdk import typing as th
from hotglue_singer_sdk.authenticators import OAuthAuthenticator
from typing_extensions import override

from tap_sage_200.auth import AUTH_ENDPOINT, Sage200Authenticator
from tap_sage_200.streams import (
    CostCentresStream,
    CustomersStream,
    DepartmentsStream,
    NominalCodesStream,
    NominalReportCategoriesStream,
    SalesReceiptsStream,
    SuppliersStream,
    TaxCodesStream,
)

STREAM_TYPES = [
    CustomersStream,
    SuppliersStream,
    NominalCodesStream,
    NominalReportCategoriesStream,
    TaxCodesStream,
    CostCentresStream,
    DepartmentsStream,
    SalesReceiptsStream,
]


class TapSage200(Tap):
    """Singer tap for Sage 200 Standard and Professional."""

    name = "tap-sage-200"

    # Same keys as the Sage 200 connector's linked config (shared with target-sage-200).
    config_jsonschema = th.PropertiesList(
        th.Property("client_id", th.StringType, required=True),
        th.Property("client_secret", th.StringType, required=True),
        th.Property("refresh_token", th.StringType, required=True),
        th.Property("access_token", th.StringType),
        th.Property("expires_in", th.IntegerType, description="Access token expiry (epoch)"),
        th.Property("site_id", th.StringType, required=True),
        th.Property("company_id", th.IntegerType, required=True),
        th.Property("is_professional", th.BooleanType, default=True),
        th.Property("is_standard", th.BooleanType),
        th.Property("base_url", th.StringType, description="Overrides the Columbus API root"),
        th.Property("start_date", th.DateTimeType, default="2000-01-01T00:00:00Z"),
        th.Property(
            "receipt_lookback_days",
            th.IntegerType,
            default=30,
            description="Days of receipts re-read before the bookmark to catch late allocations",
        ),
    ).to_dict()

    @override
    def discover_streams(self) -> list[Stream]:
        return [stream_class(tap=self) for stream_class in STREAM_TYPES]

    @classmethod
    def access_token_support(cls, connector: Any = None) -> tuple[type[OAuthAuthenticator], str]:
        return Sage200Authenticator, AUTH_ENDPOINT


if __name__ == "__main__":
    TapSage200.cli()
