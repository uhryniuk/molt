"""Result.table() (T043/T044) against a corpus of real-world tool output."""

from pathlib import Path

import pytest

import molt as m
from molt._table import parse_table
from tests.conftest import make_result

inv = pytest.mark.invariant
CORPUS = Path(__file__).parents[1] / "fixtures" / "tables"


def table(name: str) -> list[dict[str, str]]:
    return parse_table((CORPUS / f"{name}.txt").read_text())


@inv("I9")
def test_kubectl_values_with_spaces_and_multiword_headers():
    pods = table("kubectl_pods")
    assert [p["STATUS"] for p in pods] == ["Running", "CrashLoopBackOff", "Running", "Completed"]
    assert pods[1]["RESTARTS"] == "7 (2m ago)"
    wide = table("kubectl_pods_wide")
    assert list(wide[0])[-2:] == ["NOMINATED NODE", "READINESS GATES"]
    assert wide[1] == {
        "NAME": "web-6b8d9f7c4-p5r8t",
        "READY": "1/1",
        "STATUS": "Running",
        "RESTARTS": "0",
        "AGE": "3d",
        "IP": "10.244.2.9",
        "NODE": "worker-2",
        "NOMINATED NODE": "<none>",
        "READINESS GATES": "<none>",
    }


def test_docker_ps_empty_cells_and_spacey_values():
    rows = table("docker_ps")
    assert list(rows[0]) == ["CONTAINER ID", "IMAGE", "COMMAND", "CREATED", "STATUS", "PORTS", "NAMES"]
    assert rows[1]["PORTS"] == ""
    assert rows[1]["STATUS"] == "Up 3 days (healthy)"
    assert rows[2]["STATUS"] == "Exited (1) 4 minutes ago"
    assert rows[2]["COMMAND"] == '"/app/api --port 80"'
    assert [r["NAMES"] for r in rows] == ["db", "cache", "api"]


@pytest.mark.parametrize("name", ["df_linux", "df_macos"])
def test_df_mounted_on_and_right_aligned_numbers(name):
    rows = table(name)
    assert list(rows[0])[-1] == "Mounted on"
    assert rows[0]["Mounted on"] == "/"
    assert all(r["Filesystem"] and r["Size"] for r in rows)


def test_df_filesystem_with_a_space():
    [home] = [r for r in table("df_macos") if r["Mounted on"].endswith("/home")]
    assert home["Filesystem"] == "map auto_home"


def test_ps_overflowing_values_fall_back_to_whitespace():
    rows = table("ps_aux_linux")
    assert list(rows[0]) == ["USER", "PID", "%CPU", "%MEM", "VSZ", "RSS", "TTY", "STAT", "START", "TIME", "COMMAND"]
    assert rows[2]["VSZ"] == "2211480"
    assert rows[2]["COMMAND"] == "python -m molt.fleet web1,web2 deploy.py"


def test_systemctl_markers_and_footer():
    rows = table("systemctl_units")
    assert len(rows) == 4  # the legend after the blank line is not a row
    assert [r[""] for r in rows] == ["", "", "●", ""]
    assert rows[2]["DESCRIPTION"] == "A high performance web server and a reverse proxy server"
    assert rows[2]["SUB"] == "failed"


def test_lsblk_and_free():
    disks = table("lsblk")
    assert [d["NAME"] for d in disks] == ["sda", "├─sda1", "├─sda14", "└─sda15"]
    assert [d["MOUNTPOINTS"] for d in disks] == ["", "/", "", "/boot/efi"]
    mem = table("free")
    assert mem[0][""] == "Mem:"
    assert mem[1]["used"] == "0B"
    assert mem[1]["available"] == ""


def test_result_table_and_columns_override():
    r = make_result((CORPUS / "free.txt").read_text())
    assert r.table()[0]["total"] == "15Gi"
    renamed = r.table(columns=["kind", "total", "used", "free", "shared", "cache", "available"])
    assert renamed[0]["kind"] == "Mem:"
    with pytest.raises(ValueError, match="found 7 columns"):
        r.table(columns=["a", "b"])


def test_edge_cases():
    assert parse_table("") == []
    assert parse_table("\n\nNAME  AGE\n") == []
    assert parse_table("NAME   AGE\napi    3d\n\nfooter") == [{"NAME": "api", "AGE": "3d"}]
    assert make_result("A B\n1 2 3\n").table() == [{"A": "1", "B": "2 3"}]


def test_whitespace_fallback_merges_a_multiword_last_header():
    text = "Filesystem  Size  Mounted on\n/dev/sda1 100000000000G /\nbig      9G    /data\n"
    assert parse_table(text)[0] == {"Filesystem": "/dev/sda1", "Size": "100000000000G", "Mounted on": "/"}
    with pytest.raises(ValueError, match="found 3"):
        parse_table(text, columns=["x"])


def test_real_tools_parse():
    rows = m.ps("-axo", "pid,ppid,command").table()
    assert list(rows[0]) == ["PID", "PPID", "COMMAND"]
    assert all(r["PID"].isdigit() for r in rows)
    assert m.df("-h").table()[0]["Filesystem"]
