"""Find the design-boosted pack and resolve its config, the one place its paths live.

A pack is a folder with `constitution.md` and `protocol/planner-lead.md` (0.3 and later). Its config follows
the pack's own rule (`tools/shared/packconfig.py`): `SWARM_CONFIG`, then `config/pack.local.json`, then the
tracked legacy `config/pack.json`; a value may carry the `<PACK>` token, and a project's own
`.swarmforge.json` layers beneath the local entry (local wins). One pack serves several projects: the
selection is `PACK_PROJECT`, else the project whose tree holds the folder Claude Code runs in, else
`default_project`, scored exactly as the pack scores it. Every path follows `tools/README.md`: `project_root` resolves against the pack, every other path
against that project. Claude Code may run in the folder that holds the pack, in the pack, or in a project
with the pack beside it. Where no pack is found, every hook stays silent.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
PACK_DIR_NAME = "swarm-forge-lite"
PACK_ENV = "SWARM_PACK"
CONFIG_ENV = "SWARM_CONFIG"
TOKEN = "<PACK>"
META_NAMES = (".claude", "CLAUDE.md", "CLAUDE.local.md")
CONFIG_NAMES = ("pack.local.json", "pack.json")


LEAD_CARD = "protocol/planner-lead.md"
PROJECT_CONFIG_NAME = ".swarmforge.json"
TOP_LAYER_KEYS = ("thresholds", "toolchains", "concurrency")


def is_pack(path: Path) -> bool:
    return (path / "constitution.md").is_file() and (path / LEAD_CARD).is_file()


def is_old_pack(path: Path) -> bool:
    """A 0.1/0.2 pack (seven roles, no planner-lead): plugin 1.x serves it, not this one."""
    return (path / "constitution.md").is_file() and (path / "protocol/orchestrator.md").is_file() and not is_pack(path)


def find_pack(where: Path, environ) -> Path | None:
    """`SWARM_PACK`, else `<where>/swarm-forge-lite`, `<where>` itself, a child, or a sibling of `<where>`."""
    chosen = environ.get(PACK_ENV)
    candidates = [Path(chosen).expanduser()] if chosen else _candidates(Path(where))
    for candidate in candidates:
        if is_pack(candidate):
            return candidate.resolve()
    return None


def missing_note(where: Path, environ) -> str:
    """Why no pack loads at `where`: none at all, or an older pack this plugin does not serve."""
    chosen = environ.get(PACK_ENV)
    candidates = [Path(chosen).expanduser()] if chosen else _candidates(Path(where))
    old = next((candidate for candidate in candidates if is_old_pack(candidate)), None)
    if old is not None:
        return (
            f"{old} is a 0.1/0.2 design pack (no {LEAD_CARD}); plugin 2.x serves 0.3 and later. Update the "
            "pack (`python3 tools/update.py check`, then apply) or keep plugin 1.2"
        )
    return f"no design pack at {where} (expected {where}/{PACK_DIR_NAME} with {LEAD_CARD})"


def config_path(root: Path, environ) -> Path | None:
    """The config this run uses, in the pack's own precedence order."""
    requested = str(environ.get(CONFIG_ENV) or "").strip()
    if requested:
        return Path(requested).expanduser().resolve()
    return next((root / "config" / name for name in CONFIG_NAMES if (root / "config" / name).is_file()), None)


def _candidates(where: Path) -> list:
    """Here, a child, then `swarm-forge-lite` beside each of the next few ancestors (a folder deep in a project)."""
    ancestors = [where.parent, *list(where.parent.parents)[:3]]
    return [where / PACK_DIR_NAME, where, *_children(where), *(folder / PACK_DIR_NAME for folder in ancestors)]


def _children(where: Path) -> list:
    try:
        return sorted(child for child in where.iterdir() if child.is_dir() and not child.name.startswith("."))
    except OSError:
        return []


def is_under(path: Path, root: Path | None) -> bool:
    return root is not None and (path == root or root in path.parents)


