"""Sage 200 (Columbus) REST client and base stream."""

from __future__ import annotations

from functools import cached_property
from typing import Any

import requests
from hotglue_singer_sdk.authenticators import APIAuthenticatorBase
from hotglue_singer_sdk.streams import RESTStream
from typing_extensions import override

# Same roots and flags as target-sage-200, so both read one linked config.
STANDARD_BASE_URL = "https://api.columbus.sage.com/uk/sage200/accounts/v1"
PROFESSIONAL_BASE_URL = "https://api.columbus.sage.com/uk/sage200extra/accounts/v1"
PAGE_SIZE = 500


class Sage200Stream(RESTStream):
    """Sage 200 list endpoint, paged with $top/$skip and ordered by id."""

    records_jsonpath = "$[*]"
    # OData $filter clauses ANDed together; subclasses add to these.
    filters: tuple[str, ...] = ()
    expand: str | None = None

    @override
    @property
    def url_base(self) -> str:
        if self.config.get("base_url"):
            return self.config["base_url"].rstrip("/")
        if self.config.get("is_standard") or self.config.get("is_professional") is False:
            return STANDARD_BASE_URL
        return PROFESSIONAL_BASE_URL

    @override
    @cached_property
    def authenticator(self) -> APIAuthenticatorBase:
        # One authenticator per tap, shared by its streams, so a token (and a
        # rotated refresh token) is reused within a run but never across configs.
        if getattr(self._tap, "_authenticator", None) is None:
            authenticator_cls, auth_endpoint = self._tap.access_token_support(self._tap)
            self._tap._authenticator = authenticator_cls(self, auth_endpoint=auth_endpoint)
        return self._tap._authenticator

    @override
    @property
    def http_headers(self) -> dict:
        return {
            "X-Site": self.config["site_id"],
            "X-Company": str(self.config["company_id"]),
            "Accept": "application/json",
        }

    def odata_filters(self, context: dict | None) -> list[str]:
        filters = list(self.filters)
        if self.replication_key:
            start = self.get_starting_timestamp(context)
            if start:
                filters.append(f"{self.replication_key} ge {start.strftime('%Y-%m-%dT%H:%M:%SZ')}")
        return filters

    @override
    def get_url_params(self, context: dict | None, next_page_token: Any | None) -> dict:
        params: dict[str, Any] = {
            "$top": PAGE_SIZE,
            "$skip": next_page_token or 0,
            "$orderby": "id",
        }
        filters = self.odata_filters(context)
        if filters:
            params["$filter"] = " and ".join(filters)
        if self.expand:
            params["$expand"] = self.expand
        return params

    @override
    def get_next_page_token(
        self, response: requests.Response, previous_token: Any | None
    ) -> Any | None:
        if len(response.json()) < PAGE_SIZE:
            return None
        return (previous_token or 0) + PAGE_SIZE

    @override
    def backoff_wait_generator(self):
        """Honor Retry-After on 429s; otherwise wait 30 seconds."""

        def wait(exc: Exception) -> float:
            response = getattr(exc, "response", None)
            retry_after = response.headers.get("Retry-After") if response is not None else None
            if retry_after and retry_after.isdigit():
                return int(retry_after) + 1
            return 30

        return self.backoff_runtime(value=wait)
