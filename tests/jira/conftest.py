"""Jira test configuration: the one set of environment variable names the
jira tests read.

    JIRA_HOST_1                    jira instance host, e.g. "instance.atlassian.net"
    JIRA_KEY_1                     API key / bearer token for the instance
    JIRA_TEST_TICKET_KEY           a ticket key that exists on the test instance
    JIRA_TEST_WORKLOG_TICKET_KEY   a key with worklogs, for the worklog tests

The repo-root ``tests/conftest.py`` loads ``.env`` and puts the repo root on
``sys.path`` before this conftest is imported.
"""

import os

import pytest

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
            "(see tests/jira/conftest.py)"
        )
    return jira_env


@pytest.fixture
def no_jira_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Removes every JIRA env var for the duration of one test."""
    for name in JIRA_ENV_VARS:
        monkeypatch.delenv(name, raising=False)