"""With pytest, use the molt_fake fixture: installed with molt, no conftest needed.

It's a fake() that's closed (and verified) after each test. Configure it with
@pytest.mark.molt_fake(assert_all_called=False) or (record="...").
Run these tests with: pytest --pyargs molt.examples.testing.test_fixture

Covers: molt_fake
Run:    python -m molt.examples test_fixture --run
"""

import pytest

import molt as m


def deploy(version: str) -> bool:
    """The code under test."""
    m.kubectl.set.image("deploy/api", f"api=registry/api:{version}")
    return m.kubectl.rollout.status("deploy/api", _check=False).ok


def test_deploy_succeeds(molt_fake):
    molt_fake.on("kubectl", "set", "image").returns("deployment.apps/api image updated\n")
    molt_fake.on("kubectl", "rollout", "status").returns("successfully rolled out\n")
    assert deploy("1.2.3")
    assert molt_fake.called("kubectl", "set", "image", "deploy/api", "api=registry/api:1.2.3")


def test_deploy_reports_a_failed_rollout(molt_fake):
    molt_fake.on("kubectl", "set", "image")
    molt_fake.on("kubectl", "rollout", "status").fails(1, stderr="timed out\n")
    assert not deploy("1.2.4")


@pytest.mark.molt_fake(assert_all_called=False)
def test_with_options(molt_fake):
    molt_fake.on("kubectl")
    molt_fake.on("helm")  # unused: allowed by the marker
    deploy("1.2.5")
