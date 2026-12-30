"""Offline tests for the gmail helper.

These need no credentials and no network: the Google API surface is faked so the
auth branching, file round-trips and pagination logic can be exercised
deterministically. Anything that genuinely requires Google's servers lives in
test_gmail_live.py.

Tests marked with @pytest.mark.xfail(strict=True) assert the *intended*
behaviour of serviceHelpers/gmail.py rather than what the module currently
does. They are expected to fail against current source and to start passing
once the noted defect is fixed — at which point strict xfail turns that into a
loud failure telling us to drop the marker.
"""

import json
from datetime import datetime, timezone

import pytest
from google.oauth2.credentials import Credentials

from serviceHelpers import gmail as gmail_module
from serviceHelpers.gmail import (
    Gmail,
    InvalidCredentialsException,
    extract_clientid_clientsecret_from_secretjson,
    load_pickled_credentials,
    load_token,
    make_new_token,
    make_new_token_from_refresh_bits,
    save_token,
)

TEST_EMAIL_ADDRESS = "mock-tests@ctri.co.uk"

SECRET_JSON = json.dumps(
    {
        "installed": {
            "client_id": "mock-client-id.apps.googleusercontent.com",
            "client_secret": "mock-client-secret",
        }
    }
)


@pytest.fixture
def real_credentials():
    """A Credentials object indistinguishable from a real one, to the fields we use."""
    return Credentials(
        "mock-access-token",
        "mock-refresh-token",
        token_uri="https://oauth2.googleapis.com/token",
        client_id="mock-client-id.apps.googleusercontent.com",
        client_secret="mock-client-secret",
    )


@pytest.fixture
def no_build(monkeypatch):
    """Stop Gmail.__init__ from reaching Google's discovery document."""
    calls = []

    def fake_build(*args, **kwargs):
        calls.append({"args": args, "kwargs": kwargs})
        return object()  # the service object is opaque to everything under test

    monkeypatch.setattr(gmail_module, "build", fake_build)
    return calls


# --- secret json parsing -------------------------------------------------


def test_extract_clientid_clientsecret_from_secretjson_accepts_a_string():
    client_id, client_secret = extract_clientid_clientsecret_from_secretjson(SECRET_JSON)
    assert client_id == "mock-client-id.apps.googleusercontent.com"
    assert client_secret == "mock-client-secret"


def test_extract_clientid_clientsecret_from_secretjson_raises_on_garbage():
    with pytest.raises((json.JSONDecodeError, KeyError, TypeError)):
        extract_clientid_clientsecret_from_secretjson("not json at all")


# --- pickled token round trip --------------------------------------------


def test_save_then_load_pickled_credentials_round_trips(tmp_path, real_credentials):
    token_path = tmp_path / "oauth_token.secret"
    save_token(real_credentials, str(token_path))

    loaded = load_pickled_credentials(str(token_path))

    assert loaded.refresh_token == real_credentials.refresh_token
    assert loaded.token_uri == real_credentials.token_uri


def test_load_pickled_credentials_raises_file_not_found_for_a_missing_path(tmp_path):
    missing = tmp_path / "does_not_exist.secret"
    with pytest.raises(FileNotFoundError):
        load_pickled_credentials(str(missing))


def test_load_pickled_credentials_raises_invalid_credentials_for_an_expired_token(
    tmp_path,
):
    """An unreadable/invalid token must be surfaced, not silently returned."""
    token_path = tmp_path / "expired.secret"
    # `expired` is a read-only property derived from `expiry`, so pin it there.
    expired = Credentials(
        None,
        refresh_token="mock-refresh-token",
        expiry=datetime(2000, 1, 1, tzinfo=timezone.utc),
    )
    assert not expired.valid
    save_token(expired, str(token_path))

    with pytest.raises(InvalidCredentialsException):
        load_pickled_credentials(str(token_path))


