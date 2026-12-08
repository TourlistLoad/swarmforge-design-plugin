"""The PreToolUse guard: ownership, task scopes, git, sf kinds, mutation, scans, and wave dispatch."""

import json

import pytest
from conftest import add_task
from sfd import dispatch
from sfd.guard import judge
from sfd.pack import Pack

LEAD = "swarmforge-design:planner-lead"


def payload(tool, tool_input, agent=None, cwd=None, agent_id=None):
    return {
        "tool_name": tool,
        "tool_input": tool_input,
        "agent_type": agent,
        "cwd": str(cwd) if cwd else None,
        "agent_id": agent_id,
    }


def decide(line, agent, workspace, pack, agent_id=None):
    return judge(payload("Bash", {"command": line}, agent, workspace, agent_id), pack).decision


def test_edits_follow_the_role_table(workspace, pack):
    feature = str(workspace / "app/tests/features/a.feature")
    assert judge(payload("Write", {"file_path": feature}, LEAD), pack).allowed
    verdict = judge(payload("Edit", {"file_path": feature}, "swarmforge-design:coder"), pack)
    assert verdict.decision == "deny" and "features" in verdict.reason


def test_the_consultant_is_asked_before_a_spec_edit(workspace, pack):
    spec = str(workspace / "app/docs/specs/01-labels.md")
    assert judge(payload("Edit", {"file_path": spec}, "swarmforge-design:consultant"), pack).decision == "ask"
    plan = str(workspace / "swarm-forge-lite/local/boards/g1/PLAN.md")
    assert judge(payload("Write", {"file_path": plan}, "swarmforge-design:consultant"), pack).as_output() is None


def test_a_bound_worker_is_held_to_its_task(workspace):
    add_task(workspace, "g1", "T01", write=["src/app/labels.py"], test=["tests/unit/test_labels.py"])
    add_task(workspace, "g1", "T02", write=["src/app/units.py"])
    pack = Pack.load(workspace, {})
    dispatch.queue(pack, "coder", ("g1", "T01"))
    dispatch.bind(pack, "agent-1", "coder")
    mine = {"file_path": str(workspace / "app/src/app/labels.py")}
    theirs = {"file_path": str(workspace / "app/src/app/units.py")}
    assert judge(payload("Edit", mine, "swarmforge-design:coder", agent_id="agent-1"), pack).allowed
    verdict = judge(payload("Edit", theirs, "swarmforge-design:coder", agent_id="agent-1"), pack)
    assert verdict.decision == "deny" and "g1/T01" in verdict.reason


def test_the_operator_s_session_writes_anything(workspace, pack):
    target = str(workspace / "swarm-forge-lite/protocol/coder.md")
    assert judge(payload("Write", {"file_path": target}), pack).as_output() is None


def test_shell_writes_are_held_to_the_same_table(workspace, pack):
    line = f"echo x > {workspace}/app/docs/specs/a.md"
    assert decide(line, "swarmforge-design:coder", workspace, pack) == "deny"


@pytest.mark.parametrize("line", ["pip install mutmut", "mutmut run", "cosmic-ray init x"])
def test_mutation_testing_is_refused(workspace, pack, line):
    verdict = judge(payload("Bash", {"command": line}, "swarmforge-design:coder", workspace), pack)
    assert verdict.decision == "deny" and "Mutation" in verdict.reason


def test_git_workers_read_the_leads_never_commit_the_operator_is_asked(workspace, pack):
    assert decide("git commit -m x", "swarmforge-design:coder", workspace, pack) == "deny"
    assert decide("git -C app checkout -b x", "swarmforge-design:architect", workspace, pack) == "deny"
    assert decide("git commit -m x", LEAD, workspace, pack) == "deny"
    assert decide("git checkout main", LEAD, workspace, pack) == "ask"
    assert decide("git stash", "swarmforge-design:consultant", workspace, pack) == "deny"
    assert decide("git push", None, workspace, pack) == "ask"
    assert decide("git status", "swarmforge-design:coder", workspace, pack) == "allow"


def test_scans_outside_the_workspace_are_refused(workspace, pack):
    assert decide("find ~ -name x", None, workspace, pack) == "deny"
    assert decide("find / -name x", None, workspace, pack) == "deny"


def test_a_worker_dispatch_runs_in_the_foreground_and_is_queued(workspace):
    add_task(workspace, "g1", "T01", write=["src/app/labels.py"])
    pack = Pack.load(workspace, {})
    brief = "# Brief: coder (project=app, wb=g1-T01, board=g1, task=T01)\n..."
    tool_input = {"subagent_type": "swarmforge-design:coder", "prompt": brief}
    output = judge(payload("Agent", tool_input, LEAD), pack).as_output()
    assert output["hookSpecificOutput"]["updatedInput"]["run_in_background"] is False
    assert dispatch.bind(pack, "agent-9", "coder") == ("g1", "T01")
    already = {**tool_input, "run_in_background": False}
    assert judge(payload("Agent", already, LEAD), pack).as_output() is None


