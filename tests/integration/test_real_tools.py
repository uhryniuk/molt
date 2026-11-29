import time

import pytest

import molt


def wait_for(predicate, timeout: float = 180, every: float = 3):
    deadline = time.monotonic() + timeout
    while True:
        result = predicate()
        if result or time.monotonic() > deadline:
            return result
        time.sleep(every)


def test_docker_smoke(run_example):
    r = run_example("docker_smoke", "integration says hi")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "  run   | integration says hi from alpine 3.20" in r.stdout
    assert "  build | " in r.stdout


def test_k8s_health_on_a_fresh_cluster(run_example):
    r = wait_for(lambda: (res := run_example("k8s_health")).returncode == 0 and res)
    assert r, "cluster never became healthy"
    assert "healthy" in r.stdout


@pytest.fixture
def crashing_pod():
    kubectl = molt.kubectl
    # kubectl run molt-crash --image=busybox:1.36 --restart=Always -- sh -c '...'
    kubectl.run["molt-crash"](
        "--", "sh", "-c", "echo boom; exit 1", image="busybox:1.36", restart="Always", _check=True
    )
    yield "molt-crash"
    kubectl.delete.pod("molt-crash", wait="false")  # wait=False would omit the flag (I6)


def test_k8s_health_reports_crashloop_with_logs(run_example, crashing_pod):
    r = wait_for(lambda: "boom" in (res := run_example("k8s_health", "--restarts", "1")).stdout and res)
    assert r, "crashing pod never showed up with logs"
    assert r.returncode == 1
    assert f"default/{crashing_pod}" in r.stdout
