"""Which `sf` commands change something, and what."""

import pytest
from sfd.packtools import classify, receipt_role


@pytest.mark.parametrize(
    ("args", "kind"),
    [
        (("update", "apply", "--yes"), "lifecycle"),
        (("update", "pick", "tools/gate.py", "--yes"), "lifecycle"),
        (("update", "rollback"), "lifecycle"),
        (("update", "check"), None),
        (("update", "diff", "--risk", "high"), None),
        (("install", "apply", "--answers", "a.json"), "lifecycle"),
        (("install", "apply", "--answers", "a.json", "--dry-run"), None),
        (("install", "inspect", "--root", "x"), None),
        (("clean", "--all"), "cleanup"),
        (("clean", "--all", "--dry-run"), None),
        (("board", "clean", "g1"), "cleanup"),
        (("board", "init", "g1"), "board"),
        (("board", "claim", "g1", "T01", "--owner", "coder", "--wb"), "board"),
        (("board", "receipt", "g1", "T01", "test-reviewer", "--verdict", "accept"), "receipt"),
        (("board", "verify", "g1", "T01"), None),
        (("wb", "create", "g1-T01"), "workbench"),
        (("wb", "status"), None),
        (("arch", "classes", "add", "node", "X"), "overlay"),
        (("arch", "classes", "validate"), None),
        (("uml", "init"), "policy"),
        (("uml", "policy", "order", "a", "b"), "policy"),
        (("uml", "policy", "show"), None),
        (("remote", "exec", "jetson", "--allow-protected", "--", "ls"), "remote"),
        (("remote", "exec", "jetson", "--", "ls"), None),
        (("gate", "unit"), None),
        (("brief", "coder", "--board", "g1", "--task", "T01"), None),
    ],
)
def test_sf_commands_are_classified(args, kind):
    assert classify("sf.py", args) == kind


def test_the_per_tool_scripts_are_classified_alike():
    assert classify("board.py", ("claim", "g1", "T01")) == "board"
    assert classify("update.py", ("apply", "--yes")) == "lifecycle"
    assert classify("migrate.py", ("--dry-run",)) is None
    assert classify("pytest", ("-q",)) is None


def test_the_receipt_role_is_read_from_the_command():
    assert receipt_role("sf.py", ("board", "receipt", "g1", "T01", "architect", "--verdict", "accept")) == "architect"
    assert receipt_role("board.py", ("receipt", "g1", "T01", "coder")) == "coder"
    assert receipt_role("sf.py", ("board", "status")) == ""
