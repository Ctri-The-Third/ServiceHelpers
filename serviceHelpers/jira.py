import json
import logging
import urllib.parse

import requests

from serviceHelpers.models.JiraDetails import JiraDetails
from serviceHelpers.models.JiraTicket import JiraTicket
from serviceHelpers.models.JiraWorklog import JiraWorklog
from serviceHelpers._common import ResponseBlock, _post_and_validate, _get_and_validate

LO = logging.getLogger("jira")
TIMESTAMP_FORMAT = r"%Y-%m-%dT%H:%M:%S.%f%z"


class Jira:
    """Represents a single Jira instance, accepting necessary methods to use the API.
    Exposes methods for fetching tickets.
    """

    def __init__(self, config: JiraDetails) -> None:

        config: JiraDetails
        self.valid = config.valid
        self.host = config.host
        self.name = config.name
        self.token = config.key
        self.headers = {
            "Content-Type": "application/json",
            "Authorization": f"{config.token_type} {self.token}",
        }
        self.logger = LO

    def fetch_whoami(self) -> ResponseBlock:
        "runs the myself endpoint"
        url = f"https://{self.host}/rest/api/3/myself"
        results = _get_and_validate(url, self.headers)
        return results


    def fetch_jira_ticket(self, key: str) -> ResponseBlock:
        "Takes a jira key or ID and gets the returned issue"
        url = f"https://{self.host}/rest/api/3/issue/{key}"
        r = _get_and_validate(url, self.headers)
        if r:
            r.content = JiraTicket().from_dict(r.content)
        return r

    def fetch_jira_tickets(self, jql, fields: list = []) -> dict:
        "takes a JQL string, encodes it, send its to Jira, and returns a dict of tickets, with the ticket ID (PRJ-123) as the dict key"

        jql = urllib.parse.quote(jql)
        if len(fields) == 0:
            fields = [
                "key",
                "summary",
                "description",
                "priority",
                "assignee",
                "created",
                "updated",
            ]

        if "atlassian.net" in self.host:
            url = f"https://{self.host}/rest/api/3/search/jql?jql={jql}&fields={','.join(fields)}"
        else:
            url = f"https://{self.host}/rest/api/2/search?jql={jql}&fields={','.join(fields)}"

        r = _get_and_validate(url, self.headers)
        if not r:
            self.logger.error("Couldn't fetch results because %s", r.error)
        found_tickets = r.content.get("issues", [])
        tickets_dict = {}
        for ticket in found_tickets:

            new_ticket = JiraTicket().from_dict(ticket)

            tickets_dict[ticket["key"]] = new_ticket
            # print(json.dumps(ticket,indent=2))
        return tickets_dict

    def fetch_worklogs_for_jira_ticket(self, ticket_key: str) -> ResponseBlock:
        "takes a ticket key and returns the worklogs for it"

        url = f"https://{self.host}/rest/api/2/issue/{ticket_key}/worklog"
        results = _get_and_validate(url, self.headers)
        
        worklogs = []
        if results and "worklogs" in results.content:
            for worklog in results.content["worklogs"]:
                parsed_worklog = JiraWorklog().from_json(worklog)
                if parsed_worklog.is_valid:
                    worklogs.append(parsed_worklog)
                else:
                    self.logger.warning("Discarded invalid worklog for %s", ticket_key)
            results.content = worklogs 
        return results


def _request_and_validate_old(url, headers, body=None) -> dict:
    "internal method to request and return results from Jira"

    try:
        result = requests.get(url=url, headers=headers, data=body)
    except ConnectionError as e:
        LO.error("Couldn't connect to Jira %s - %s", url, e)
        return {}
    if result.status_code != 200:
        LO.error(
            "Got an invalid response on the endpoint %s: %s - %s ",
            url,
            result.status_code,
            result.content,
        )
        return {}
    try:
        parsed_content = json.loads(result.content)
    except json.JSONDecodeError as e:
        LO.error("Couldn't parse JSON from Jira - %s", e)
        return {}
    return parsed_content
