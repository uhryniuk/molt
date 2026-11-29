"""Testing git_summary without a repository: `uv run pytest src/molt/examples/recipes/git_summary`."""

from molt.examples.recipes.git_summary.__main__ import main


def test_summary(molt_fake, capsys, tmp_path):
    molt_fake.on("git", "rev-parse").returns("true\n")
    molt_fake.on("git", "branch").returns("main\n")
    molt_fake.on("git", "log").returns("abc123 first\n")
    molt_fake.on("git", "status").returns("?? new.txt\n")

    assert main(str(tmp_path)) == 0

    assert capsys.readouterr().out.splitlines() == [
        "branch:  main",
        "recent commits:",
        "  abc123 first",
        "changes: 1 file(s)",
        "  ?? new.txt",
    ]
    assert all(call.cwd == str(tmp_path) for call in molt_fake.calls)  # m.git @ repo


def test_log_falls_back_when_short_log_fails(molt_fake, capsys):
    molt_fake.on("git", "rev-parse").returns("true\n")
    molt_fake.on("git", "branch").returns("")
    molt_fake.on("git", "log", n=5).fails(128)
    molt_fake.on("git", "log").returns("abc123 only\n")  # less specific: the `or` fallback
    molt_fake.on("git", "status").returns("")

    assert main() == 0
    out = capsys.readouterr().out
    assert "branch:  (detached)" in out
    assert "  abc123 only" in out


def test_not_a_repo(molt_fake, capsys):
    molt_fake.on("git", "rev-parse").fails(128, stderr="fatal: not a git repository")
    assert main("/tmp") == 1
    assert "not a git repository" in capsys.readouterr().err
