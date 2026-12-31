"""Offline (mocked) tests for serviceHelpers.slack.

No credentials or network are required — `requests.post`/`requests.get` are
monkeypatched at the module boundary. Live coverage lives in
tests/test_slack_live.py and needs:

    SLACK_TOKEN_TEST, SLACK_TEST_CHANNEL_ID   (see tests/slack/conftest.py)

Run with:  pytest tests/test_slack_mock.py -m "not live and not interactive"

Known source defects are documented here as xfail(strict=True) tests; when a
defect is fixed the XPASS fails loudly and the marker should be removed.
"""

import json
from datetime import datetime, timezone

import pytest
import requests

from serviceHelpers.slack import slack


class FakeResponse:
    """Minimal stand-in for requests.Response."""

    def __init__(self, payload, status_code=200):
        if isinstance(payload, (dict, list)):
            content = json.dumps(payload).encode()
        else:
            content = str(payload).encode()
        self.content = content
        self.text = content.decode()
        self.status_code = status_code


@pytest.fixture
def helper():
    return slack(token="xoxb-test-token")


@pytest.fixture
def captured_posts(monkeypatch):
    """Patch requests.post and record every call; serve canned payloads."""
    calls = []

    def install(*payloads):
        queue = list(payloads)

        def fake_post(url, data=None, headers=None, params=None, **kwargs):
            calls.append({"url": url, "data": data, "headers": headers, "params": params})
            if queue:
                return queue.pop(0)
            return FakeResponse({"ok": True, "ts": "0000.0000"})

        monkeypatch.setattr(requests, "post", fake_post)
        return calls

    return install


@pytest.fixture
def captured_gets(monkeypatch):
    """Patch requests.get and record every call; serve canned payloads."""
    calls = []

    def install(*payloads):
        queue = list(payloads)

        def fake_get(url, headers=None, data=None, params=None, **kwargs):
            calls.append({"url": url, "headers": headers, "data": data, "params": params})
            if queue:
                return queue.pop(0)
            return FakeResponse({"ok": True})

        monkeypatch.setattr(requests, "get", fake_get)
        return calls

    return install


# --------------------------------------------------------------------------
# construction / headers
# --------------------------------------------------------------------------


def test_init_stores_credentials(helper):
    assert helper.token == "xoxb-test-token"
    assert helper.webhook == ""


def test_default_headers_carry_bearer_token(helper):
    headers = helper._get_default_headers()
    assert headers["Authorization"] == "Bearer xoxb-test-token"
    assert headers["Content-type"] == "application/json; charset=utf-8"


@pytest.mark.xfail(
    strict=True,
    reason=(
        "slack.__init__ does not validate token format; the old test_slack.py "
        "carried this as xfail('Expected action not yet implemented'). Validation "
        "is intended behaviour that is not yet written."
    ),
)
def test_init_rejects_malformed_token_format():
    with pytest.raises(ValueError):
        slack(token="not-a-valid-token")


# --------------------------------------------------------------------------
# post_to_slack_via_token
# --------------------------------------------------------------------------


def test_post_builds_expected_body_and_returns_ts(helper, captured_posts):
    calls = captured_posts(FakeResponse({"ok": True, "ts": "1704110405.000100"}))

    ts = helper.post_to_slack_via_token("hello", "C12345")

    assert len(calls) == 1
    assert calls[0]["url"] == "https://slack.com/api/chat.postMessage"
    body = json.loads(calls[0]["data"])
    assert body == {"channel": "C12345", "text": "hello", "unfurl_links": True}
    assert calls[0]["headers"]["Authorization"] == "Bearer xoxb-test-token"
    assert ts == "1704110405.000100"


def test_post_includes_thread_ts_and_attachments_when_given(helper, captured_posts):
    calls = captured_posts(FakeResponse({"ok": True, "ts": "1.0"}))

    helper.post_to_slack_via_token(
        "reply", "C12345", parent_ts="999.000", unfurl=False, attachment=[{"text": "a"}]
    )

    body = json.loads(calls[0]["data"])
    assert body["thread_ts"] == "999.000"
    assert body["unfurl_links"] is False
    assert body["attachments"] == [{"text": "a"}]


def test_post_error_response_returns_empty_string(helper, captured_posts):
    captured_posts(FakeResponse({"ok": False, "error": "channel_not_found"}))

    assert helper.post_to_slack_via_token("hello", "C12345") == ""


@pytest.mark.xfail(
    strict=True,
    reason=(
        "serviceHelpers/slack.py _get_ts_from_post_response catches "
        "requests.JSONDecodeError, but json.loads raises json.JSONDecodeError "
        "(the parent class), so malformed API responses raise instead of "
        "returning ''."
    ),
)
def test_post_with_unparseable_response_returns_empty_string(helper, captured_posts):
    captured_posts(FakeResponse("this is not json"))

    assert helper.post_to_slack_via_token("hello", "C12345") == ""