@dataclass(frozen=True)
class Project:
    """One entry of the `projects` map, every path absolute."""

    name: str
    project: Path
    sources: tuple = ()
    tests: tuple = ()
    unit: Path | None = None
    lint: Path | None = None
    features: Path | None = None
    artifacts: Path | None = None
    docs: Path | None = None
    design: Path | None = None  # `<PROJECT>/<design_root>`; None: the legacy `<PACK>/architecture/<name>/`
    class_root: Path | None = None
    acceptance: str = ""
    problem: str = ""

    @classmethod
    def from_entry(cls, name: str, root: Path, entry: dict) -> Project:
        project = _resolve(root, entry.get("project_root", ".."))

        def under(value):
            return _resolve(project, value) if value else None

        problem = (
            "" if project.is_dir() else f"project {name}: project_root {entry.get('project_root')!r} is not a folder"
        )
        return cls(
            name=name,
            project=project,
            sources=tuple(under(value) for value in entry.get("source_roots") or ()),
            tests=tuple(under(value) for value in entry.get("test_paths") or ()),
            unit=under(entry.get("unit_paths")),
            lint=under(entry.get("lint_paths")),
            features=under(entry.get("features")),
            artifacts=under(entry.get("artifacts_root") or "tmp"),
            docs=under(entry.get("docs_root") or "docs"),
            design=under(entry.get("design_root")),
            class_root=under(entry.get("class_root")),
            acceptance=str(entry.get("acceptance_command") or ""),
            problem=problem,
        )

    def rows(self) -> list:
        rows = [("PROJECT", self.project)]
        rows += [("SOURCE", root) for root in self.sources] + [("TESTS", root) for root in self.tests]
        rows += [("UNIT", self.unit), ("LINT", self.lint), ("FEATURES", self.features), ("DOCS", self.docs)]
        rows += [("DESIGN", self.design), ("ARTIFACTS", self.artifacts)]
        return [(label, path) for label, path in rows if path is not None]


@dataclass(frozen=True)
class Pack:
    """The pack, its config file, and every project the config names."""

    where: Path  # the folder Claude Code runs in
    root: Path  # $PACK
    config: Path | None = None
    projects: tuple = ()
    default: str = ""
    selector: str = "PACK_PROJECT"
    problem: str = ""  # why the config does not resolve, else ""
    environ: dict = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def load(cls, where: Path, environ=None) -> Pack | None:
        environ = dict(os.environ if environ is None else environ)
        root = find_pack(Path(where), environ)
        if root is None:
            return None
        where = Path(where).resolve()
        config = config_path(root, environ)
        if config is None:
            return cls(
                where,
                root,
                problem="no pack config: run tools/install.py (/swarmforge-design:install)",
                environ=environ,
            )
        try:
            data = _layered(_expand(json.loads(config.read_text(encoding="utf-8")), root), root)
        except (OSError, ValueError) as error:
            return cls(where, root, config, problem=f"{config.name} does not parse: {error}", environ=environ)
        return cls.from_config(where, root, data, config, environ)

    @classmethod
    def from_config(cls, where: Path, root: Path, data: dict, config: Path | None = None, environ=None) -> Pack:
        if not isinstance(data.get("projects"), dict):  # the 0.1 shape: one project, no map
            name = Path(str(data.get("project_root", "project"))).name or "project"
            data = {"default_project": name, "projects": {name: data}}
        projects = tuple(Project.from_entry(name, root, entry) for name, entry in data["projects"].items())
        default = str(data.get("default_project") or (projects[0].name if len(projects) == 1 else ""))
        problems = [project.problem for project in projects if project.problem]
        if default and default not in {project.name for project in projects}:
            problems.append(f"default_project {default!r} is not configured")
        return cls(
            where,
            root,
            config,
            projects,
            default,
            str(data.get("selector_env") or "PACK_PROJECT"),
            "; ".join(problems),
            dict(environ or {}),
        )

    # -- selection --------------------------------------------------------------------------------------

    @property
    def selected(self) -> Project | None:
        """`PACK_PROJECT`, else the project this folder is in, else `default_project` (the pack's own order)."""
        if self.chosen:
            return self.pinned
        return self.project_at(self.where) or next((p for p in self.projects if p.name == self.default), None)

    @property
    def chosen(self) -> str:
        """What `PACK_PROJECT` names in this session's environment ("" when unset)."""
        return str(self.environ.get(self.selector) or "").strip()

    @property
    def pinned(self) -> Project | None:
        """The project this session is pinned to by `PACK_PROJECT`, or None (unset, or not configured)."""
        return (
            next((project for project in self.projects if project.name == self.chosen), None) if self.chosen else None
        )

    def project_at(self, where: Path) -> Project | None:
        """The project the folder `where` is in, scored as `packconfig._match_cwd` scores it: the deepest
        project tree that holds it wins (its root, a `<root>/<name>` folder, then its configured roots);
        None on a tie or when no project holds it."""
        scored = [(score, project) for project in self.projects if (score := _cwd_score(where, project))]
        if not scored:
            return None
        top = max(score for score, _ in scored)
        winners = [project for score, project in scored if score == top]
        return winners[0] if len(winners) == 1 else None

    @property
    def project(self) -> Path:
        chosen = self.selected
        return chosen.project if chosen else self.root.parent

    def every(self, attribute: str) -> tuple:
        """One root kind across every project (`sources` and `tests` flattened), without None."""
        found = []
        for project in self.projects:
            value = getattr(project, attribute)
            found.extend(value if isinstance(value, tuple) else [value])
        return tuple(dict.fromkeys(path for path in found if path is not None))

    def owner(self, path: Path) -> Project | None:
        """The project whose tree holds `path` (the deepest project root wins)."""
        holding = [project for project in self.projects if is_under(path, project.project)]
        return max(holding, key=lambda project: len(project.project.parts), default=None)

    # -- the pack's own places --------------------------------------------------------------------------

    @property
    def architecture(self) -> Path:
        """The legacy, read-only design location (`architecture/<project>/`)."""
        return self.root / "architecture"

    @property
    def scratch(self) -> Path:
        """`<PACK>/tmp`: gitignored scratch the pack already keeps."""
        return self.root / "tmp"

    @property
    def reports(self) -> Path:
        """Where the plugin keeps each role's last report."""
        return self.scratch / "claude-reports"

    @property
    def boards(self) -> Path:
        """`<PACK>/local/boards`: the Swarm Boards (hot, gitignored working state)."""
        return self.root / "local" / "boards"

    @property
    def workbenches(self) -> Path:
        """`<PACK>/tmp/wb`: one `$SWARM_WB` sandbox per task."""
        return self.scratch / "wb"

    @property
    def dispatches(self) -> Path:
        """Where the plugin remembers which subagent works which board task."""
        return self.scratch / "claude-dispatch"

    @property
    def workspace_roots(self) -> tuple:
        """Where a session may read and run commands: here, the pack, and every project."""
        return tuple(dict.fromkeys((self.where, self.root, *(project.project for project in self.projects))))

    def meta(self) -> tuple:
        """Agent configuration nobody but the operator edits: Claude Code's own files and this plugin."""
        bases = dict.fromkeys((self.where, *(project.project for project in self.projects)))
        return tuple(base / name for base in bases for name in META_NAMES) + (PLUGIN_ROOT, Path.home() / ".claude")

    def rel(self, path: Path) -> str:
        """`path` relative to where Claude Code runs, when it is inside; else absolute."""
        try:
            return str(Path(path).relative_to(self.where)) or "."
        except ValueError:
            return str(path)


