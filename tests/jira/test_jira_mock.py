"""Offline (mocked) tests for serviceHelpers.jira.

No credentials or network are required — `requests.get` is monkeypatched at
the module boundary. Live coverage lives in tests/jira/test_jira_live.py and needs:

    JIRA_HOST_1, JIRA_KEY_1   (see tests/jira/conftest.py)

Run with:  pytest tests/jira/test_jira_mock.py -m "not live and not interactive"

Known source defects are documented here as xfail(strict=True) tests; when a
defect is fixed the XPASS fails loudly and the marker should be removed.

Fakes must be real `requests.Response` instances: `ResponseBlock.__init__`
gates on `isinstance(response_object, requests.Response)` and anything else
takes the "Unknown error" branch. They must also accept the keyword
arguments `_common._request_and_validate` passes: url=, headers=, data=,
params=, timeout=.
"""

import json
from datetime import datetime

import pytest
import requests

from serviceHelpers._common import ResponseBlock
from serviceHelpers.jira import TIMESTAMP_FORMAT, Jira
from serviceHelpers.models.JiraDetails import JiraDetails
from serviceHelpers.models.JiraWorklog import JiraWorklog


class FakeResponse(requests.Response):
    """Real requests.Response stand-in (see module docstring)."""

    def __init__(self, payload, status_code=200):
        super().__init__()
        self.status_code = status_code
        if isinstance(payload, (dict, list)):
            content = json.dumps(payload).encode()
        else:
            content = str(payload).encode()
        self._content = content
        self._content_consumed = True


def make_details(**overrides):
    src = {
        "instanceName": "Test Instance",
        "instanceHost": "jira.example.com",
        "bearerToken": "secret-token",
        "instanceUserID": "user-123",
    }
    src.update(overrides)
    return JiraDetails().from_dict(src)