@pytest.mark.xfail(
    strict=True, reason="load_token() discards the credentials it loads"
)
def test_load_token_returns_the_loaded_credentials(tmp_path, real_credentials):
    """load_token is documented to return a Credentials object.

    Currently it calls load_pickled_credentials() and throws the result away,
    so it always returns None and Gmail(token_file_path=...) is constructed
    with credentials=None.
    """
    token_path = tmp_path / "oauth_token.secret"
    save_token(real_credentials, str(token_path))

    creds = load_token(str(token_path))

    assert creds is not None
    assert creds.refresh_token == real_credentials.refresh_token


@pytest.mark.xfail(
    strict=True, reason="InvalidCredentialsException derives from BaseException"
)
def test_invalid_credentials_exception_is_catchable_as_an_exception():
    """InvalidCredentialsException must derive from Exception.

    It currently derives from BaseException, which means a bare
    `except Exception` around Gmail() will not catch a bad token, and pytest
    reports it as an error rather than a failure.
    """
    assert issubclass(InvalidCredentialsException, Exception)


# --- auth method selection in Gmail.__init__ -------------------------------


def test_init_uses_a_supplied_token_object_without_touching_the_network(
    real_credentials, no_build
):
    helper = Gmail(TEST_EMAIL_ADDRESS, "mock", token=real_credentials)

    assert helper.credentials is real_credentials
    assert helper.user_email == TEST_EMAIL_ADDRESS
    assert helper.friendly_name == "mock"
    assert len(no_build) == 1


def test_init_builds_a_service_from_the_supplied_token(real_credentials, no_build):
    Gmail(TEST_EMAIL_ADDRESS, "mock", token=real_credentials)

    assert no_build[0]["args"] == ("gmail", "v1")
    assert no_build[0]["kwargs"]["credentials"] is real_credentials


@pytest.mark.xfail(
    strict=True, reason="blocked by load_token() returning None"
)
def test_init_accepts_a_token_file_path(no_build, tmp_path, real_credentials):
    """Gmail(token_file_path=...) is a supported entry point in the docstring.

    Blocked by load_token() returning None; see the matching xfail test above.
    """
    token_path = tmp_path / "oauth_token.secret"
    save_token(real_credentials, str(token_path))

    helper = Gmail(TEST_EMAIL_ADDRESS, "mock", token_file_path=str(token_path))

    assert helper.credentials is not None


def test_init_rejects_no_credentials_at_all(no_build):
    with pytest.raises(ValueError) as excinfo:
        Gmail(TEST_EMAIL_ADDRESS, "mock")

    assert "Must provide either" in str(excinfo.value)


def test_init_rejects_a_partial_refresh_token_triple(no_build):
    """client_id without client_secret must not silently construct a helper."""
    with pytest.raises(ValueError):
        Gmail(TEST_EMAIL_ADDRESS, "mock", refresh_token="mock-refresh-token")


def test_init_builds_credentials_from_the_refresh_token_triple(no_build, monkeypatch):
    seen = {}

    def fake_from_bits(refresh_token, client_id, client_secret):
        seen.update(
            refresh_token=refresh_token,
            client_id=client_id,
            client_secret=client_secret,
        )
        return Credentials("mock-token", refresh_token)

    monkeypatch.setattr(
        gmail_module, "make_new_token_from_refresh_bits", fake_from_bits
    )

    helper = Gmail(
        TEST_EMAIL_ADDRESS,
        "mock",
        refresh_token="mock-refresh-token",
        client_id="mock-client-id",
        client_secret="mock-client-secret",
    )

    assert seen == {
        "refresh_token": "mock-refresh-token",
        "client_id": "mock-client-id",
        "client_secret": "mock-client-secret",
    }
    assert helper.credentials is not None


# --- refresh-token credential building ------------------------------------


