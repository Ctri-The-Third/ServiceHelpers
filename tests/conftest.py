"""Shared test configuration for the ServiceHelpers test suite.

Conventions (see the writing-tests skill for the full rationale):

* The repo-root ``.env`` is loaded once, here, before any test module is
  imported. Test modules must not call ``load_dotenv()`` themselves.
* Each service declares exactly one set of environment variable names, here.
  No test module invents its own spellings.
* Credentials are resolved through fixtures that expose a ``.complete``
  property. Live tests skip cleanly when the credentials are absent; they
  never hard-fail because a developer's ``.env`` is incomplete.
* Markers are registered here: ``live`` (needs real credentials / network)
  and ``interactive`` (needs a human in the loop).

The one set of environment variable names the gmail tests read:

    GMAIL_REFRESH_TOKEN   OAuth2 refresh token for the test mailbox
    GMAIL_CLIENT_ID        client id of the installed app
    GMAIL_CLIENT_SECRET    client secret of the installed app
    GMAIL_SECRET_JSON      the full "installed" blob, as Google's console
                           downloads it. Accepted as a convenience and
                           decomposed into the two variables above.
    TEST_EMAIL             mailbox address under test
    GmailClientSecret      legacy name for GMAIL_CLIENT_SECRET; accepted so
                           older .env files keep working

The one set of environment variable names the jira tests read:

    JIRA_HOST_1                    jira instance host, e.g. "instance.atlassian.net"
    JIRA_KEY_1                     API key / bearer token for the instance
    JIRA_TEST_TICKET_KEY           a ticket key that exists on the test instance
    JIRA_TEST_WORKLOG_TICKET_KEY   a key with worklogs, for the worklog tests

The one set the slack tests read:

    SLACK_TOKEN_TEST          bot/oauth token used by the test suite
    SLACK_TEST_CHANNEL_ID     channel the live tests post into
    SLACK_USERID_TEST         user whose profile the live tests fetch
    SLACK_WEBHOOK             optional webhook URL (deprecated path)
"""

import os
import pathlib
import sys

import pytest
from dotenv import load_dotenv

# Make the repo root importable so `serviceHelpers` resolves no matter where
# pytest was invoked from. This replaces the per-file `sys.path.append("")`.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

# Load the repo-root .env before any test module is imported. Test modules read
# credentials from os.environ at import time, so this has to happen first;
# pytest imports conftest.py before it collects test modules.
load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env")


# Register marks used by the suite so pytest doesn't warn about them.
def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "live: tests that call out to a real third-party API"
    )
    config.addinivalue_line(
        "markers", "interactive: tests requiring live credentials and user input"
    )


# --------------------------------------------------------------------------
# Gmail
# --------------------------------------------------------------------------
GMAIL_ENV_VARS = (
    "GMAIL_REFRESH_TOKEN",
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "GMAIL_SECRET_JSON",
    "TEST_EMAIL",
    "GmailClientSecret",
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


# --------------------------------------------------------------------------
# Jira
# --------------------------------------------------------------------------
JIRA_ENV_VARS = (
    "JIRA_HOST_1",
    "JIRA_KEY_1",
    "JIRA_TEST_TICKET_KEY",
    "JIRA_TEST_WORKLOG_TICKET_KEY",
)


class JiraEnv:
    """The jira credentials as resolved from the environment."""

    def __init__(self, host: str, key: str,
                 test_ticket_key: str = "", test_worklog_ticket_key: str = "") -> None:
        self.host = host
        self.key = key
        self.test_ticket_key = test_ticket_key
        self.test_worklog_ticket_key = test_worklog_ticket_key

    @property
    def complete(self) -> bool:
        return bool(self.host and self.key)


def resolve_jira_env() -> JiraEnv:
    return JiraEnv(
        host=os.environ.get("JIRA_HOST_1", ""),
        key=os.environ.get("JIRA_KEY_1", ""),
        test_ticket_key=os.environ.get("JIRA_TEST_TICKET_KEY", ""),
        test_worklog_ticket_key=os.environ.get("JIRA_TEST_WORKLOG_TICKET_KEY", ""),
    )


@pytest.fixture(scope="session")
def jira_env() -> JiraEnv:
    return resolve_jira_env()


@pytest.fixture(scope="session")
def jira_env_or_skip(jira_env: JiraEnv) -> JiraEnv:
    if not jira_env.complete:
        pytest.skip(
            "JIRA_HOST_1 / JIRA_KEY_1 must be set for the live jira tests "
            "(see tests/conftest.py)"
        )
    return jira_env


@pytest.fixture
def no_jira_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Removes every JIRA env var for the duration of one test."""
    for name in JIRA_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


# --------------------------------------------------------------------------
# Slack
# --------------------------------------------------------------------------
SLACK_ENV_VARS = (
    "SLACK_TOKEN_TEST",
    "SLACK_TEST_CHANNEL_ID",
    "SLACK_USERID_TEST",
    "SLACK_WEBHOOK",
)


class SlackEnv:
    """The slack credentials as resolved from the environment."""

    def __init__(self, token: str, channel_id: str, user_id: str, webhook: str) -> None:
        self.token = token
        self.channel_id = channel_id
        self.user_id = user_id
        self.webhook = webhook

    @property
    def complete(self) -> bool:
        """True when a live post/update round trip is possible."""
        return bool(self.token and self.channel_id)


def resolve_slack_env() -> SlackEnv:
    return SlackEnv(
        token=os.environ.get("SLACK_TOKEN_TEST", ""),
        channel_id=os.environ.get("SLACK_TEST_CHANNEL_ID", ""),
        user_id=os.environ.get("SLACK_USERID_TEST", ""),
        webhook=os.environ.get("SLACK_WEBHOOK", ""),
    )


@pytest.fixture(scope="session")
def slack_env() -> SlackEnv:
    return resolve_slack_env()


@pytest.fixture(scope="session")
def slack_env_or_skip(slack_env: SlackEnv) -> SlackEnv:
    if not slack_env.complete:
        pytest.skip(
            "SLACK_TOKEN_TEST and SLACK_TEST_CHANNEL_ID must be set for the "
            "live slack tests (see tests/conftest.py)"
        )
    return slack_env


@pytest.fixture
def no_slack_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Removes every SLACK env var for the duration of one test."""
    for name in SLACK_ENV_VARS:
        monkeypatch.delenv(name, raising=False)