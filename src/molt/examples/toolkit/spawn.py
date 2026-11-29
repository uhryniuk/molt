"""Background jobs: m.spawn() starts a command and returns a Job right away.

Use `with` so the job (and every process it started) is killed when the block
ends, even on an exception: port-forwards, dev servers, tails. Without `with`,
wait() for its Result or kill() it; jobs still running at exit are killed.

Covers: spawn, Job, Job.wait, Job.kill, Job.pids, Job.running
Run:    python -m molt.examples spawn --run
"""

import time

import molt as m

with m.spawn(m.sleep[30]) as job:  # e.g. m.kubectl.port_forward["svc/api", "8080:80"]
    print(job.running, len(job.pids))  # running, one process
    # ... talk to the server here ...
print(job.running)  # killed when the block ended

build = m.spawn(m.sh["-c", "sleep 0.1; echo built"])  # start it, do other work...
print("doing other work")
print(build.wait().stdout, end="")  # ...then collect the Result

server = m.spawn(m.sleep, 30)
r = server.kill()  # SIGTERM, then SIGKILL after a grace period
print(r.returncode != 0)  # killed, but an intentional kill is never a failure

lines: list[str] = []
with m.spawn(m.sh["-c", "echo ready; sleep 30"], _out=lines.append) as job:  # watch output live
    while not lines:
        time.sleep(0.01)
    print(lines)

# Output:
# True 1
# False
# doing other work
# built
# True
# ['ready']
