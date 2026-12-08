"""Each role writes what protocol/README.md › Roles gives it, a worker only its task's scopes."""

import json

import pytest
from conftest import add_task
from sfd import board
from sfd.pack import Pack
from sfd.roles import config_change, policy_for, role_of


def refused(role, path, pack, task=None):
    return policy_for(role, pack, task).refusal(path, pack)


@pytest.mark.parametrize(
    ("role", "relative"),
    [
        ("planner-lead", "swarm-forge-lite/local/boards/g1/PLAN.md"),
        ("planner-lead", "app/docs/specs/01-labels.md"),
        ("planner-lead", "svc/notes/specs/01-api.md"),
        ("planner-lead", "app/design/runtime.json"),
        ("planner-lead", "app/design/policy.json"),
        ("planner-lead", "app/tests/features/labels.feature"),
        ("consultant", "swarm-forge-lite/local/boards/g1/tasks/T01.json"),
        ("consultant", "app/docs/specs/01-labels.md"),  # allowed, but asks the operator (guard)
        ("coder", "app/src/app/labels.py"),
        ("refactorer", "app/tests/unit/test_labels.py"),
        ("architect", "svc/checks/test_api.py"),
        ("test-reviewer", "swarm-forge-lite/tmp/wb/g1-T01/artifacts/review.md"),
    ],
)
def test_a_role_writes_its_own_roots(workspace, pack, role, relative):
    assert refused(role, workspace / relative, pack) is None


@pytest.mark.parametrize(
    ("role", "relative", "why"),
    [
        ("planner-lead", "app/src/app/labels.py", "writes the board"),
        ("planner-lead", "app/design/overlay.json", "class overlay"),
        ("planner-lead", "app/docs/ARCHITECTURE.html", "generated view"),
        ("planner-lead", "swarm-forge-lite/config/pack.json", "harness"),
        ("consultant", "app/src/app/labels.py", "writes the board"),
        ("coder", "app/tests/features/labels.feature", "features"),
        ("coder", "app/docs/specs/01-labels.md", "specs and docs"),
        ("coder", "app/design/runtime.json", "design data"),
        ("coder", "swarm-forge-lite/local/boards/g1/tasks/T01.json", "harness"),
        ("test-reviewer", "app/tests/unit/test_labels.py", "writes scratch"),
        ("refactorer", "swarm-forge-lite/tmp/wb/g1-T01/artifacts/.metrics/crap.json", "analysis report"),
        ("architect", "swarm-forge-lite/protocol/coder.md", "harness"),
        ("coder", "app/.claude/settings.json", "configuration"),
    ],
)
def test_a_role_is_refused_what_it_does_not_own(workspace, pack, role, relative, why):
    assert why in refused(role, workspace / relative, pack)


def test_a_bound_worker_writes_only_its_task_scope(workspace):
    add_task(workspace, "g1", "T01", write=["src/app/labels.py"], test=["tests/unit/test_labels.py"])
    add_task(workspace, "g1", "T02", write=["src/app/units.py"], test=["tests/unit/test_units.py"])
    pack = Pack.load(workspace, {})
    t1 = board.load_task(pack, "g1", "T01")
    assert refused("coder", workspace / "app/src/app/labels.py", pack, t1) is None
    assert "task g1/T01" in refused("coder", workspace / "app/src/app/units.py", pack, t1)
    assert refused("coder", workspace / "app/src/app/units.py", pack) is None  # unbound: every task in progress
    assert refused("coder", workspace / "app/src/app/other.py", pack) is not None


def test_a_task_scope_of_dot_is_the_whole_project(workspace):
    add_task(workspace, "g1", "T01", project="svc", write=["."])
    pack = Pack.load(workspace, {})
    task = board.load_task(pack, "g1", "T01")
    assert refused("coder", workspace / "svc/server/a.py", pack, task) is None
    assert refused("coder", workspace / "app/src/a.py", pack, task) is not None


def test_the_consultant_needs_the_operator_for_planning_files(workspace, pack):
    policy = policy_for("consultant", pack)
    assert policy.needs_operator(workspace / "app/tests/features/a.feature") == "features"
    assert policy.needs_operator(workspace / "swarm-forge-lite/local/boards/g1/PLAN.md") is None


def test_the_planner_lead_changes_only_the_projects_map():
    before = {"default_project": "app", "concurrency": {"max_agents": 4}, "projects": {"app": {"specs": {}}}}
    changed = json.loads(json.dumps(before))
    changed["projects"]["app"]["specs"] = {"02-x.md": "x"}
    changed["projects"]["new"] = {"project_root": "../new"}
    assert config_change(json.dumps(before), json.dumps(changed)) is None
    top = json.loads(json.dumps(before))
    top["concurrency"]["max_agents"] = 9
    assert "only the `projects`" in config_change(json.dumps(before), json.dumps(top))
    assert "not valid JSON" in config_change(json.dumps(before), "{")
    assert "object" in config_change(json.dumps(before), "[]")
    broken = {**before, "projects": []}
    assert "map" in config_change(json.dumps(before), json.dumps(broken))


def test_role_of_names_only_this_plugin_s_agents():
    assert role_of("swarmforge-design:planner-lead") == "planner-lead"
    assert role_of("coder") == "coder"
    assert role_of("other-plugin:coder") is None
    assert role_of("swarmforge-design:orchestrator") is None
    assert role_of(None) is None


def test_only_the_planner_lead_runs_more_than_read_only_git(pack):
    assert not policy_for("planner-lead", pack).read_only_git
    assert policy_for("consultant", pack).read_only_git
    assert policy_for("coder", pack).read_only_git
    assert policy_for(None, pack) is None