def _cwd_score(where: Path, project: Project) -> tuple | None:
    root = project.project
    candidates = [(root, 0)] + ([(root / project.name, 1)] if (root / project.name).is_dir() else [])
    trees = (
        project.class_root,
        project.unit,
        project.lint,
        project.docs,
        project.design,
        project.features,
        *project.sources,
        *project.tests,
    )
    candidates += [(tree, 2) for tree in trees if tree is not None and tree != root]
    scores = [(len(tree.parts), tier) for tree, tier in candidates if is_under(where, tree)]
    return max(scores) if scores else None


def _layered(data: dict, root: Path) -> dict:
    """A project's own `.swarmforge.json` beneath its local entry (local wins), as packconfig layers it."""
    projects = data.get("projects")
    if not isinstance(projects, dict):
        return data
    for name, entry in list(projects.items()):
        if not isinstance(entry, dict) or "project_root" not in entry:
            continue
        own = _resolve(root, str(entry["project_root"])) / PROJECT_CONFIG_NAME
        try:
            base = _expand(json.loads(own.read_text(encoding="utf-8")), root) if own.is_file() else None
        except (OSError, ValueError):
            base = None
        if not isinstance(base, dict):
            continue
        if isinstance(base.get("projects"), dict):
            base = base["projects"].get(name) if isinstance(base["projects"].get(name), dict) else {}
        else:
            base = {
                key: value
                for key, value in base.items()
                if key not in (*TOP_LAYER_KEYS, "selector_env", "default_project")
            }
        projects[name] = _deep_merge(base, entry)
    return data


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        merged[key] = (
            _deep_merge(merged[key], value) if isinstance(merged.get(key), dict) and isinstance(value, dict) else value
        )
    return merged


def _expand(value, root: Path):
    """`<PACK>` replaced in every string, recursively, as packconfig.expand does."""
    if isinstance(value, str):
        return value.replace(TOKEN, str(root))
    if isinstance(value, list):
        return [_expand(item, root) for item in value]
    if isinstance(value, dict):
        return {key: _expand(item, root) for key, item in value.items()}
    return value


def _resolve(base: Path, value: str) -> Path:
    path = Path(str(value)).expanduser()
    return Path(os.path.normpath(path if path.is_absolute() else base / path))