def make_get_fake(payload, status_code=200):
    """Return a requests.get stand-in that records the call it received."""
    captured = {}

    def fake_get(url, headers=None, data=None, params=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["data"] = data
        captured["params"] = params
        captured["timeout"] = timeout
        return FakeResponse(payload, status_code)

    fake_get.captured = captured
    return fake_get


def _worklog_payload():
    return {
        "worklogs": [
            {
                "author": {
                    "key": "author-key",
                    "emailAddress": "author@example.com",
                },
                "created": "2024-01-02T03:04:05.000678+0000",
                "timeSpentSeconds": 3600,
            },
            {
                # missing author -> JiraWorklog.is_valid is False -> filtered out
                "created": "2024-01-03T03:04:05.000678+0000",
                "timeSpentSeconds": 60,
            },
        ]
    }


# --------------------------------------------------------------------------
# JiraDetails
# --------------------------------------------------------------------------


def test_from_dict_maps_all_fields():
    details = make_details()
    assert details.name == "Test Instance"
    assert details.host == "jira.example.com"
    assert details.key == "secret-token"
    assert details.default_assignee == "user-123"


def test_from_dict_missing_keys_become_empty_strings():
    details = JiraDetails().from_dict({})
    assert details.name == ""
    assert details.host == ""
    assert details.key == ""
    assert details.default_assignee == ""


VALID_FLAG_BUG = (
    "models/JiraDetails.py decorates `valid` with pytest's `param`, so "
    "`JiraDetails.valid` is a ParameterSet object, not a bool, and `Jira.valid` "
    "is not a meaningful validity flag (issue #4)"
)


@pytest.mark.xfail(strict=True, reason=VALID_FLAG_BUG)
def test_valid_is_a_bool_for_a_fully_configured_instance():
    details = make_details()
    assert details.valid is True


@pytest.mark.xfail(strict=True, reason=VALID_FLAG_BUG)
def test_jira_valid_flag_reflects_config_validity():
    jira = Jira(make_details())
    assert jira.valid is True
    assert Jira(JiraDetails().from_dict({})).valid is False


# --------------------------------------------------------------------------
# Jira.__init__
# --------------------------------------------------------------------------


def test_init_stores_config_and_builds_basic_auth_headers():
    jira = Jira(make_details())
    assert jira.host == "jira.example.com"
    assert jira.name == "Test Instance"
    assert jira.token == "secret-token"
    assert jira.headers["Authorization"] == "Basic secret-token"
    assert jira.headers["Content-Type"] == "application/json"


# --------------------------------------------------------------------------
# fetch_whoami
# --------------------------------------------------------------------------


def test_fetch_whoami_returns_the_response_block(monkeypatch):
    payload = {"accountId": "user-123", "displayName": "Ada Lovelace"}
    fake_get = make_get_fake(payload)
    monkeypatch.setattr(requests, "get", fake_get)

    block = Jira(make_details()).fetch_whoami()

    assert fake_get.captured["url"] == "https://jira.example.com/rest/api/3/myself"
    assert isinstance(block, ResponseBlock)
    assert block.okay is True
    assert block.content == payload


def test_fetch_whoami_unauthorised_marks_block_not_okay(monkeypatch):
    monkeypatch.setattr(
        requests, "get", make_get_fake({"errorMessages": ["unauthorised"]}, 401)
    )

    block = Jira(make_details()).fetch_whoami()

    assert block.okay is False
    assert "Unrecognised token" in block.error
    # requests.Response.__bool__ is `.ok` (status < 400), so an error response
    # is falsy and ResponseBlock.__init__ takes its else-branch: content is
    # left as {} even when the payload was valid JSON.
    assert block.content == {}


# --------------------------------------------------------------------------
# fetch_jira_ticket
# --------------------------------------------------------------------------

def test_fetch_jira_ticket_parses_the_api_payload(monkeypatch):
    payload = {
        "key": "GSDSE-1",
        "fields": {
            "summary": "Example ticket",
            "description": "A longer description",
            "assignee": {
                "key": "assignee-key",
                "accountId": "assignee-account",
                "displayName": "Ada Lovelace",
                "emailAddress": "ada@example.com",
            },
            "priority": {"name": "High"},
            "status": {"name": "In Progress"},
            "created": "2024-01-02T03:04:05.000678+0000",
            "updated": "2024-02-03T04:05:06.000789+0000",
        },
    }
    fake_get = make_get_fake(payload)
    monkeypatch.setattr(requests, "get", fake_get)

    block = Jira(make_details()).fetch_jira_ticket("GSDSE-1")

    assert fake_get.captured["url"] == "https://jira.example.com/rest/api/3/issue/GSDSE-1"
    assert isinstance(block, ResponseBlock)
    assert block.okay is True
    ticket = block.content  # fetch_jira_ticket replaces .content with a JiraTicket
    assert ticket.key == "GSDSE-1"
    assert ticket.summary == "Example ticket"
    assert ticket.description == "A longer description"
    # from_dict assigns assignee_id from "key" then overwrites it with "accountId"
    assert ticket.assignee_id == "assignee-account"
    assert ticket.assignee_name == "Ada Lovelace"
    assert ticket.assignee_email == "ada@example.com"
    assert ticket.priority == "High"
    assert ticket.status == "In Progress"
    assert ticket.created == datetime.strptime(
        payload["fields"]["created"], TIMESTAMP_FORMAT
    )
    assert ticket.updated == datetime.strptime(
        payload["fields"]["updated"], TIMESTAMP_FORMAT
    )


def test_fetch_jira_ticket_connection_error_marks_block_not_okay(monkeypatch):
    def fake_get(url, headers=None, data=None, params=None, timeout=None):
        raise ConnectionError("no route to host")

    monkeypatch.setattr(requests, "get", fake_get)

    block = Jira(make_details()).fetch_jira_ticket("GSDSE-1")
    # _common catches the builtin ConnectionError and returns an error block;
    # fetch_jira_ticket leaves .content as {} because `if r:` is falsy.
    assert isinstance(block, ResponseBlock)
    assert block.okay is False
    assert "Couldn't connect" in block.error
    assert block.content == {}


def test_fetch_jira_ticket_non_200_marks_block_not_okay(monkeypatch):
    monkeypatch.setattr(requests, "get", make_get_fake("nope", 404))

    block = Jira(make_details()).fetch_jira_ticket("GSDSE-1")
    assert isinstance(block, ResponseBlock)
    assert block.okay is False
    # 404 body is not valid JSON, so ResponseBlock sets error to the
    # JSONDecodeError and content to {}
    assert block.content == {}


# --------------------------------------------------------------------------
# fetch_jira_tickets (JQL search)
# --------------------------------------------------------------------------


def test_fetch_jira_tickets_indexes_by_key(monkeypatch):
    payload = {
        "issues": [
            {"key": "GSDSE-1", "fields": {"summary": "First"}},
            {"key": "GSDSE-2", "fields": {"summary": "Second"}},
        ]
    }
    fake_get = make_get_fake(payload)
    monkeypatch.setattr(requests, "get", fake_get)

    tickets = Jira(make_details()).fetch_jira_tickets("project = GSDSE")
    assert set(tickets) == {"GSDSE-1", "GSDSE-2"}
    assert tickets["GSDSE-1"].summary == "First"


def test_fetch_jira_tickets_sends_jql_as_a_query_parameter(monkeypatch):
    fake_get = make_get_fake({"issues": []})
    monkeypatch.setattr(requests, "get", fake_get)

    Jira(make_details()).fetch_jira_tickets("project = GSDSE")
    assert "?jql=" in fake_get.captured["url"], (
        "fetch_jira_tickets must send the JQL as a query parameter"
    )


def test_fetch_jira_tickets_error_body_does_not_raise(monkeypatch):
    monkeypatch.setattr(
        requests,
        "get",
        make_get_fake({"errorMessages": ["Project does not exist"]}, 400),
    )

    tickets = Jira(make_details()).fetch_jira_tickets("project = NOPE")
    assert tickets == {}


def test_fetch_jira_tickets_uses_cloud_or_onprem_endpoint(monkeypatch):
    fake_get = make_get_fake({"issues": []})
    monkeypatch.setattr(requests, "get", fake_get)

    Jira(make_details(instanceHost="example.atlassian.net")).fetch_jira_tickets(
        "project = GSDSE"
    )
    assert "/rest/api/3/search/jql?" in fake_get.captured["url"]

    Jira(make_details()).fetch_jira_tickets("project = GSDSE")
    assert "/rest/api/2/search?" in fake_get.captured["url"]
    assert "/rest/api/3/search/jql" not in fake_get.captured["url"]


# --------------------------------------------------------------------------
# fetch_worklogs_for_jira_ticket
# --------------------------------------------------------------------------

def test_fetch_worklogs_parses_and_filters(monkeypatch):
    fake_get = make_get_fake(_worklog_payload())
    monkeypatch.setattr(requests, "get", fake_get)

    block = Jira(make_details()).fetch_worklogs_for_jira_ticket("GSDSE-1")

    assert (
        fake_get.captured["url"]
        == "https://jira.example.com/rest/api/2/issue/GSDSE-1/worklog"
    )
    assert isinstance(block, ResponseBlock)
    assert block.okay is True
    # on success the helper replaces .content with the filtered worklog list
    worklogs = block.content
    assert isinstance(worklogs, list)
    assert len(worklogs) == 1, "only worklogs with an author and a real created date are valid"
    assert worklogs[0].author_key == "author-key"
    assert worklogs[0].author_email == "author@example.com"
    assert worklogs[0].duration_seconds == 3600
    assert worklogs[0].created.year == 2024
    assert all(isinstance(w, JiraWorklog) for w in worklogs)


def test_fetch_worklogs_200_without_worklogs_key_leaves_content_untouched(monkeypatch):
    monkeypatch.setattr(requests, "get", make_get_fake({"error": "x"}))

    block = Jira(make_details()).fetch_worklogs_for_jira_ticket("GSDSE-1")
    # a 200 response is "okay" even when the payload has no "worklogs" key:
    # the helper only rewrites .content inside the `"worklogs" in content`
    # guard, so the raw parsed payload is passed through as-is
    assert block.okay is True
    assert block.content == {"error": "x"}


def test_fetch_worklogs_error_status_yields_empty_content(monkeypatch):
    monkeypatch.setattr(requests, "get", make_get_fake({"error": "x"}, 401))

    block = Jira(make_details()).fetch_worklogs_for_jira_ticket("GSDSE-1")
    assert block.okay is False
    assert "Unrecognised token" in block.error
    # same falsy-response path as the whoami test above: a 401 response is
    # falsy, so ResponseBlock.__init__ leaves content as {} regardless of payload
    assert block.content == {}


# --------------------------------------------------------------------------
# _common retry behaviour, as seen through the jira helpers
# --------------------------------------------------------------------------


def test_rate_limited_request_is_retried(monkeypatch):
    slept = []
    monkeypatch.setattr("time.sleep", lambda seconds: slept.append(seconds))

    responses = [FakeResponse({"rate": "exceeded"}, 429), FakeResponse({"accountId": "user-123"})]

    def fake_get(url, headers=None, data=None, params=None, timeout=None):
        return responses.pop(0)

    monkeypatch.setattr(requests, "get", fake_get)

    block = Jira(make_details()).fetch_whoami()

    assert block.okay is True
    assert block.content == {"accountId": "user-123"}
    assert slept == [1], "429 triggers the pow(retry, 2) back-off"