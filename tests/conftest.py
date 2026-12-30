import os
import pathlib

from dotenv import load_dotenv

# Load the repo-root .env before any test module is imported. Test modules read
# credentials from os.environ at import time, so this has to happen first;
# pytest imports conftest.py before it collects test modules.
load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env")

# Register marks used by the suite so pytest doesn't warn about them.
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "interactive: tests requiring live credentials and user input"
    )
    config.addinivalue_line(
        "markers", "live: tests that call out to a real third-party API"
    )
    config.addinivalue_line(
        "markers",
        "buggy: asserts intended behaviour of a module with a known defect",
    )