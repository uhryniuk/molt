"""Testing docker_smoke without Docker: run with `uv run pytest src/molt/examples/recipes/docker_smoke`."""

from molt.examples.recipes.docker_smoke.__main__ import main


def fake_docker(sh, *, build_fails: bool = False) -> None:
    sh.on("docker", "version").returns("27.3.1\n")
    build = sh.on("docker", "build")
    if build_fails:
        build.fails(1, stderr="ERROR: no space left on device\n")
    else:
        build.returns("#1 load build definition\n", stderr="#2 FROM alpine:3.20\n")  # BuildKit logs to stderr
        sh.on("docker", "image", "inspect").returns(json=[{"Size": 8_500_000, "Architecture": "arm64"}])
        sh.on("docker", "run").returns("hello there from alpine 3.20.3\n")
    sh.on("docker", "rmi").returns()


def test_builds_runs_and_cleans_up(molt_fake, capsys):
    fake_docker(molt_fake)

    assert main("hello there") == 0

    out = capsys.readouterr().out
    assert "  build | #1 load build definition" in out
    assert "  build | #2 FROM alpine:3.20" in out  # stderr was merged and streamed
    assert "(8.5 MB, arm64)" in out
    [build] = molt_fake.called("docker", "build", build_arg="MESSAGE=hello there", progress="plain")
    assert build.timeout == 600  # from m.options(timeout=600)
    assert molt_fake.calls[-1].args[:2] == ("rmi", "--force")


def test_cleans_up_when_the_build_fails(molt_fake, capsys):
    fake_docker(molt_fake, build_fails=True)
    assert main() == 1
    assert "failed: " in capsys.readouterr().err
    assert molt_fake.calls[-1].args[:2] == ("rmi", "--force")


def test_daemon_down(molt_fake, capsys):
    molt_fake.on("docker", "version").fails(1, stderr="Cannot connect to the Docker daemon")
    assert main() == 1
    assert "daemon isn't reachable" in capsys.readouterr().err


def test_docker_missing(molt_fake, capsys):
    assert main() == 1
    assert "docker isn't installed" in capsys.readouterr().err
