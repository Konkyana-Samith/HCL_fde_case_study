import json

import pytest

from app.auth import AuthError, Authenticator, parse_users

USERS = {
    "admin-key-0000000001": {"name": "new-admin", "role": "admin"},
    "editor-key-000000002": {"name": "docs-editor", "role": "editor"},
    "manager-key-00000003": {"name": "support-manager", "role": "manager"},
}


@pytest.fixture
def auth():
    return Authenticator(parse_users(json.dumps(USERS)))


def test_identifies_user_and_role(auth):
    user = auth.identify("Bearer editor-key-000000002")
    assert user.name == "docs-editor" and user.role == "editor"


@pytest.mark.parametrize("header", [None, "", "editor-key-000000002", "Basic abc", "Bearer wrong-key-000000000"])
def test_missing_or_invalid_key_is_401(auth, header):
    with pytest.raises(AuthError) as err:
        auth.identify(header)
    assert err.value.status == 401


def test_wrong_role_is_403(auth):
    with pytest.raises(AuthError) as err:
        auth.authorize("Bearer admin-key-0000000001", ("editor",))
    assert err.value.status == 403


def test_allowed_role_passes(auth):
    assert auth.authorize("Bearer manager-key-00000003", ("editor", "manager")).role == "manager"


def test_no_users_configured_is_503():
    with pytest.raises(AuthError) as err:
        Authenticator({}).identify("Bearer anything-at-all-123")
    assert err.value.status == 503


def test_rejects_unknown_role():
    with pytest.raises(ValueError):
        parse_users(json.dumps({"some-long-key-0000001": {"name": "x", "role": "superuser"}}))


def test_rejects_short_keys():
    with pytest.raises(ValueError):
        parse_users(json.dumps({"short": {"name": "x", "role": "admin"}}))


def test_example_file_is_valid():
    from conftest import ROOT

    users = parse_users((ROOT / "auth_users.example.json").read_text())
    assert sorted(u.role for u in users.values()) == ["admin", "editor", "manager"]
