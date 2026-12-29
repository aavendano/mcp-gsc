"""Tests for the remote HTTP app and inline credentials."""

import base64
import json
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from gsc_mcp import auth
from gsc_mcp.config import settings_to_public_dict
from gsc_mcp.http_app import create_http_app
from tests.conftest import bootstrap, restore_env

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def make():
    cleanups = []

    def _make(**env):
        mcp, settings, creds, old = bootstrap(env)
        cleanups.append((old, creds))
        return mcp, settings

    yield _make
    for old, creds in reversed(cleanups):
        restore_env(old, creds)


def test_health_is_public_and_mcp_requires_token(make):
    mcp, settings = make(MCP_AUTH_TOKEN="s3cret")
    with TestClient(create_http_app(mcp, settings)) as client:
        assert client.get("/health").json() == {"status": "ok"}
        for headers in (
            {},
            {"Authorization": "Bearer wrong"},
            {"Authorization": "Basic s3cret"},
            {"Authorization": "Bearer "},
        ):
            response = client.post("/mcp", json=INIT, headers={**ACCEPT, **headers})
            assert response.status_code == 401
        response = client.post(
            "/mcp", json=INIT, headers={**ACCEPT, "Authorization": "Bearer s3cret"}
        )
        assert response.status_code == 200
        assert response.json()["result"]["serverInfo"]["name"] == "gsc-mcp"


def test_no_token_keeps_local_http_open(make):
    mcp, settings = make()
    with TestClient(create_http_app(mcp, settings)) as client:
        assert client.post("/mcp", json=INIT, headers=ACCEPT).status_code == 200


def test_require_auth_without_token_refuses_to_start(make):
    mcp, settings = make(MCP_REQUIRE_AUTH="true")
    with pytest.raises(ValueError, match="MCP_AUTH_TOKEN"):
        create_http_app(mcp, settings)


@pytest.mark.parametrize("encode", [False, True])
def test_credentials_json_raw_or_base64(make, encode):
    key = {"type": "service_account", "project_id": "inline"}
    raw = json.dumps(key)
    if encode:
        raw = base64.b64encode(raw.encode()).decode()
    make(GSC_CREDENTIALS_JSON=raw, GSC_CREDENTIALS_PATH="")
    with patch.object(
        auth.service_account.Credentials, "from_service_account_info"
    ) as from_info, patch.object(auth, "build"):
        auth.get_gsc_service()
    assert from_info.call_args.args[0] == key


def test_invalid_credentials_json(make):
    make(GSC_CREDENTIALS_JSON="not-a-key!")
    with pytest.raises(ValueError, match="GSC_CREDENTIALS_JSON"):
        auth.get_gsc_service()


def test_secrets_are_not_exposed(make):
    _, settings = make(MCP_AUTH_TOKEN="tok-abc", GSC_CREDENTIALS_JSON='{"k":"key-abc"}')
    dumped = repr(settings) + json.dumps(settings_to_public_dict(settings))
    assert "tok-abc" not in dumped and "key-abc" not in dumped
