"""Report on a Kubernetes cluster's health; exits non-zero if anything is wrong.

    python -m molt.examples.recipes.k8s_health [--context NAME] [--restarts N]

Shows: binding global flags with m.bake (kubectl --context=...), nested
subcommands (kubectl.get.pods), JSON output, scoped timeouts, and fetching
logs for several pods concurrently from threads.

Covers: bake, Result.json, options(timeout)
Requires: kubectl
"""

import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import molt as m


def arg(argv: list[str], name: str, default: str | None = None) -> str | None:
    return argv[argv.index(name) + 1] if name in argv else default


def problems(pod: dict[str, Any], max_restarts: int) -> list[str]:
    status = pod["status"]
    containers = status.get("containerStatuses", [])
    found = []
    if status["phase"] not in ("Running", "Succeeded"):
        found.append(status["phase"])
    for c in containers:
        waiting = c.get("state", {}).get("waiting", {}).get("reason")
        if waiting:
            found.append(waiting)
        if c.get("restartCount", 0) >= max_restarts:
            found.append(f"{c['restartCount']} restarts")
    if status["phase"] == "Running" and not all(c.get("ready") for c in containers):
        found.append("not ready")
    return found


def main(*argv: str) -> int:
    args = list(argv)
    context, max_restarts = arg(args, "--context"), int(arg(args, "--restarts", "3") or 3)
    if not hasattr(m, "kubectl"):
        print("kubectl isn't installed", file=sys.stderr)
        return 2
    kubectl = m.bake(m.kubectl, context=context) if context else m.kubectl

    with m.options(timeout=60):  # an unreachable API server shouldn't hang us
        nodes = kubectl.get.nodes(o="json", _check=False)  # kubectl get nodes -o json
        if not nodes:
            print(f"cluster unreachable: {nodes.stderr.strip()}", file=sys.stderr)
            return 2
        pods = kubectl.get.pods(all_namespaces=True, o="json").json()["items"]

    print("nodes:")
    nodes_ok = True
    for node in nodes.json()["items"]:
        ready = next(c["status"] for c in node["status"]["conditions"] if c["type"] == "Ready")
        nodes_ok &= ready == "True"
        print(f"  {node['metadata']['name']:<30} {'Ready' if ready == 'True' else 'NotReady'}")

    phases: Counter[str] = Counter(p["status"]["phase"] for p in pods)
    print(f"pods: {len(pods)} ({', '.join(f'{n} {phase}' for phase, n in sorted(phases.items()))})")

    unhealthy = [(p, why) for p in pods if (why := problems(p, max_restarts))]
    for pod, why in unhealthy:
        print(f"  ! {pod['metadata']['namespace']}/{pod['metadata']['name']}: {', '.join(why)}")

    def tail(pod: dict[str, Any]) -> m.Result:
        # Threads don't inherit m.options scopes (they're context-local), so be explicit.
        meta = pod["metadata"]
        return kubectl.logs(meta["name"], n=meta["namespace"], tail=5, all_containers=True, _timeout=30, _check=False)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for (pod, _), logs in zip(unhealthy, pool.map(tail, [p for p, _ in unhealthy]), strict=True):
            print(f"\n--- {pod['metadata']['name']} (last 5 lines) ---")
            print(logs.stdout.rstrip() or logs.stderr.rstrip() or "(no logs)")

    healthy = nodes_ok and not unhealthy
    print("\nhealthy" if healthy else f"\nunhealthy: {len(unhealthy)} pod(s)")
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
