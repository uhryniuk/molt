"""docker_smoke and k8s_health against fake tools (see fakes.py)."""

from pathlib import Path

import pytest

from tests.e2e.fakes import FAKE_DOCKER, FAKE_KUBECTL

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def log(tmp_path, monkeypatch):
    path = tmp_path / "calls.log"
    monkeypatch.setenv("FAKE_LOG", str(path))
    monkeypatch.setenv("FAKE_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("FAKE_FIXTURES", str(FIXTURES))
    return lambda: path.read_text().splitlines() if path.exists() else []


@pytest.fixture
def docker(fake_bin, log):
    fake_bin("docker", FAKE_DOCKER)
    return log


@pytest.fixture
def kubectl(fake_bin, log, monkeypatch):
    fake_bin("kubectl", FAKE_KUBECTL)
    monkeypatch.setenv("FAKE_PODS", "pods_healthy.json")
    return log


# docker_smoke --------------------------------------------------------------------


def test_docker_smoke(run_example, docker):
    r = run_example("docker_smoke", "hi there")

    assert r.returncode == 0, r.stderr
    assert "docker 27.3.1" in r.stdout
    assert "  build | #1 [internal] load build definition from Dockerfile" in r.stdout
    assert "  build | #2 [1/1] FROM docker.io/library/alpine:3.20" in r.stdout  # stderr merged
    assert "(8.5 MB, arm64)" in r.stdout
    assert "  run   | hi there from alpine 3.20.3" in r.stdout
    calls = docker()
    build = next(c for c in calls if c.startswith("docker build"))
    assert "--build-arg=MESSAGE=hi there" in build
    assert "--progress=plain" in build
    assert calls[-1].startswith("docker rmi --force molt-smoke:")


def test_docker_smoke_cleans_up_after_failure(run_example, docker, monkeypatch):
    monkeypatch.setenv("FAKE_FAIL", "build")
    r = run_example("docker_smoke")
    assert r.returncode == 1
    assert "failed: " in r.stderr
    assert docker()[-1].startswith("docker rmi --force")


def test_docker_smoke_daemon_down(run_example, docker, monkeypatch):
    monkeypatch.setenv("FAKE_DAEMON", "down")
    r = run_example("docker_smoke")
    assert r.returncode == 1
    assert "daemon isn't reachable" in r.stderr
    assert not any(c.startswith("docker build") for c in docker())


def test_docker_smoke_without_docker(run_example, monkeypatch, tmp_path):
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))  # CI runners ship a real /usr/bin/docker
    r = run_example("docker_smoke")
    assert r.returncode == 1
    assert "isn't installed" in r.stderr


# k8s_health ----------------------------------------------------------------------


def test_k8s_health_healthy(run_example, kubectl):
    r = run_example("k8s_health")
    assert r.returncode == 0, r.stderr
    assert "cp-0" in r.stdout
    assert "pods: 3 (2 Running, 1 Succeeded)" in r.stdout
    assert r.stdout.rstrip().endswith("healthy")
    assert not any("logs" in c for c in kubectl())


def test_k8s_health_unhealthy_fetches_logs(run_example, kubectl, monkeypatch):
    monkeypatch.setenv("FAKE_PODS", "pods_unhealthy.json")
    r = run_example("k8s_health", "--context", "prod")

    assert r.returncode == 1
    assert "! default/api-7f9: CrashLoopBackOff, 7 restarts, not ready" in r.stdout
    assert "! default/worker-2: Pending" in r.stdout
    assert "panic: cannot connect to db (api-7f9)" in r.stdout
    assert "unhealthy: 2 pod(s)" in r.stdout
    calls = kubectl()
    assert all(c.startswith("kubectl --context=prod ") for c in calls)  # baked global flag
    assert "kubectl --context=prod get pods --all-namespaces -o json" in calls
    assert "kubectl --context=prod logs -n default --tail=5 --all-containers api-7f9" in calls


def test_k8s_health_cluster_down(run_example, kubectl, monkeypatch):
    monkeypatch.setenv("FAKE_CLUSTER", "down")
    r = run_example("k8s_health")
    assert r.returncode == 2
    assert "cluster unreachable" in r.stderr
