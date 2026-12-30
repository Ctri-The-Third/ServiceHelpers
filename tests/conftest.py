"""Shared test configuration for the ServiceHelpers test suite.

Only cross-service setup lives here:

* ``sys.path`` — the repo root is made importable so ``serviceHelpers``
  resolves no matter where pytest was invoked from. This replaces the
  per-file ``sys.path.append("")``.
* ``.env`` — the repo-root ``.env`` is loaded once, before any test module
  is imported. Test modules must not call ``load_dotenv()`` themselves.

Each service's credentials live in that service's own conftest:

    tests/gmail/conftest.py    GmailEnv, gmail_env, no_gmail_env
    tests/jira/conftest.py     JiraEnv, jira_env, jira_env_or_skip, no_jira_env
    tests/slack/conftest.py    SlackEnv, slack_env, slack_env_or_skip, no_slack_env

Markers (``live``, ``interactive``) are registered in the repo-root
``pytest.ini``.

Conventions (see the writing-tests skill for the full rationale):

* Each service declares exactly one set of environment variable names, in
  its own conftest. No test module invents its own spellings.
* Credentials are resolved through fixtures that expose a ``.complete``
  property. Live tests skip cleanly when the credentials are absent; they
  never hard-fail because a developer's ``.env`` is incomplete.
* Test file names are unique across the suite (``test_jira_mock.py``, not
  ``test_mock.py``), so pytest's default import mode cannot collide.
"""

import pathlib
import sys

from dotenv import load_dotenv

# Make the repo root importable so `serviceHelpers` resolves no matter where
# pytest was invoked from. This replaces the per-file `sys.path.append("")`.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

# Load the repo-root .env before any test module is imported. Test modules read
# credentials from os.environ at import time, so this has to happen first;
# pytest imports conftest.py before it collects test modules.
load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env")