def test_the_leads_dispatch_the_four_workers_only(pack):
    for target in ("general-purpose", LEAD, "swarmforge-design:consultant", ""):
        assert judge(payload("Agent", {"subagent_type": target}, LEAD), pack).decision == "deny"
    worker = {"subagent_type": "swarmforge-design:architect"}
    assert judge(payload("Agent", worker, "swarmforge-design:coder"), pack).decision == "deny"
    worktree = {"subagent_type": "swarmforge-design:coder", "isolation": "worktree"}
    assert judge(payload("Agent", worktree, LEAD), pack).decision == "ask"


def test_a_read_only_line_is_allowed_explicitly(workspace, pack):
    line = "ls $PACK/tmp && cat $PACK/protocol/coder.md | head -5"
    output = judge(payload("Bash", {"command": line}, "swarmforge-design:coder", workspace), pack).as_output()
    assert output["hookSpecificOutput"]["permissionDecision"] == "allow"


@pytest.mark.parametrize(
    "line",
    [
        "cd $PACK && python3 tools/sf.py update apply --yes",
        "cd $PACK && python3 tools/sf.py update pick tools/gate.py --yes",
        "python3 $PACK/tools/sf.py update rollback",
        "python3 $PACK/tools/sf.py install apply --answers a.json",
        "python3 $PACK/tools/migrate.py",
        "python3 $PACK/tools/sf.py clean --all",
        "python3 $PACK/tools/sf.py board clean g1",
    ],
)
def test_lifecycle_and_cleanup_are_the_operator_s(workspace, pack, line):
    assert decide(line, "swarmforge-design:architect", workspace, pack) == "deny"
    assert decide(line, LEAD, workspace, pack) == "ask"
    assert decide(line, None, workspace, pack) == "ask"


def test_read_only_sf_commands_run_unasked(workspace, pack):
    for line in (
        "cd $PACK && python3 tools/sf.py update check",
        "cd $PACK && python3 tools/sf.py clean --all --dry-run",
        "cd $PACK && PACK_PROJECT=svc python3 tools/sf.py doctor",
        "cd $PACK && SWARM_WB=g1-T01 PACK_PROJECT=app python3 tools/sf.py gate lint format_check unit",
        "python3 $PACK/tools/sf.py brief coder --board g1 --task T01",
        "python3 $PACK/tools/sf.py board verify g1 T01 --require-reviewer",
        "python3 $PACK/tools/sf.py install apply --answers a.json --dry-run",
    ):
        verdict = judge(payload("Bash", {"command": line}, "swarmforge-design:coder", workspace), pack)
        assert verdict.explicit, line


def test_board_workbench_overlay_and_policy_belong_to_the_leads(workspace, pack):
    claim = "cd $PACK && python3 tools/sf.py board claim g1 T01 --owner coder --wb"
    assert decide(claim, "swarmforge-design:coder", workspace, pack) == "deny"
    assert judge(payload("Bash", {"command": claim}, LEAD, workspace), pack).explicit
    add = "cd $PACK && python3 tools/sf.py board add-task g1 T02 --title x"
    assert judge(payload("Bash", {"command": add}, "swarmforge-design:consultant", workspace), pack).explicit
    wb = "cd $PACK && python3 tools/sf.py wb create g1-T01 --project app"
    assert decide(wb, "swarmforge-design:consultant", workspace, pack) == "deny"
    overlay = "cd $PACK && PACK_PROJECT=app python3 tools/sf.py arch classes add node Labels --subsystem labels"
    assert decide(overlay, "swarmforge-design:coder", workspace, pack) == "deny"
    assert judge(payload("Bash", {"command": overlay}, LEAD, workspace), pack).explicit
    assert decide("python3 $PACK/tools/sf.py uml init", "swarmforge-design:architect", workspace, pack) == "deny"
    assert (
        decide("python3 $PACK/tools/sf.py uml policy show", "swarmforge-design:architect", workspace, pack) == "allow"
    )


def test_a_role_records_only_its_own_receipt(workspace, pack):
    own = "cd $PACK && python3 tools/sf.py board receipt g1 T01 test-reviewer --verdict accept --notes ok"
    verdict = judge(payload("Bash", {"command": own}, "swarmforge-design:test-reviewer", workspace), pack)
    assert verdict.explicit
    forged = "cd $PACK && python3 tools/sf.py board receipt g1 T01 test-reviewer --verdict accept"
    assert decide(forged, "swarmforge-design:coder", workspace, pack) == "deny"