def test_make_new_token_from_refresh_bits_accepts_a_dict_client_secret(monkeypatch):
    """client_secret may arrive as a str or a dict; a dict is serialised before use."""
    refreshed = []

    monkeypatch.setattr(gmail_module, "Request", type("FakeRequest", (), {}))
    monkeypatch.setattr(
        Credentials, "refresh", lambda self, request: refreshed.append(request)
    )

    creds = make_new_token_from_refresh_bits(
        "mock-refresh-token",
        "mock-client-id",
        {"client_secret": "mock-client-secret"},
    )

    assert creds.refresh_token == "mock-refresh-token"
    assert creds.client_secret == '{"client_secret": "mock-client-secret"}'
    assert refreshed, "creds.refresh() should have been called"


def test_make_new_token_from_refresh_bits_uses_the_google_token_uri_by_default(
    monkeypatch,
):
    monkeypatch.setattr(gmail_module, "Request", type("FakeRequest", (), {}))
    monkeypatch.setattr(Credentials, "refresh", lambda self, request: None)

    creds = make_new_token_from_refresh_bits(
        "mock-refresh-token", "mock-client-id", "mock-client-secret"
    )

    assert creds.token_uri == "https://oauth2.googleapis.com/token"


def test_make_new_token_returns_none_when_the_secrets_file_is_missing(
    tmp_path, no_gmail_env
):
    """A missing client secrets file is logged and swallowed, returning None.

    The ambient GMAIL_* credentials are cleared first (via the no_gmail_env
    fixture): this test is about the missing file, and must not pass or fail
    depending on what happens to be configured in the environment.
    """
    assert make_new_token(str(tmp_path / "no_secrets.secret")) is None


# --- make_new_credentials_by_paste (headless auth flow) ---------------------


@pytest.fixture
def fake_flow(monkeypatch):
    """Replace InstalledAppFlow with a stand-in that records calls.

    Returns the flow instance plus the captured code passed to fetch_token().
    """
    captured = {}

    class FakeFlow:
        credentials = Credentials("mock-pasted-access-token")

        def authorization_url(self, access_type=None, prompt=None):
            captured["authorization_url"] = {
                "access_type": access_type,
                "prompt": prompt,
            }
            return ("https://accounts.google.com/o/mock-auth", "mock-state")

        def fetch_token(self, code=None):
            captured["code"] = code
            captured["fetch_token_called"] = True

    class FakeInstalledAppFlow:
        @staticmethod
        def from_client_config(client_secrets, scopes, redirect_uri=None):
            captured["client_secrets"] = client_secrets
            captured["scopes"] = scopes
            captured["redirect_uri"] = redirect_uri
            return FakeFlow()

    monkeypatch.setattr(gmail_module, "InstalledAppFlow", FakeInstalledAppFlow)
    return captured


def test_make_new_credentials_by_paste_exchanges_the_pasted_code_for_credentials(
    monkeypatch, fake_flow
):
    pasted = "http://localhost:8080/?code=mock-auth-code&scope=gmail.readonly"
    monkeypatch.setattr("builtins.input", lambda prompt="": pasted)

    creds = gmail_module.make_new_credentials_by_paste(SECRET_JSON)

    assert fake_flow["code"] == "mock-auth-code"
    assert creds is not None
    assert fake_flow["scopes"] == gmail_module.SCOPES


def test_make_new_credentials_by_paste_returns_none_when_no_code_is_pasted(
    monkeypatch, fake_flow
):
    """A URL without a `code` param must be reported, not turned into a bad token."""
    monkeypatch.setattr("builtins.input", lambda prompt="": "http://localhost:8080/")

    assert gmail_module.make_new_credentials_by_paste(SECRET_JSON) is None
    assert "fetch_token_called" not in fake_flow


def test_make_new_credentials_by_paste_accepts_a_dict_secret(
    monkeypatch, fake_flow
):
    monkeypatch.setattr("builtins.input", lambda prompt="": "http://localhost:8080/?code=mock-auth-code")

    gmail_module.make_new_credentials_by_paste({"installed": {}})

    assert fake_flow["client_secrets"] == {"installed": {}}


