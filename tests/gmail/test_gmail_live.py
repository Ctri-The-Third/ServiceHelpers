"""Live integration tests for the gmail helper.

Every test here that touches Google is marked ``live`` and skips unless the
credentials are configured. The variable names are the single set defined in
tests/gmail/conftest.py:

    GMAIL_REFRESH_TOKEN   the OAuth2 refresh token for the test mailbox
    GMAIL_CLIENT_ID        client id of the installed app
    GMAIL_CLIENT_SECRET    client secret of the installed app
    GMAIL_SECRET_JSON      the "installed" blob, as Google's console downloads
                           it. Used in place of the two variables above when
                           they are absent — this is what CI stores.
    TEST_EMAIL             mailbox address under test

Run the offline half with:

    pytest -m "not live and not interactive"

The two tests that need a human at a browser (the installed-app consent flow
and the local-server redirect) are marked ``interactive`` and are excluded by
default for the same reason.
"""

import pytest

from serviceHelpers.gmail import (
    SCOPES,
    Gmail,
    InvalidCredentialsException,
    load_pickled_credentials,
    load_token,
    make_new_credentials,
    make_new_token,
    make_new_token_from_refresh_bits,
    save_token,
)

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def env(gmail_env):
    """The resolved gmail credentials, skipping the module if they are incomplete."""
    if not gmail_env.complete:
        pytest.skip(
            "GMAIL_REFRESH_TOKEN plus GMAIL_CLIENT_ID/GMAIL_CLIENT_SECRET "
            "(or GMAIL_SECRET_JSON) must be set — see tests/gmail/conftest.py"
        )
    return gmail_env


@pytest.fixture(scope="module")
def credentials(env):
    """Real Credentials built the way production builds them: from refresh bits.

    The client *secret* has to be the secret itself. Passing the GMAIL_SECRET_JSON
    blob here (as an earlier revision of this file did) hands Google a JSON string
    where it expects the secret, and the refresh fails.
    """
    return make_new_token_from_refresh_bits(
        env.refresh_token, env.client_id, env.client_secret
    )


@pytest.fixture(scope="module")
def helper(env, credentials):
    """A Gmail helper wired exactly the way the CI workflow wires it."""
    return Gmail(env.test_email, "live-test", token=credentials)


@pytest.fixture(scope="module")
def secret_json_file(env, tmp_path_factory):
    """The client secrets blob written to a temp dir, as make_new_token expects.

    The tests this replaced wrote gcloud_secrets.secret into the working
    directory and never cleaned it up.
    """
    path = tmp_path_factory.mktemp("gmail-secrets") / "gcloud_secrets.secret"
    path.write_text(env.secret_json)
    return path


# --- credential construction ------------------------------------------------


def test_refresh_bits_produce_valid_credentials(credentials):
    assert credentials.valid, "refresh token exchange failed; check GMAIL_REFRESH_TOKEN"
    assert not credentials.expired


def test_refresh_bits_use_the_client_id_from_the_environment(credentials, env):
    """make_new_token_from_refresh_bits must be given the real client_id, not a stub."""
    assert credentials.client_id == env.client_id


def test_scopes_cover_gmail_readonly():
    assert SCOPES == ["https://www.googleapis.com/auth/gmail.readonly"]


@pytest.mark.interactive
def test_make_new_token_reads_a_secrets_file_from_disk(secret_json_file):
    """The installed-app flow: opens a browser and waits for the redirect."""
    assert make_new_token(str(secret_json_file)) is not None


@pytest.mark.interactive
def test_make_credentials_from_secret_json(env):
    """The paste-the-URL flow: spins up a local server and waits for the code."""
    assert make_new_credentials(env.secret_json) is not None


# --- live API round trip ---------------------------------------------------


def test_gmail_service_is_built(helper):
    assert helper.service is not None
    assert helper.service.users().threads().list(userId="me", q="") is not None


def test_list_threads_returns_a_list(helper):
    threads = helper.list_threads_matching_query(query="label:UNREAD label:INBOX")

    assert threads is not None, (
        "list_threads_matching_query swallowed an exception and returned None; "
        "check the printed traceback"
    )
    assert isinstance(threads, list)


def test_thread_ids_are_strings_when_threads_exist(helper):
    threads = helper.list_threads_matching_query(query="label:INBOX")

    for thread in threads:
        assert isinstance(thread["id"], str)
        assert thread["id"]


def test_a_nonsense_query_returns_no_threads_and_does_not_raise(helper):
    """A query matching nothing is a valid empty result, not an error."""
    threads = helper.list_threads_matching_query(query="subject:no-such-query-zzz-42")

    assert threads == []


def test_a_saved_token_can_be_read_back(tmp_path, credentials):
    """Prove the pickle round trip survives a real Credentials object.

    This is the path production uses when token_file_path= is supplied, and the
    path load_token() is supposed to serve.
    """
    token_path = tmp_path / "live_oauth_token.secret"
    save_token(credentials, str(token_path))

    reloaded = load_pickled_credentials(str(token_path))

    assert reloaded is not None
    assert reloaded.valid


@pytest.mark.xfail(
    strict=True, reason="load_token() discards the credentials it loads"
)
def test_load_token_returns_the_saved_credentials(tmp_path, credentials):
    """load_token is annotated `-> Credentials` but has no return statement."""
    token_path = tmp_path / "live_oauth_token.secret"
    save_token(credentials, str(token_path))

    reloaded = load_token(str(token_path))

    assert reloaded is not None
    assert reloaded.valid


def test_an_invalid_token_is_reported_as_invalid_credentials(tmp_path):
    """The exception is raised, and it is catchable — see the xfail test in
    test_gmail_mock.py for why that only works under pytest.raises."""
    token_path = tmp_path / "bad_oauth_token.secret"
    save_token(_expired_credentials(), str(token_path))

    with pytest.raises(InvalidCredentialsException):
        load_pickled_credentials(str(token_path))


def _expired_credentials():
    from datetime import datetime, timezone

    from google.oauth2.credentials import Credentials

    return Credentials(
        None,
        refresh_token="live-test-refresh-token",
        expiry=datetime(2000, 1, 1, tzinfo=timezone.utc),
    )