import time

import pytest

import molt


def wait_for(predicate, timeout: float = 180, every: float = 3):
    deadline = time.monotonic() + timeout
    while True:
        result = predicate()
        if result or time.monotonic() > deadline:
            return result
        time.sleep(every)


def test_docker_smoke(run_example):
    r = run_example("docker_smoke", "integration says hi")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "  run   | integration says hi from alpine 3.20" in r.stdout
    assert "  build | " in r.stdout


def test_k8s_health_on_a_fresh_cluster(run_example):
    r = wait_for(lambda: (res := run_example("k8s_health")).returncode == 0 and res)
    assert r, "cluster never became healthy"
    assert "healthy" in r.stdout


@pytest.fixture
def crashing_pod():
    kubectl = molt.kubectl
    # kubectl run molt-crash --image=busybox:1.36 --restart=Always -- sh -c '...'
    kubectl.run["molt-crash"](
        "--", "sh", "-c", "echo boom; exit 1", image="busybox:1.36", restart="Always", _check=True
    )
    yield "molt-crash"
    kubectl.delete.pod("molt-crash", wait="false")  # wait=False would omit the flag (I6)


def test_k8s_health_reports_crashloop_with_logs(run_example, crashing_pod):
    r = wait_for(lambda: "boom" in (res := run_example("k8s_health", "--restarts", "1")).stdout and res)
    assert r, "crashing pod never showed up with logs"
    assert r.returncode == 1
    assert f"default/{crashing_pod}" in r.stdout


# Remote execution against real transports (I2, I14) ---------------------------------

ARGS = ["$HOME", "*", "a;b", "`id`", "$(id)", "x > y", "it's", 'say "hi"', ""]


@pytest.fixture
def container():
    name = "molt-it-exec"
    molt.docker.run("alpine:3.20", "sleep", "300", d=True, rm=True, name=name, _check=True)
    yield name
    molt.docker.rm(name, force=True)


def test_docker_exec_transport(container, tmp_path):
    with molt.remote(f"docker://{container}"):
        assert molt.printf("%s\\n", *ARGS).lines() == ARGS
        assert molt.pwd(_cwd="/tmp").stdout == "/tmp\n"
        assert molt.sh("-c", 'echo "$A"', _env={"A": "from env"}).stdout == "from env\n"
        assert molt.sh("-c", "exit 4").returncode == 4


@pytest.fixture
def pod():
    kubectl = molt.kubectl
    kubectl.run["molt-exec"]("--", "sleep", "300", image="busybox:1.36", restart="Never", _check=True)
    kubectl.wait("pod/molt-exec", for_="condition=Ready", timeout="180s", _check=True)
    yield "molt-exec"
    kubectl.delete.pod("molt-exec", wait="false")


def test_kubectl_exec_transport(pod):
    with molt.remote(f"kubectl://{pod}?namespace=default"):
        assert molt.printf("%s\\n", *ARGS).lines() == ARGS
        assert molt.pwd(_cwd="/tmp").stdout == "/tmp\n"


@pytest.fixture
def sshd(tmp_path):
    key = tmp_path / "id_ed25519"
    molt.ssh_keygen(t="ed25519", N="", f=key, q=True, _check=True)
    molt.docker.run(
        "lscr.io/linuxserver/openssh-server:latest",
        d=True,
        rm=True,
        name="molt-it-sshd",
        p="127.0.0.1:2222:2222",
        e=f"PUBLIC_KEY={key.with_suffix('.pub').read_text().strip()}",
        _check=True,
    )
    from molt.remote import Ssh

    target = Ssh(
        "linuxserver.io@127.0.0.1",
        2222,
        str(key),
        (
            ("StrictHostKeyChecking", "no"),
            ("UserKnownHostsFile", "/dev/null"),
            ("LogLevel", "ERROR"),
        ),
    )
    molt.true(_remote=target, _retry=molt.Retry(times=30, delay=1, backoff=1), _check=True)  # wait for sshd
    yield target
    molt.docker.rm("molt-it-sshd", force=True)


def test_ssh_transport(sshd):
    web = molt.host(sshd)
    assert web.printf("%s\\n", *ARGS).lines() == ARGS
    assert web.pwd(_cwd="/tmp").stdout == "/tmp\n"
    assert web.sh("-c", 'echo "$A-${B:-unset}"', _env={"A": "x y", "B": None}).stdout == "x y-unset\n"
    assert ("over ssh\n" | web.cat).stdout == "over ssh\n"
    assert web.sh("-c", "exit 5").returncode == 5
    with molt.remote(sshd):
        assert (molt.printf["b\\na\\n"] | molt.sort)().lines() == ["a", "b"]


def test_put_get_over_real_transports(sshd, container, tmp_path):
    payload = bytes(range(256)) * 100
    src = tmp_path / "blob.bin"
    src.write_bytes(payload)
    for target in (molt.host(sshd), molt.host(f"docker://{container}")):
        target.put(src, "/tmp/molt-it/blob.bin", mode="600")
        assert target.stat("-c", "%a %s", "/tmp/molt-it/blob.bin").stdout.strip() == f"600 {len(payload)}"
        target.get("/tmp/molt-it/blob.bin", tmp_path / "back.bin")
        assert (tmp_path / "back.bin").read_bytes() == payload


def test_real_sudo():
    if not molt.sudo("-n", "true"):
        pytest.skip("no passwordless sudo here")
    assert molt.id("-u", _sudo=True).stdout == "0\n"
    assert molt.sh("-c", 'echo "$MOLT_X"', _sudo=True, _env={"MOLT_X": "through sudo"}).stdout == "through sudo\n"
