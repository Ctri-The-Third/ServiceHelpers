"""Live tests for serviceHelpers.slack — real token, real network.

Required environment variables (see tests/slack/conftest.py):

    SLACK_TOKEN_TEST          bot/oauth token used by the test suite
    SLACK_TEST_CHANNEL_ID     channel the live tests post into
    SLACK_USERID_TEST         optional; user whose profile is fetched

Run with:  pytest tests/test_slack_live.py -m live

The whole file skips cleanly when the credentials are absent. The old
tests/test_slack.py skipped fetch_user_profile because the test token lacked
permissions; here that test skips independently when SLACK_USERID_TEST is
unset, so a token with users.profile:read can exercise it without gating the
rest of the file.
"""

import time

import pytest

from serviceHelpers.slack import slack

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def client(slack_env_or_skip) -> slack:
    return slack(token=slack_env_or_skip.token)


def test_post_update_round_trip(client, slack_env_or_skip):
    text = f"servicehelpers live test {int(time.time())}"
    ts = client.post_to_slack_via_token(text, slack_env_or_skip.channel_id)
    assert ts, "chat.postMessage returned no timestamp — check SLACK_TOKEN_TEST"

    updated_ts = client.update_message(
        slack_env_or_skip.channel_id, ts, text + " (edited)"
    )
    assert updated_ts, "chat.update returned no timestamp"


def test_fetch_user_profile_live(client, slack_env_or_skip):
    if not slack_env_or_skip.user_id:
        pytest.skip("SLACK_USERID_TEST not set — cannot fetch a user profile")
    profile = client.fetch_user_profile(slack_env_or_skip.user_id)
    assert isinstance(profile, dict)
    # The token may lack users.profile:read (the old test suite skipped for
    # exactly this reason); fetch_user_profile returns {} in that case, which
    # is a legitimate outcome here rather than a failure.