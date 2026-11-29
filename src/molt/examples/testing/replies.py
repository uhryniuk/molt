"""What a faked command replies: output, failures, computed answers, exceptions and sequences.

Covers: Rule.fails, Rule.calls, Rule.raises, Rule.then, Reply, ANY, exact
Run:    python -m molt.examples replies --run
"""

import subprocess

import molt as m
from molt.testing import ANY, Reply, fake

with fake() as sh:
    sh.on("kubectl", "get", "pods").returns(json={"items": [{"name": "api"}]})  # JSON stdout
    sh.on("docker", "build").fails(1, stderr="no space left on device\n")
    sh.on("tr").calls(lambda call: call.stdin.upper())  # computed from the Call
    sh.on("cat").calls(lambda call: Reply(stdout=b"\x00\xff", stderr="warning\n", returncode=0))
    sh.on("sleep").raises(subprocess.TimeoutExpired(["sleep", "60"], 5))
    sh.on("curl").fails(7).then.fails(7).then.returns("ok\n")  # a sequence; the last step repeats
    sh.on("helm", ANY, "status").returns("deployed\n")  # ANY matches one token
    sh.on("git", "status", exact=True).returns("clean\n")  # exactly these args, no more

    print(m.kubectl.get.pods(o="json").json()["items"])
    try:
        m.docker.build(".")
    except m.CommandError as e:
        print("build failed:", e.stderr.strip())
    print(("shout\n" | m.tr).stdout, end="")
    print(m.cat().stdout_bytes)
    try:
        m.sleep(60, _timeout=5)
    except subprocess.TimeoutExpired:
        print("timed out")
    print([m.curl("x", _check=False).returncode for _ in range(4)])
    print(m.helm("myapp", "status").stdout, end="")
    print(m.git.status().stdout, end="")

# Output:
# [{'name': 'api'}]
# build failed: no space left on device
# SHOUT
# b'\x00\xff'
# timed out
# [7, 7, 0, 0]
# deployed
# clean
