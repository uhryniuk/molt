"""Column output as rows: result.table() turns ps, df, docker ps, kubectl get, ... into dicts.

Keys come from the header line. Multi-word headers and values with spaces
("Up 2 hours", "7 (2m ago)") stay whole, empty cells are "", and a footer
after a blank line is skipped. table(columns=[...]) renames the columns.

Covers: Result.table
Run:    python -m molt.examples table --run
"""

import molt as m

# Stand-in for m.kubectl.get.pods(), which prints exactly this kind of table:
pods = m.printf(
    "NAME        READY   STATUS             RESTARTS      AGE\n"
    "api-7f9c    1/1     Running            0             3d\n"
    "worker-2b1  0/1     CrashLoopBackOff   7 (2m ago)    3d\n",
)
for pod in pods.table():
    print(pod["NAME"], pod["STATUS"], pod["RESTARTS"])

crashing = [p["NAME"] for p in pods.table() if p["STATUS"] != "Running"]
print(crashing)

print(pods.table(columns=["name", "ready", "status", "restarts", "age"])[0])

# Real tools work the same way. Headers can differ between systems (ps says COMM on
# macOS, COMMAND on Linux), so name the columns yourself when that matters:
first = m.ps("-A", "-o", "pid,comm").table(columns=["pid", "command"])[0]
print(sorted(first), first["pid"].isdigit())

# Output:
# api-7f9c Running 0
# worker-2b1 CrashLoopBackOff 7 (2m ago)
# ['worker-2b1']
# {'name': 'api-7f9c', 'ready': '1/1', 'status': 'Running', 'restarts': '0', 'age': '3d'}
# ['command', 'pid'] True