# --------------------------------------------------------------------------
# fetch_messages
# --------------------------------------------------------------------------


def test_fetch_messages_accumulates_across_pages(helper, captured_posts):
    page_one = FakeResponse({"ok": True, "messages": [{"ts": "3.0"}, {"ts": "2.0"}]})
    page_two = FakeResponse({"ok": True, "messages": [{"ts": "1.0"}]})
    page_three = FakeResponse({"ok": True, "messages": []})
    captured_posts(page_one, page_two, page_three)

    messages = helper.fetch_messages("C12345")

    assert [m["ts"] for m in messages] == ["3.0", "2.0", "1.0"]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "serviceHelpers/slack.py fetch_messages sets `oldest = since.timestamp` "
        "without calling it, so the API receives a bound-method object instead "
        "of an epoch timestamp."
    ),
)
def test_fetch_messages_converts_since_to_epoch_timestamp(helper, captured_posts):
    calls = captured_posts(FakeResponse({"ok": True, "messages": []}))
    since = datetime(2024, 1, 1, tzinfo=timezone.utc)

    helper.fetch_messages("C12345", since=since)

    assert calls[0]["params"]["oldest"] == since.timestamp()


@pytest.mark.xfail(
    strict=True,
    reason=(
        "serviceHelpers/slack.py fetch_messages misspells the Slack API "
        "parameter as 'includsive', so Slack ignores the intended inclusive flag."
    ),
)
def test_fetch_messages_sends_correctly_spelled_params(helper, captured_posts):
    calls = captured_posts(FakeResponse({"ok": True, "messages": []}))

    helper.fetch_messages("C12345")

    assert "inclusive" in calls[0]["params"], (
        "params sent to conversations.history must spell 'inclusive' correctly"
    )


# --------------------------------------------------------------------------
# fetch_user_profile / get_message_info
# --------------------------------------------------------------------------


def test_fetch_user_profile_returns_profile_on_ok(helper, captured_gets):
    calls = captured_gets(
        FakeResponse(
            {"ok": True, "profile": {"display_name": "Ada", "email": "ada@example.com"}}
        )
    )

    profile = helper.fetch_user_profile("U12345")

    assert profile["display_name"] == "Ada"
    assert calls[0]["url"] == "https://slack.com/api/users.profile.get"
    assert calls[0]["params"] == {"user": "U12345"}


def test_fetch_user_profile_non_string_id_returns_empty_dict(helper, captured_gets):
    calls = captured_gets()
    assert helper.fetch_user_profile(12345) == {}
    assert calls == []


def test_fetch_user_profile_not_ok_returns_empty_dict(helper, captured_gets):
    captured_gets(FakeResponse({"ok": False, "error": "user_not_found"}))
    assert helper.fetch_user_profile("U12345") == {}


def test_get_message_info_finds_matching_timestamp(helper, captured_gets):
    captured_gets(FakeResponse({"ok": True, "messages": [{"ts": "1704110405.000100", "text": "hi"}]}))

    info = helper.get_message_info("C12345", "1704110405.000100")
    assert info["ts"] == "1704110405.000100"


def test_get_message_info_mismatched_timestamp_returns_empty_dict(helper, captured_gets):
    captured_gets(FakeResponse({"ok": True, "messages": [{"ts": "1.0"}]}))
    assert helper.get_message_info("C12345", "2.0") == {}


# --------------------------------------------------------------------------
# update_message
# --------------------------------------------------------------------------


def test_update_message_success_returns_ts(helper, captured_posts):
    calls = captured_posts(FakeResponse({"ok": True, "ts": "1704110405.000100"}))

    ts = helper.update_message("C12345", "1704110405.000100", "edited text")

    assert ts == "1704110405.000100"
    body = json.loads(calls[0]["data"])
    assert body == {
        "channel": "C12345",
        "ts": "1704110405.000100",
        "text": "edited text",
    }


def test_update_message_error_response_returns_empty_string(helper, captured_posts):
    captured_posts(FakeResponse({"ok": False, "error": "message_not_found"}))
    assert helper.update_message("C12345", "1.0", "text") == ""


def test_update_message_unparseable_response_returns_empty_string(helper, captured_posts):
    captured_posts(FakeResponse("not json"))
    # update_message wraps its json.loads in a broad except, unlike
    # _get_ts_from_post_response — so this path degrades gracefully today.
    assert helper.update_message("C12345", "1.0", "text") == ""