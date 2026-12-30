"""Live integration tests for the gmail helper.

These call the real Gmail API and need real credentials in the repo-root .env
(loaded by tests/conftest.py):

    GMAIL_REFRESH_TOKEN=...   the OAuth2 refresh token for the test mailbox
    GMAIL_SECRET_JSON=...     the "installed" client secrets blob, as JSON

If either is missing the whole module skips, so the suite stays green on a
checkout with no credentials. Run the offline half with:

    pytest -m "not live and not interactive"
"""

import os

import pytest

from serviceHelpers.gmail import (
    SCOPES,
    Gmail,
    extract_clientid_clientsecret_from_secretjson,
    load_token,
    make_new_token_from_refresh_bits,
)

TEST_EMAIL_ADDRESS = os.environ.get("TEST_EMAIL", "github-tests@ctri.co.uk")

REFRESH_TOKEN = os.environ.get("GMAIL_REFRESH_TOKEN")
SECRET_JSON = os.environ.get("GMAIL_SECRET_JSON")

LIVE_CREDENTIALS_AVAILABLE = bool(REFRESH_TOKEN) and bool(SECRET_JSON)

requires_live = pytest.mark.live
skip_without_credentials = pytest.mark.skipif(
    not LIVE_CREDENTIALS_AVAILABLE,
    reason="GMAIL_REFRESH_TOKEN and GMAIL_SECRET_JSON must be set (see tests/test_gmail_live.py)",
)


@pytest.fixture(scope="module")
def credentials(client_id_from_secrets):
    """Real Credentials built the way production builds them: from refresh bits."""
    if not LIVE_CREDENTIALS_AVAILABLE:
        pytest.skip("live gmail credentials not configured")
    return make_new_token_from_refresh_bits(
        REFRESH_TOKEN, client_id_from_secrets, SECRET_JSON
    )


@pytest.fixture(scope="module")
def client_id_from_secrets():
    client_id, _secret = extract_clientid_clientsecret_from_secretjson(SECRET_JSON)
    return client_id


@pytest.fixture(scope="module")
def helper(credentials, client_id_from_secrets):
    """A Gmail helper wired exactly the way the CI workflow wires it."""
    return Gmail(TEST_EMAIL_ADDRESS, "live-test", token=credentials)


# --- credential construction ------------------------------------------------


@skip_without_credentials
def test_refresh_bits_produce_valid_credentials(
    credentials, client_id_from_secrets
):
    assert credentials.valid, "refresh token exchange failed; check GMAIL_REFRESH_TOKEN"
    assert not credentials.expired


@skip_without_credentials
def test_refresh_bits_use_the_client_id_from_the_secret_blob(
    credentials, client_id_from_secrets
):
    """make_new_token_from_refresh_bits must be given the real client_id, not a stub."""
    assert credentials.client_id == client_id_from_secrets


@skip_without_credentials
def test_scopes_cover_gmail_readonly():
    assert SCOPES == ["https://www.googleapis.com/auth/gmail.readonly"]


# --- live API round trip ---------------------------------------------------


@skip_without_credentials
def test_gmail_service_is_built(helper):
    assert helper.service is not None
    assert helper.service.users().threads().list(userId="me", q="") is not None


@skip_without_credentials
def test_list_threads_returns_a_list(helper):
    threads = helper.list_threads_matching_query(query="label:INBOX")

    assert threads is not None, (
        "list_threads_matching_query swallowed an exception and returned None; "
        "check the printed traceback"
    )
    assert isinstance(threads, list)


@skip_without_credentials
def test_thread_ids_are_strings_when_threads_exist(helper):
    threads = helper.list_threads_matching_query(query="label:INBOX")

    for thread in threads:
        assert isinstance(thread["id"], str)
        assert thread["id"]


@skip_without_credentials
def test_a_nonsense_query_returns_no_threads_and_does_not_raise(helper):
    """A query matching nothing is a valid empty result, not an error."""
    threads = helper.list_threads_matching_query(query="subject:no-such-query-zzz-42")

    assert threads == []


@skip_without_credentials
def test_live_token_can_be_saved_and_reloaded(tmp_path, credentials):
    """Prove the pickle round trip survives a real Credentials object.

    This is the path production uses when token_file_path= is supplied, and the
    path that load_token() is supposed to serve.
    """
    from serviceHelpers.gmail import save_token

    token_path = tmp_path / "live_oauth_token.secret"
    save_token(credentials, str(token_path))

    reloaded = load_token(str(token_path))

    assert reloaded is not None, (
        "load_token() returned None: it does not return the value it loads"
    )
    assert reloaded.valid