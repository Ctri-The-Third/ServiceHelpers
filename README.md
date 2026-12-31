# ServiceHelpers
A collection of python helpers for interacting with Slack, Trello, Zendesk, Freshdesk, and Jira, and such.

Pre agentic AI, it was written wholly by hand.
Since agentic AI, I've been writing the actual functionality all by hand, and using locally hosted models for testing and QA: so the contents of the "tests" folder will have AI contributions.

This was created as a learning project for myself, and continues to see use in my automations :)
May it be of use to you! 
-C'tri

---

## Installation

Tested on Python 3.8 through 3.13.

One thing to know up front: you install **`CtrisServiceHelpers`**, but you import **`serviceHelpers`**.
The two names are not the same, and that trips everyone up the first time. PyPI also folds names to
lowercase, so the project page reads `ctrisservicehelpers` — that's the same package.

### From git

```
pip install git+https://git.i.ctri.co.uk/Ctri/ServiceHelpers.git
```

### From a downloaded release

```
pip install ctrisservicehelpers-4.2.0.tar.gz
```

### Check it worked

```python
import serviceHelpers
```

If that import succeeds, you're installed. Credentials are read from your environment, and
a `.env` file in your working directory is loaded automatically on import.
