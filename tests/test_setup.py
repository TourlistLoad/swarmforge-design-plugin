"""`sfd setup`: local settings added and removed exactly, the operator's own values kept."""

import io
import json

from sfd.setup import full_plan, merged, run, unmerged, with_excludes, without_excludes


def test_the_plan_names_the_pack_commands_env_and_edit_roots(pack):
    plan = full_plan(pack)
    assert "Bash(python3 swarm-forge-lite/tools/sf.py gate*)" in plan.allow
    assert "Bash(python3 $PACK/tools/sf.py board verify*)" in plan.allow
    assert not any("apply" in rule or "pick" in rule or "clean" in rule or "claim" in rule for rule in plan.allow)
    assert "Edit(/swarm-forge-lite/local/boards/**)" in plan.allow
    assert "Bash(python3 tests/acceptance/run_acceptance.py*)" in plan.allow
    assert "Edit(/app/src/**)" in plan.allow and "Edit(/svc/server/**)" in plan.allow
    assert "Edit(/swarm-forge-lite/tmp/**)" in plan.allow and "Edit(/app/design/runtime.json)" in plan.allow
    assert "Edit(/app/tests/**)" in plan.allow and "Edit(/app/tests/features/**)" not in plan.allow
    assert plan.env == {"PACK": str(pack.root)}  # two projects: PROJECT depends on PACK_PROJECT


def test_merge_keeps_the_operator_s_values_and_undo_removes_only_ours(pack):
    mine = {"env": {"PACK": "/mine"}, "permissions": {"allow": ["Bash(make)"]}, "model": "opus"}
    plan = full_plan(pack)
    result = merged(mine, plan)
    assert result["env"]["PACK"] == "/mine"
    assert unmerged(result, plan) == {
        "env": {"PACK": "/mine"},
        "permissions": {"allow": ["Bash(make)"]},
        "model": "opus",
    }


def test_excludes_round_trip():
    text = with_excludes("*.pyc\n")
    assert ".claude/settings.local.json" in text and with_excludes(text) == text
    assert without_excludes(text) == "*.pyc\n"


def test_run_writes_and_undoes(workspace):
    (workspace / ".git/info").mkdir(parents=True)
    assert run(["--project", str(workspace)], {}, io.StringIO()) == 0
    settings = json.loads((workspace / ".claude/settings.local.json").read_text())
    assert settings["subagentPromptCacheTtl"] == "1h" and "agent" not in settings
    assert run(["--project", str(workspace), "--undo"], {}, io.StringIO()) == 0
    assert not (workspace / ".claude/settings.local.json").exists()
    assert "swarmforge-design" not in (workspace / ".git/info/exclude").read_text()


def test_one_project_also_exports_project(tmp_path):
    from conftest import make_workspace
    from sfd.pack import Pack

    workspace = make_workspace(tmp_path, {"projects": {"one": {"project_root": "../app", "source_roots": ["src"]}}})
    plan = full_plan(Pack.load(workspace.resolve(), {}))
    assert plan.env["PROJECT"] == str(workspace.resolve() / "app")


def test_run_refuses_a_pack_without_a_config(workspace):
    for name in ("pack.local.json", "pack.json"):
        (workspace / "swarm-forge-lite/config" / name).unlink()
    stdout = io.StringIO()
    assert run(["--project", str(workspace)], {}, stdout) == 1 and "install" in stdout.getvalue()


def _settings(workspace, where):
    return json.loads((where / ".claude/settings.local.json").read_text())


def test_setup_in_a_project_folder_pins_sessions_there(workspace):
    app = workspace / "app"
    assert run(["--project", str(app)], {}, io.StringIO()) == 0
    env = _settings(workspace, app)["env"]
    assert env["PACK_PROJECT"] == "app" and env["PROJECT"] == str(app)
    assert run(["--project", str(app), "--undo"], {}, io.StringIO()) == 0
    assert not (app / ".claude/settings.local.json").exists()


def test_setup_in_the_workspace_pins_nothing_unless_asked(workspace):
    assert run(["--project", str(workspace)], {}, io.StringIO()) == 0
    assert "PACK_PROJECT" not in _settings(workspace, workspace)["env"]
    stdout = io.StringIO()
    assert run(["--project", str(workspace), "--select", "svc"], {}, stdout) == 0
    assert "pin sessions here to project svc" in stdout.getvalue()
    stdout = io.StringIO()
    assert run(["--project", str(workspace), "--select", "nope"], {}, stdout) == 1
    assert "known: app, svc" in stdout.getvalue()
    assert run(["--project", str(workspace / "app"), "--select", "none"], {}, io.StringIO()) == 0
    assert "PACK_PROJECT" not in _settings(workspace, workspace / "app")["env"]


def test_a_folder_shared_by_two_projects_is_resolved_by_their_roots(tmp_path):
    from conftest import make_workspace
    from sfd.pack import Pack

    shared = {
        "projects": {
            "ds": {"project_root": "../app", "source_roots": ["src/ds"], "docs_root": "docs/ds"},
            "cs": {"project_root": "../app", "source_roots": ["src/cs"], "docs_root": "docs/cs"},
        }
    }
    workspace = make_workspace(tmp_path, shared).resolve()
    pack = Pack.load(workspace, {})
    assert pack.project_at(workspace / "app") is None
    assert pack.project_at(workspace / "app/src/cs/x").name == "cs"
    assert pack.project_at(workspace / "elsewhere") is None


def test_a_project_folder_gets_the_pack_as_an_extra_directory(workspace):
    app = workspace / "app"
    assert run(["--project", str(app)], {}, io.StringIO()) == 0
    permissions = _settings(workspace, app)["permissions"]
    assert permissions["additionalDirectories"] == [str(workspace / "swarm-forge-lite")]
    assert f"Read(/{workspace}/swarm-forge-lite/**)" in permissions["allow"]
    assert run(["--project", str(app), "--undo"], {}, io.StringIO()) == 0
    assert not (app / ".claude/settings.local.json").exists()
