"""Real docker / kubectl. CI runs these on Ubuntu with Docker and a kind cluster."""

import os

import pytest

if os.environ.get("MOLT_INTEGRATION") != "1":
    pytest.skip("set MOLT_INTEGRATION=1 to run against real docker/kubectl", allow_module_level=True)
