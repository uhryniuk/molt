import tarfile

import molt


def test_count_py(run_example, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\ny = 2\n")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "b.py").write_text("z = 3\n")
    (tmp_path / "notes.txt").write_text("ignored\n")

    r = run_example("count_py", str(tmp_path))

    assert r.returncode == 0, r.stderr
    assert r.stdout == f"2 python files, 3 lines in {tmp_path}\n"


def test_count_py_missing_dir(run_example, tmp_path):
    r = run_example("count_py", str(tmp_path / "nope"))
    assert r.returncode != 0
    assert "nope" in r.stderr


def test_git_summary(run_example, tmp_path):
    git = molt.git @ tmp_path
    git.init(quiet=True, _check=True)
    (tmp_path / "a.txt").write_text("a\n")
    git.add("a.txt", _check=True)
    git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-m", "first", _check=True)
    (tmp_path / "b.txt").write_text("b\n")

    r = run_example("git_summary", str(tmp_path))

    assert r.returncode == 0, r.stderr
    assert "recent commits:" in r.stdout
    assert "first" in r.stdout
    assert "changes: 1 file(s)" in r.stdout
    assert "?? b.txt" in r.stdout


def test_git_summary_not_a_repo(run_example, tmp_path):
    r = run_example("git_summary", str(tmp_path))
    assert r.returncode == 1
    assert "not a git repository" in r.stderr


def test_grep_logs(run_example, tmp_path):
    log = tmp_path / "app.log"
    log.write_text(
        "10:00 INFO started\n10:01 ERROR disk full\n10:02 WARN slow\n10:03 ERROR disk full\n10:04 INFO done\n",
    )
    report = tmp_path / "errors.txt"

    r = run_example("grep_logs", str(log), str(report))

    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[:3] == ["INFO   2", "ERROR  2", "WARN   1"]
    assert report.read_text().split() == ["2", "disk", "full"]


def test_grep_logs_missing(run_example, tmp_path):
    r = run_example("grep_logs", str(tmp_path / "nope.log"))
    assert r.returncode == 1


def test_backup(run_example, tmp_path):
    src = tmp_path / "project"
    (src / "sub").mkdir(parents=True)
    (src / "a.txt").write_text("a\n")
    (src / "sub" / "b.txt").write_text("b\n")
    dest = tmp_path / "out"
    dest.mkdir()

    r = run_example("backup", str(src), str(dest))

    assert r.returncode == 0, r.stderr
    [archive] = dest.glob("project-*.tar.gz")
    with tarfile.open(archive) as tar:
        names = set(tar.getnames())
    assert {"project/a.txt", "project/sub/b.txt"} <= names


def test_backup_failure_is_reported(run_example, tmp_path):
    src = tmp_path / "project"
    src.mkdir()
    r = run_example("backup", str(src), str(tmp_path / "missing-dir"))
    assert r.returncode == 1
    assert "backup failed" in r.stderr