def test_a_protected_remote_always_asks(workspace, pack):
    line = "python3 $PACK/tools/sf.py remote exec jetson --allow-protected -- ls"
    assert decide(line, "swarmforge-design:coder", workspace, pack) == "deny"
    assert decide(line, None, workspace, pack) == "ask"


def test_the_planner_lead_edits_only_projects_in_the_config(workspace, pack):
    config = workspace / "swarm-forge-lite/config/pack.local.json"
    text = config.read_text()
    specs = text.replace('"specs": {"01-labels.md": "labels"}', '"specs": {"01-labels.md": "labels", "02-x.md": "x"}')
    good = {"file_path": str(config), "old_string": text, "new_string": specs}
    assert judge(payload("Edit", good, LEAD), pack).allowed
    data = json.loads(text)
    data["selector_env"] = "OTHER"
    top = {"file_path": str(config), "content": json.dumps(data)}
    assert judge(payload("Write", top, LEAD), pack).decision == "deny"
    stale = {"file_path": str(config), "old_string": "not in the file", "new_string": "x"}
    assert "does not apply" in judge(payload("Edit", stale, LEAD), pack).reason
    multi = {"file_path": str(config), "edits": [{"old_string": text, "new_string": specs}]}
    assert judge(payload("MultiEdit", multi, LEAD), pack).allowed
    assert judge(payload("Edit", good, "swarmforge-design:coder"), pack).decision == "deny"
    assert decide(f"sed -i s/labels/x/ {config}", LEAD, workspace, pack) == "deny"


def test_a_shell_write_follows_the_line_s_variables_and_cd(workspace, pack):
    art = 'ART=$PACK/tmp/app; rm -f "$ART"/labels.*; PACK=x'
    assert judge(payload("Bash", {"command": art}, "swarmforge-design:coder", workspace), pack).allowed
    into_docs = "D=$PACK/../app/docs; echo x > $D/specs/a.md"
    assert decide(into_docs, "swarmforge-design:coder", workspace, pack) == "deny"
    assert decide("cd app/docs && echo x > specs/a.md", "swarmforge-design:coder", workspace, pack) == "deny"
    unseen = "rm -f $NOT_EXPORTED/x"
    assert judge(payload("Bash", {"command": unseen}, "swarmforge-design:coder", workspace), pack).as_output() is None


def test_a_role_clears_a_stale_report_but_never_writes_one(workspace, pack):
    clear = "rm -f $PACK/tmp/wb/g1-T01/artifacts/.metrics/dry.edn $PACK/tmp/app/acceptance/test_x.py"
    verdict = judge(payload("Bash", {"command": clear}, "swarmforge-design:refactorer", workspace), pack)
    assert verdict.allowed and verdict.explicit
    forge = "echo '{}' > $PACK/tmp/wb/g1-T01/artifacts/.metrics/dry.edn"
    assert decide(forge, "swarmforge-design:refactorer", workspace, pack) == "deny"
    assert decide(clear, "swarmforge-design:consultant", workspace, pack) == "deny"


def test_the_formatter_runs_unasked_on_code_but_never_on_another_owner_s_files(workspace, pack):
    fmt = "cd app && ruff format src/app tests/unit"
    assert judge(payload("Bash", {"command": fmt}, "swarmforge-design:coder", workspace), pack).explicit
    assert decide("cd app && ruff format docs", "swarmforge-design:coder", workspace, pack) == "deny"
    assert decide(fmt, "swarmforge-design:consultant", workspace, pack) == "deny"
    assert not judge(payload("Bash", {"command": fmt}, "swarmforge-design:test-reviewer", workspace), pack).explicit


def test_cache_folders_and_timed_subshells(workspace, pack):
    line = "cd app && rm -rf tests/__pycache__ .pytest_cache && time (python3 -m pytest -q tests/unit)"
    assert judge(payload("Bash", {"command": line}, "swarmforge-design:coder", workspace), pack).explicit
    assert not judge(
        payload("Bash", {"command": "rm -rf app/src"}, "swarmforge-design:coder", workspace), pack
    ).explicit


def test_the_planner_lead_edits_project_md_only_on_the_operator_s_yes(workspace, pack):
    record = {"file_path": str(workspace / "swarm-forge-lite/PROJECT.md")}
    verdict = judge(payload("Edit", record, LEAD), pack)
    assert verdict.decision == "ask" and "planner-lead" in verdict.reason
    assert judge(payload("Edit", record, "swarmforge-design:coder"), pack).decision == "deny"
    assert judge(payload("Edit", record), pack).as_output() is None  # the operator's own session
