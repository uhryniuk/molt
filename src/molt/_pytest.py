r"""pytest plugin: the ``molt_fake`` fixture, registered by the ``pytest11`` entry point.

Nothing to configure. Only pytest imports this module, so pytest is not a
dependency of molt.

Example:
    def test_deploy(molt_fake):
        molt_fake.on("kubectl", "apply").returns("configured\\n")
        assert deploy() == 0

    @pytest.mark.molt_fake(assert_all_called=False)
    def test_lenient(molt_fake): ...

    @pytest.mark.molt_fake(record="tests/cassettes/deploy.json")
    def test_recorded(molt_fake): ...  # records on the first run, replays after
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest

from molt.testing import Fake, fake

_FAILED = pytest.StashKey[bool]()


def pytest_configure(config: pytest.Config) -> None:
    """Register the marker so --strict-markers accepts it."""
    config.addinivalue_line(
        "markers",
        "molt_fake(assert_all_called=True, record=None): configure the molt_fake fixture",
    )


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Remember whether the test body failed, so teardown doesn't pile on."""
    report = yield
    if report.when == "call":
        item.stash[_FAILED] = report.failed
    return report


@pytest.fixture
def molt_fake(request: pytest.FixtureRequest) -> Generator[Fake]:
    """A ``molt.testing.fake()`` active for the test; verified at teardown if the test passed."""
    marker = request.node.get_closest_marker("molt_fake")
    options: dict[str, Any] = dict(marker.kwargs) if marker else {}
    sh = fake(**options)
    sh.__enter__()
    try:
        yield sh
    finally:
        sh.close(verify=not request.node.stash.get(_FAILED, False))
