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
