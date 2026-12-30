import os
import pathlib

import pytest
from dotenv import load_dotenv

# Load the repo-root .env before any test module is imported. Test modules read
# credentials from os.environ at import time, so this has to happen first;
# pytest imports conftest.py before it collects test modules.
load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env")

# The one set of environment variable names the gmail tests read. No test module
# should invent its own; add new names here and document them below.
#
#   GMAIL_REFRESH_TOKEN   OAuth2 refresh token for the test mailbox
#   GMAIL_CLIENT_ID        client id of the installed app
#   GMAIL_CLIENT_SECRET    client secret of the installed app
#   GMAIL_SECRET_JSON      the full "installed" blob, as Google's console
#                          downloads it. Accepted as a convenience and
#                          decomposed into the two variables above.
#   TEST_EMAIL             mailbox address under test
GMAIL_ENV_VARS = (
    "GMAIL_REFRESH_TOKEN",
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "GMAIL_SECRET_JSON",
    "TEST_EMAIL",
    "GmailClientSecret"
)


class GmailEnv:
    """The gmail credentials as resolved from the environment.

    ``client_id`` and ``client_secret`` come from GMAIL_CLIENT_ID /
    GMAIL_CLIENT_SECRET when those are set, and otherwise from the
    GMAIL_SECRET_JSON blob — the shape the CI workflow already stores. Either
    way the rest of the suite sees the same two strings.
    """

    def __init__(self, refresh_token, client_id, client_secret, secret_json, test_email):
        self.refresh_token = refresh_token
        self.client_id = client_id
        self.client_secret = client_secret
        self.secret_json = secret_json
        self.test_email = test_email

    @property
    def complete(self):
        return bool(
            self.refresh_token
            and self.client_id
            and self.client_secret
            and self.test_email
        )


def resolve_gmail_env():
    """Read the canonical gmail variable names out of the environment."""
    secret_json = os.environ.get("GMAIL_SECRET_JSON")
    client_id = os.environ.get("GMAIL_CLIENT_ID")
    client_secret = os.environ.get("GMAIL_CLIENT_SECRET")

    if secret_json and not (client_id and client_secret):
        from serviceHelpers.gmail import extract_clientid_clientsecret_from_secretjson

        blob_id, blob_secret = extract_clientid_clientsecret_from_secretjson(secret_json)
        client_id = client_id or blob_id
        client_secret = client_secret or blob_secret

    return GmailEnv(
        os.environ.get("GMAIL_REFRESH_TOKEN"),
        client_id,
        client_secret,
        secret_json,
        os.environ.get("TEST_EMAIL"),
    )


@pytest.fixture(scope="session")
def gmail_env():
    """The resolved gmail credentials. May be incomplete; tests skip if so."""
    return resolve_gmail_env()


@pytest.fixture
def no_gmail_env(monkeypatch):
    """Clear every gmail variable so a test cannot depend on ambient credentials."""
    for name in GMAIL_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


# Register marks used by the suite so pytest doesn't warn about them.
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "interactive: tests requiring live credentials and user input"
    )
    config.addinivalue_line(
        "markers", "live: tests that call out to a real third-party API"
    )