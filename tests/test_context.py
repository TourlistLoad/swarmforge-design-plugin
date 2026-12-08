"""Session and subagent context: resolved paths, the mapping, and the hook cap."""

from sfd.context import CAP, fit, session_context, subagent_context


def test_the_operator_s_session_gets_the_mapping_and_paths(workspace, pack):
    text = session_context(pack, agent=False, session_id="s1")
    assert "Claude Code" in text and str(pack.project) in text and "session id: s1" in text
    assert "pack.local.json" in text and "PACK_PROJECT, else this folder" in text and "BOARDS" in text
    assert "/swarmforge-design:setup" in text
    assert "Entry points" not in session_context(pack, agent=True)


def test_a_worker_gets_its_task_every_project_and_project_md(workspace):
    from conftest import add_task
    from sfd import board
    from sfd.pack import Pack

    add_task(workspace, "g1", "T01", write=["src/app/labels.py"])
    pack = Pack.load(workspace, {})
    text = subagent_context("coder", pack, board.load_task(pack, "g1", "T01"))
    assert "g1/T01" in text and str(workspace / "app/src/app/labels.py") in text and "SWARM_WB=g1-T01" in text
    assert "app (default)" in text and str(workspace / "svc/checks/features") in text and "Jetson" in text
    assert "No board task is bound" in subagent_context("coder", pack)


def test_a_missing_project_md_is_named(workspace, pack):
    (workspace / "swarm-forge-lite/PROJECT.md").unlink()
    assert "does not exist yet" in subagent_context("coder", pack)


def test_the_last_report_is_named(pack):
    pack.reports.mkdir(parents=True)
    (pack.reports / "progress.json").write_text('{"role": "coder"}')
    assert '"role": "coder"' in session_context(pack, agent=True)


def test_text_stays_under_the_cap():
    assert len(fit("x" * 20_000)) <= CAP
    assert fit("short") == "short"


def test_a_pinned_session_is_told_its_project(workspace):
    from sfd.pack import Pack

    pinned = Pack.load(workspace, {"PACK_PROJECT": "svc"})
    text = session_context(pinned, agent=True)
    assert "works on project `svc`" in text and "svc (this session)" in text
    wrong = Pack.load(workspace, {"PACK_PROJECT": "nope"})
    assert "names no configured project" in session_context(wrong, agent=True)
    assert "works on project" not in session_context(Pack.load(workspace, {}), agent=True)
    in_folder = Pack.load(workspace / "svc", {})
    assert "this folder is in svc" in session_context(in_folder, agent=True)


def test_a_lead_session_gets_project_md(pack):
    assert "Jetson" in session_context(pack, agent=True)
    assert "Jetson" not in session_context(pack, agent=False)
