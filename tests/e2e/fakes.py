"""Fake docker/kubectl executables: deterministic stand-ins on $PATH.

molt resolves commands on $PATH at access time (I1), so an example can't tell
these from the real tools. Every invocation's argv is appended to $FAKE_LOG.
"""

FAKE_DOCKER = r"""
echo "docker $*" >> "$FAKE_LOG"
case "$1" in
  version)
    [ "$FAKE_DAEMON" = down ] && { echo "Cannot connect to the Docker daemon" >&2; exit 1; }
    echo "27.3.1" ;;
  build)
    for a in "$@"; do case "$a" in --build-arg=MESSAGE=*) echo "${a#--build-arg=MESSAGE=}" > "$FAKE_STATE" ;; esac; done
    echo "#1 [internal] load build definition from Dockerfile"
    echo "#2 [1/1] FROM docker.io/library/alpine:3.20" >&2
    [ "$FAKE_FAIL" = build ] && { echo "ERROR: failed to solve" >&2; exit 1; }
    echo "#3 naming to $3 done" ;;
  image)
    echo '[{"Size": 8500000, "Architecture": "arm64"}]' ;;
  run)
    echo "$(cat "$FAKE_STATE") from alpine 3.20.3" ;;
  rmi)
    echo "Untagged: $3" ;;
esac
"""

FAKE_KUBECTL = r"""
echo "kubectl $*" >> "$FAKE_LOG"
[ "$FAKE_CLUSTER" = down ] && { echo "The connection to the server was refused" >&2; exit 1; }
case "$*" in
  *"get nodes"*) cat "$FAKE_FIXTURES/nodes.json" ;;
  *"get pods"*) cat "$FAKE_FIXTURES/$FAKE_PODS" ;;
  *logs*)
    for a in "$@"; do pod="$a"; done  # molt puts positionals last (I6)
    echo "panic: cannot connect to db ($pod)" ;;
esac
"""
