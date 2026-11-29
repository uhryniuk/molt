"""Build, run and clean up a throwaway Docker image.

    python -m examples.docker_smoke [MESSAGE]

Shows: checking a tool exists, nested subcommands (docker.image.inspect),
streaming build output to a callback with stderr merged in, JSON output,
strict mode with a timeout, and cleanup that always runs.
"""

import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import molt

DOCKERFILE = """\
FROM alpine:3.20
ARG MESSAGE
ENV MESSAGE=$MESSAGE
CMD ["sh", "-c", "echo \\"$MESSAGE\\" from alpine $(cat /etc/alpine-release)"]
"""


def build_log(line: str) -> None:
    print(f"  build | {line}")


def main(message: str = "hello from molt") -> int:
    if not hasattr(molt, "docker"):  # a missing executable is just a missing attribute
        print("docker isn't installed", file=sys.stderr)
        return 1
    docker = molt.docker

    server = docker.version(format="{{.Server.Version}}")  # docker version --format=...
    if not server:
        print(f"docker daemon isn't reachable: {server.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"docker {server.stdout.strip()}")

    tag = f"molt-smoke:{uuid.uuid4().hex[:8]}"
    with tempfile.TemporaryDirectory() as context:
        (Path(context) / "Dockerfile").write_text(DOCKERFILE)
        try:
            with molt.options(check=True, timeout=600):  # set -e, and never hang forever
                # BuildKit logs to stderr: merge it into stdout and stream every line.
                docker.build(
                    context,
                    tag=tag,
                    build_arg=f"MESSAGE={message}",
                    progress="plain",
                    _out=build_log,
                    _err=molt.STDOUT,
                )
                [image] = docker.image.inspect(tag).json()
                print(f"built {tag} ({image['Size'] / 1e6:.1f} MB, {image['Architecture']})")

                output = docker.run(tag, rm=True).stdout.strip()  # docker run --rm TAG
                print(f"  run   | {output}")
        except subprocess.CalledProcessError as e:
            print(f"failed: {' '.join(e.cmd[:3])} exited {e.returncode}", file=sys.stderr)
            return 1
        finally:
            docker.rmi(tag, force=True)  # not strict: fine if the build never happened
    return 0 if message in output else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
