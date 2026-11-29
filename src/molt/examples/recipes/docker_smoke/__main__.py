"""Build, run and clean up a throwaway Docker image.

    python -m molt.examples.recipes.docker_smoke [MESSAGE]

Shows: checking a tool exists, nested subcommands (docker.image.inspect),
streaming build output to a callback with stderr merged in, JSON output,
a scoped timeout, and cleanup that always runs.

Covers: STDOUT, _out, _err, Result.json, options(timeout)
Requires: docker
"""

import sys
import tempfile
import uuid
from pathlib import Path

import molt as m

DOCKERFILE = """\
FROM alpine:3.20
ARG MESSAGE
ENV MESSAGE=$MESSAGE
CMD ["sh", "-c", "echo \\"$MESSAGE\\" from alpine $(cat /etc/alpine-release)"]
"""


def build_log(line: str) -> None:
    print(f"  build | {line}")


def main(message: str = "hello from molt") -> int:
    if not hasattr(m, "docker"):  # a missing executable is just a missing attribute
        print("docker isn't installed", file=sys.stderr)
        return 1
    docker = m.docker

    server = docker.version(format="{{.Server.Version}}", _check=False)  # docker version --format=...
    if not server:
        print(f"docker daemon isn't reachable: {server.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"docker {server.stdout.strip()}")

    tag = f"molt-smoke:{uuid.uuid4().hex[:8]}"
    with tempfile.TemporaryDirectory() as context:
        (Path(context) / "Dockerfile").write_text(DOCKERFILE)
        try:
            with m.options(timeout=600):  # never hang forever; any failure raises
                # BuildKit logs to stderr: merge it into stdout and stream every line.
                docker.build(
                    context,
                    tag=tag,
                    build_arg=f"MESSAGE={message}",
                    progress="plain",
                    _out=build_log,
                    _err=m.STDOUT,
                )
                [image] = docker.image.inspect(tag).json()
                print(f"built {tag} ({image['Size'] / 1e6:.1f} MB, {image['Architecture']})")

                output = docker.run(tag, rm=True).stdout.strip()  # docker run --rm TAG
                print(f"  run   | {output}")
        except m.CommandError as e:
            print(f"failed: {' '.join(e.cmd[:3])} exited {e.returncode}", file=sys.stderr)
            return 1
        finally:
            docker.rmi(tag, force=True, _check=False)  # fine if the build never happened
    return 0 if message in output else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
