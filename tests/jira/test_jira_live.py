"""Live tests for serviceHelpers.jira — real credentials, real network.

Required environment variables (see tests/jira/conftest.py):

    JIRA_HOST_1                    jira instance host, e.g. "instance.atlassian.net"
    JIRA_KEY_1                     API key / bearer token for the instance
    JIRA_TEST_TICKET_KEY           a ticket key that exists on the test instance
    JIRA_TEST_WORKLOG_TICKET_KEY   a key with worklogs, for the worklog tests

Run with:  pytest tests/test_jira_live.py -m live

The whole file skips cleanly when the credentials are absent; individual tests
skip when their ticket-key variable is not set. The old tests/test_jira.py
carried a module-level skip claiming Jira deprecated the /rest/api/2 endpoints;
if that is true for your instance, these tests will fail rather than skip —
that is a signal to rework serviceHelpers/jira.py, not to silence the tests.
"""

import pytest

from serviceHelpers.jira import Jira
from serviceHelpers.models.JiraDetails import JiraDetails

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def jira_client(jira_env_or_skip) -> Jira:
    details = JiraDetails().from_dict(
        {
            "instanceName": "live-test",
            "instanceHost": jira_env_or_skip.host,
            "bearerToken": jira_env_or_skip.key,
            "instanceUserID": "",
        }
    )
    client = Jira(details)
    assert client.host == jira_env_or_skip.host
    return client


FETCH_JIRA_TICKET_BUG = (
    "serviceHelpers/jira.py fetch_jira_ticket passes the ResponseBlock itself "
    "to JiraTicket.from_dict -> TypeError; the helper cannot fetch a single "
    "ticket until it unwraps `results.content` (see tests/test_jira_mock.py)"
)

FETCH_WORKLOGS_BUG = (
    "serviceHelpers/jira.py fetch_worklogs_for_jira_ticket calls "
    "_request_and_validate, which is not defined -> NameError at call time"
)


def test_fetch_jira_ticket_live(jira_client, jira_env_or_skip):
    if not jira_env_or_skip.test_ticket_key:
        pytest.skip("JIRA_TEST_TICKET_KEY not set")
    ticket_key = jira_env_or_skip.test_ticket_key
    response = jira_client.fetch_jira_ticket(ticket_key)
    assert response 
    ticket = response.content
    assert ticket.key == ticket_key, (
        f"live fetch of {ticket_key} returned an empty ticket — check "
        "JIRA_HOST_1/JIRA_KEY_1 and whether the /rest/api/2 endpoints still exist"
    )
    assert ticket.summary


def test_fetch_jira_tickets_live(jira_client, jira_env_or_skip):
    if not jira_env_or_skip.test_ticket_key:
        pytest.skip("JIRA_TEST_TICKET_KEY not set")
    tickets = jira_client.fetch_jira_tickets(f"key = {jira_env_or_skip.test_ticket_key}")
    assert jira_env_or_skip.test_ticket_key in tickets


def test_fetch_worklogs_live(jira_client:Jira, jira_env_or_skip):
    if not jira_env_or_skip.test_worklog_ticket_key:
        pytest.skip("JIRA_TEST_WORKLOG_TICKET_KEY not set")
    response = jira_client.fetch_worklogs_for_jira_ticket(
        jira_env_or_skip.test_worklog_ticket_key
    )
    assert response 
    
    worklogs = response.content
    assert isinstance(worklogs, list)
    assert worklogs
    # A ticket that was never worked legitimately has an empty list, so only
    # assert the type and validity of whatever came back.
    
    for worklog in worklogs:
        assert worklog.is_valid