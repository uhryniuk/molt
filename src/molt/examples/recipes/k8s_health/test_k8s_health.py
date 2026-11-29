"""How to test a molt script: fake the commands, call main(), check output and calls.

Run with: uv run pytest src/molt/examples/recipes/k8s_health
"""

from typing import Any

from molt.examples.recipes.k8s_health.__main__ import main


def node(name: str, ready: bool = True) -> dict[str, Any]:
    return {"metadata": {"name": name}, "status": {"conditions": [{"type": "Ready", "status": str(ready)}]}}


def pod(
    name: str, phase: str = "Running", *, ready: bool = True, restarts: int = 0, waiting: str = ""
) -> dict[str, Any]:
    state = {"waiting": {"reason": waiting}} if waiting else {"running": {}}
    container = {"ready": ready, "restartCount": restarts, "state": state}
    return {
        "metadata": {"namespace": "default", "name": name},
        "status": {"phase": phase, "containerStatuses": [container]},
    }


def test_healthy_cluster(molt_fake, capsys):
    molt_fake.on("kubectl", "get", "nodes").returns(json={"items": [node("cp-0")]})
    molt_fake.on("kubectl", "get", "pods").returns(json={"items": [pod("api"), pod("job", "Succeeded", ready=False)]})

    assert main() == 0

    out = capsys.readouterr().out
    assert "pods: 2 (1 Running, 1 Succeeded)" in out
    assert out.rstrip().endswith("healthy")
    assert not molt_fake.called("kubectl", "logs")


def test_unhealthy_pods_get_their_logs_fetched(molt_fake, capsys):
    molt_fake.on("kubectl", "get", "nodes").returns(json={"items": [node("cp-0"), node("w-0", ready=False)]})
    molt_fake.on("kubectl", "get", "pods").returns(
        json={"items": [pod("api", ready=False, restarts=7, waiting="CrashLoopBackOff"), pod("worker", "Pending")]},
    )
    molt_fake.on("kubectl", "logs").calls(lambda call: f"panic in {call.args[-1]}\n")

    assert main("--context", "prod") == 1

    out = capsys.readouterr().out
    assert "w-0                            NotReady" in out
    assert "! default/api: CrashLoopBackOff, 7 restarts, not ready" in out
    assert "panic in api" in out
    assert "panic in worker" in out
    # every call carried the baked --context, and logs were requested the way kubectl expects
    assert all(call.args[0] == "--context=prod" for call in molt_fake.calls)
    assert molt_fake.called("kubectl", "logs", "api", n="default", tail=5, all_containers=True)


def test_unreachable_cluster(molt_fake, capsys):
    molt_fake.on("kubectl", "get", "nodes").fails(1, stderr="connection refused")
    assert main() == 2
    assert "cluster unreachable: connection refused" in capsys.readouterr().err


def test_kubectl_missing(molt_fake, capsys):
    # Nothing registered for kubectl: inside the fake it doesn't exist, on any machine.
    assert main() == 2
    assert "kubectl isn't installed" in capsys.readouterr().err
