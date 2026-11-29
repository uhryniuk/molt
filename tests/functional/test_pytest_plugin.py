"""The molt_fake fixture, exercised through real pytest runs (pytester)."""

import pytest

pytestmark = pytest.mark.filterwarnings("ignore::pytest.PytestAssertRewriteWarning")


def test_fixture_needs_no_setup(pytester):
    pytester.makepyfile(
        """
        import molt

        def test_it(molt_fake):
            molt_fake.on("git", "status").returns("clean\\n")
            assert molt.git.status().stdout == "clean\\n"
            assert molt_fake.called("git", "status")
        """,
    )
    pytester.runpytest("-p", "no:randomly").assert_outcomes(passed=1)


def test_unused_rule_errors_at_teardown(pytester):
    pytester.makepyfile(
        """
        def test_it(molt_fake):
            molt_fake.on("git", "push")
        """,
    )
    result = pytester.runpytest()
    result.assert_outcomes(passed=1, errors=1)
    result.stdout.fnmatch_lines(["*never called: on(git push)*"])


def test_failing_test_reports_once(pytester):
    pytester.makepyfile(
        """
        def test_it(molt_fake):
            molt_fake.on("git", "push")
            assert False, "the real failure"
        """,
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    assert "never called" not in result.stdout.str()


def test_unexpected_command_fails(pytester):
    pytester.makepyfile(
        """
        import molt

        def test_it(molt_fake):
            molt_fake.on("git")
            molt.git()
            molt.Command("rm", "/bin/rm")("-rf", "/")
        """,
    )
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*no fake matches `rm -rf /`*"])


def test_marker_configures_the_fake(pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.molt_fake(assert_all_called=False)
        def test_it(molt_fake):
            molt_fake.on("git", "push")
        """,
    )
    pytester.runpytest("--strict-markers").assert_outcomes(passed=1)


def test_fake_is_removed_after_the_test(pytester):
    pytester.makepyfile(
        """
        import molt

        def test_one(molt_fake):
            molt_fake.on("echo").returns("fake\\n")
            assert molt.echo().stdout == "fake\\n"

        def test_two():
            assert molt.echo("real").stdout == "real\\n"
        """,
    )
    pytester.runpytest("-p", "no:randomly").assert_outcomes(passed=2)