# --- thread listing / pagination -----------------------------------------


class FakeThreadsResource:
    """Stand-in for service.users().threads(), paging through canned responses."""

    def __init__(self, pages):
        self._pages = list(pages)
        self.calls = []

    def list(self, userId=None, q=None, pageToken=None):
        self.calls.append({"userId": userId, "q": q, "pageToken": pageToken})

        resource = self

        class Call:
            def execute(self_inner):
                index = len(resource.calls) - 1
                return resource._pages[index]

        return Call()


class FakeUsers:
    """Stand-in for service.users() — returns self so .users().threads() chains."""

    def __init__(self, pages):
        self._threads = FakeThreadsResource(pages)

    def users(self):
        return self

    def threads(self):
        return self._threads

    @property
    def threads_resource(self):
        return self._threads


def _helper_with_pages(pages, no_build):
    helper = Gmail.__new__(Gmail)
    helper.friendly_name = "mock"
    helper.user_email = TEST_EMAIL_ADDRESS
    helper.service = FakeUsers(pages)
    return helper, helper.service


def test_list_threads_matching_query_uses_me_as_the_user_id(no_build):
    helper, captured = _helper_with_pages([{"threads": [{"id": "t1"}]}], no_build)

    threads = helper.list_threads_matching_query(query="label:UNREAD")

    assert threads == [{"id": "t1"}]
    assert captured.threads_resource.calls[0]["userId"] == "me"
    assert captured.threads_resource.calls[0]["q"] == "label:UNREAD"


def test_list_threads_matching_query_defaults_to_unread_inbox(no_build):
    helper, captured = _helper_with_pages([{"threads": []}], no_build)

    helper.list_threads_matching_query()

    assert captured.threads_resource.calls[0]["q"] == "label:UNREAD label:INBOX"


def test_list_threads_matching_query_returns_empty_when_no_threads_key(no_build):
    """An empty mailbox response has no 'threads' key and must not raise."""
    helper, _captured = _helper_with_pages([{}], no_build)

    assert helper.list_threads_matching_query() == []


def test_list_threads_matching_query_follows_pagination_tokens(no_build):
    pages = [
        {"threads": [{"id": "t1"}], "nextPageToken": "page-2"},
        {"threads": [{"id": "t2"}], "nextPageToken": "page-3"},
        {"threads": [{"id": "t3"}]},
    ]
    helper, captured = _helper_with_pages(pages, no_build)

    threads = helper.list_threads_matching_query()

    assert [t["id"] for t in threads] == ["t1", "t2", "t3"]
    page_tokens = [c["pageToken"] for c in captured.threads_resource.calls]
    assert page_tokens == [None, "page-2", "page-3"]


@pytest.mark.xfail(
    strict=True,
    reason="only the first page is guarded against a missing 'threads' key",
)
def test_list_threads_matching_query_survives_a_later_page_with_no_threads_key(
    no_build,
):
    """A page with no 'threads' key must not lose the pages already collected.

    gmail.py guards the first response with `if "threads" in response` but then
    does `threads.extend(response["threads"])` unconditionally inside the
    pagination loop, so a later page without the key raises KeyError. The broad
    `except Exception` swallows it, prints a traceback and returns None — every
    thread found so far is thrown away.
    """
    pages = [
        {"threads": [{"id": "t1"}], "nextPageToken": "page-2"},
        {},
    ]
    helper, _captured = _helper_with_pages(pages, no_build)

    assert helper.list_threads_matching_query() == [{"id": "t1"}]


def test_list_threads_matching_query_swallows_errors_and_returns_none(no_build):
    """Current behaviour: exceptions are printed and None returned implicitly."""

    class Exploding:
        def users(self):
            raise RuntimeError("boom")

    helper = Gmail.__new__(Gmail)
    helper.service = Exploding()

    assert helper.list_threads_matching_query() is None