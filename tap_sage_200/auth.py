"""Sage 200 authentication (Sage ID refresh-token grant)."""

from __future__ import annotations

import json
import os
import tempfile
import time

import requests
from hotglue_etl_exceptions import InvalidCredentialsError
from hotglue_singer_sdk.authenticators import OAuthAuthenticator, SingletonMeta
from hotglue_singer_sdk.helpers._util import utc_now
from typing_extensions import override

AUTH_ENDPOINT = "https://id.sage.com/oauth/token"


class Sage200Authenticator(OAuthAuthenticator, metaclass=SingletonMeta):
    """Refreshes Sage ID tokens and writes the rotated refresh token back to config.

    Sage ID rotates the refresh token on every use, so a refresh must be persisted
    or the connection breaks. Like target-sage-200, ``expires_in`` in config is
    read as an epoch time: a still-valid access token is reused, anything else
    (including Hotglue's stored duration) triggers a refresh.
    """

    def __init__(self, stream, auth_endpoint: str | None = None, **kwargs) -> None:
        super().__init__(stream, auth_endpoint=auth_endpoint or AUTH_ENDPOINT, **kwargs)
        expires_at = int(self.config.get("expires_in") or 0)
        if self.config.get("access_token") and expires_at - time.time() > 120:
            self.access_token = self.config["access_token"]
            self.expires_in = expires_at
            self.last_refreshed = utc_now()

    @override
    @property
    def oauth_request_body(self) -> dict:
        return {
            "grant_type": "refresh_token",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "refresh_token": self._tap._config["refresh_token"],
        }

    @override
    def update_access_token_locally(self) -> None:
        """Refresh the token without logging the request body or refresh token."""
        request_time = utc_now()
        response = requests.post(
            self.auth_endpoint,
            data=self.oauth_request_body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=60,
        )
        if not response.ok:
            raise InvalidCredentialsError(
                f"Sage ID token refresh failed ({response.status_code}): {response.text}"
            )
        token = response.json()
        self.access_token = token["access_token"]
        self.expires_in = int(token["expires_in"]) + int(request_time.timestamp())
        self.last_refreshed = request_time
        self.logger.info("Refreshed Sage ID access token.")

        config = self._tap._config
        config["access_token"] = self.access_token
        config["expires_in"] = self.expires_in
        if token.get("refresh_token"):
            config["refresh_token"] = token["refresh_token"]
        if self._tap.config_file is not None:
            write_config_atomically(self._tap.config_file, config)


def write_config_atomically(path, config: dict) -> None:
    """Replace the config file only once the new one is fully written.

    Losing the rotated refresh token breaks the connection, so a failed write
    must leave the previous config in place.
    """
    path = os.fspath(path)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as outfile:
            json.dump(config, outfile, indent=4)
            outfile.flush()
            os.fsync(outfile.fileno())
        os.chmod(tmp_path, os.stat(path).st_mode & 0o777)
        os.replace(tmp_path, path)
    except BaseException:
        os.unlink(tmp_path)
        raise
