"""Remote targets: ssh hosts, containers, pods, or any command that runs argv.

    "web1", "deploy@web1", "deploy@web1:2222", "ssh://deploy@web1:2222"   ssh
    "docker://api", "podman://api"                                         exec into a container
    "kubectl://api-0?namespace=prod&container=app&context=kind"            exec into a pod
    m.docker.exec["-i", "api"]                                              any command prefix

ssh reuses one connection per host (ControlMaster) and never prompts
(BatchMode), and your ~/.ssh/config applies. m.remote(host, port=, identity=)
sets the port and key in code.

Covers: remote, host
Run:    python -m molt.examples targets --run
"""

import molt as m

with m.options(dry_run=True):  # each shows up as [label] in dry run, trace and test fakes
    targets = [
        "deploy@web1:2222",
        "docker://api",
        "podman://api",
        "kubectl://api-0?namespace=prod&container=app",
        m.docker.exec["-i", "-u", "app", "api"],  # under dry run, docker needn't be installed
    ]
    for target in targets:
        m.echo("hi", _remote=target)
    with m.remote("web1", port=2222, identity="~/.ssh/deploy"):
        m.hostname()

# Output:
# [dry-run] [web1:2222] echo hi
# [dry-run] [api] echo hi
# [dry-run] [api] echo hi
# [dry-run] [api-0] echo hi
# [dry-run] [api] echo hi
# [dry-run] [web1] hostname
