"""Slack test configuration: the one set of environment variable names the
slack tests read.

    SLACK_TOKEN_TEST          bot/oauth token used by the test suite
    SLACK_TEST_CHANNEL_ID     channel the live tests post into
    SLACK_USERID_TEST         user whose profile the live tests fetch
    SLACK_WEBHOOK             optional webhook URL (deprecated path)

The repo-root ``tests/conftest.py`` loads ``.env`` and puts the repo root on
``sys.path`` before this conftest is imported.
"""

import os

import pytest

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
            "live slack tests (see tests/slack/conftest.py)"
        )
    return slack_env


@pytest.fixture
def no_slack_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Removes every SLACK env var for the duration of one test."""
    for name in SLACK_ENV_VARS:
        monkeypatch.delenv(name, raising=False)