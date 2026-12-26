from __future__ import annotations

import json
import re
from pathlib import Path

from agent_experiment_kit import __version__

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "evidence-first-experiments" / "SKILL.md"


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, f"{path} has no frontmatter"
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if line and not line.startswith(" ") and ":" in line:
            key, value = line.split(":", 1)
            fields[key] = value.strip()
    return fields


def test_versions_move_together() -> None:
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    declared = re.search(r'^version = "([^"]+)"$', project, re.MULTILINE)
    assert declared and declared.group(1) == __version__
    claude = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text("utf-8"))
    market = json.loads(
        (ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8")
    )
    codex_market = json.loads(
        (ROOT / ".agents" / "plugins" / "marketplace.json").read_text("utf-8")
    )
    assert claude["version"] == __version__
    assert codex["version"] == __version__
    assert [plugin["version"] for plugin in market["plugins"]] == [__version__]
    assert [plugin["version"] for plugin in codex_market["plugins"]] == [__version__]


def test_skill_copies_are_identical_to_the_source() -> None:
    source = SKILL.read_bytes()
    for copy in (
        ROOT / ".agents" / "skills" / "evidence-first-experiments" / "SKILL.md",
        ROOT / ".codex" / "skills" / "evidence-first-experiments" / "SKILL.md",
    ):
        assert copy.read_bytes() == source, f"{copy} differs from {SKILL}"


def test_skill_frontmatter_is_portable_across_harnesses() -> None:
    fields = frontmatter(SKILL)
    assert fields["name"] == SKILL.parent.name
    assert fields["description"] and not fields["description"].startswith("|")
    assert set(fields) <= {"name", "description", "license", "metadata"}
    body = SKILL.read_text(encoding="utf-8")
    for heading in ("## When to Activate", "## Anti-Patterns", "## Related Skills"):
        assert heading in body
    assert len(body.splitlines()) < 500


def test_skill_links_survive_being_copied_elsewhere() -> None:
    # The skill is read from three folders here and from any project it is
    # installed in. A relative link only works from one of them.
    body = SKILL.read_text(encoding="utf-8")
    assert not re.findall(r"\]\((?!https?://|#)", body), "relative link in the skill"
    base = "https://github.com/raydeStar/agent-experiment-kit/blob/main/"
    defined = dict(re.findall(r"^\[([^\]]+)\]: (\S+)$", body, re.MULTILINE))
    used = set(re.findall(r"\]\[([^\]]+)\]", body))
    assert used and used == set(defined)
    for url in defined.values():
        assert url.startswith(base)
        assert (ROOT / url.removeprefix(base)).is_file(), f"{url} has no source file"


def test_plugin_manifests_use_the_shapes_each_harness_expects() -> None:
    claude = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    assert claude["skills"] == ["./skills/"]
    assert "agents" not in claude
    codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text("utf-8"))
    assert codex["skills"] == "./skills/"
    market = json.loads(
        (ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8")
    )
    assert market["plugins"][0]["source"] == "./"
    assert market["plugins"][0]["name"] == claude["name"] == codex["name"]


def test_agents_declare_a_scalar_tool_allowlist() -> None:
    agents = sorted((ROOT / "agents").glob("*.md"))
    assert agents
    for path in agents:
        fields = frontmatter(path)
        assert fields["name"] == path.stem
        assert fields["description"]
        assert fields["model"] in {"haiku", "sonnet", "opus", "inherit"}
        assert fields["tools"] and not fields["tools"].startswith("[")


def test_documents_link_to_files_that_exist() -> None:
    pattern = re.compile(r"\]\((?!https?://|#)([^)#]+)")
    for document in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        for target in pattern.findall(document.read_text(encoding="utf-8")):
            assert (document.parent / target).exists(), f"{document}: {target}"
