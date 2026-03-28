#!/usr/bin/env python3

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CURSOR_GLOBS = ["**/*"]
DEFAULT_CLAUDE_MODEL = "sonnet"
REQUIRED_STRING_FIELDS = ("id", "title", "description", "prompt")


class BuildError(Exception):
    """Raised when an agent definition cannot be parsed or rendered."""


@dataclass(frozen=True)
class AgentDefinition:
    id: str
    title: str
    description: str
    prompt: str
    globs: list[str]
    tools: list[str]
    model: str | None
    always_apply: bool


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build cross-platform agent description files from YAML sources."
    )
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument(
        "--source-dir",
        type=Path,
        default=Path("agents"),
        help="Directory containing YAML agent definitions.",
    )
    source_group.add_argument(
        "--input-file",
        type=Path,
        help="Single YAML agent definition file to build.",
    )
    parser.add_argument(
        "--dist-dir",
        type=Path,
        default=Path("dist"),
        help="Directory where generated files are written.",
    )
    return parser.parse_args()


def load_agent_definition(path: Path) -> AgentDefinition:
    try:
        raw_data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise BuildError(f"{path}: invalid YAML: {error}") from error

    if not isinstance(raw_data, dict):
        raise BuildError(f"{path}: expected a YAML mapping at the top level")

    for field_name in REQUIRED_STRING_FIELDS:
        value = raw_data.get(field_name)
        if not isinstance(value, str) or not value.strip():
            raise BuildError(f"{path}: missing required string field '{field_name}'")

    globs = validate_string_list(path, raw_data.get("globs"), "globs") or []
    tools = validate_string_list(path, raw_data.get("tools"), "tools") or []

    model = raw_data.get("model")
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise BuildError(f"{path}: optional field 'model' must be a non-empty string")

    always_apply = raw_data.get("alwaysApply", False)
    if not isinstance(always_apply, bool):
        raise BuildError(f"{path}: optional field 'alwaysApply' must be a boolean")

    return AgentDefinition(
        id=raw_data["id"].strip(),
        title=raw_data["title"].strip(),
        description=raw_data["description"].strip(),
        prompt=normalize_prompt(raw_data["prompt"]),
        globs=globs,
        tools=tools,
        model=model.strip() if isinstance(model, str) else None,
        always_apply=always_apply,
    )


def validate_string_list(
    path: Path, value: Any, field_name: str
) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise BuildError(f"{path}: optional field '{field_name}' must be a list of strings")
    return [item.strip() for item in value]


def normalize_prompt(prompt: str) -> str:
    cleaned_prompt = prompt.rstrip()

    # Some YAML block strings are authored with wrapper quotes to placate editors.
    # Strip only a single leading/trailing wrapper quote rather than touching
    # quotes that appear inside the prompt body.
    if cleaned_prompt.startswith(("\"", "'")):
        cleaned_prompt = cleaned_prompt[1:]
    if cleaned_prompt.endswith(("\"", "'")):
        cleaned_prompt = cleaned_prompt[:-1]

    return cleaned_prompt.lstrip("\n").rstrip()


def render_codex(agent: AgentDefinition) -> str:
    return "\n".join(
        [
            f'id = {toml_string(agent.id)}',
            f'title = {toml_string(agent.title)}',
            f'description = {toml_string(agent.description)}',
            'prompt = """',
            agent.prompt,
            '"""',
            "",
        ]
    )


def render_claude(agent: AgentDefinition) -> str:
    frontmatter = dump_frontmatter(
        {
            "name": agent.id,
            "description": agent.description,
            "tools": ", ".join(agent.tools),
            "model": agent.model or DEFAULT_CLAUDE_MODEL,
        }
    )
    return f"---\n{frontmatter}---\n\n{agent.prompt}\n"


def render_cursor(agent: AgentDefinition) -> str:
    frontmatter = dump_frontmatter(
        {
            "description": agent.description,
            "globs": agent.globs or DEFAULT_CURSOR_GLOBS,
            "alwaysApply": agent.always_apply,
        }
    )
    return f"---\n{frontmatter}---\n\n{agent.prompt}\n"


def dump_frontmatter(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=False)


def toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def write_output(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def iter_source_files(source_dir: Path) -> list[Path]:
    paths = sorted(source_dir.glob("*.yaml")) + sorted(source_dir.glob("*.yml"))
    if not paths:
        raise BuildError(f"No agent definition files found in {source_dir}")
    return paths


def resolve_source_files(args: argparse.Namespace) -> list[Path]:
    if args.input_file is not None:
        if not args.input_file.is_file():
            raise BuildError(f"Input file not found: {args.input_file}")
        return [args.input_file]

    return iter_source_files(args.source_dir)


def build_agent(agent: AgentDefinition, dist_dir: Path) -> list[Path]:
    output_paths = [
        dist_dir / "codex" / agent.id / f"{agent.id}.toml",
        dist_dir / "claude" / f"{agent.id}.md",
        dist_dir / "cursor" / f"{agent.id}.mdc",
    ]
    renderers = [render_codex, render_claude, render_cursor]

    for output_path, renderer in zip(output_paths, renderers, strict=True):
        write_output(output_path, renderer(agent))

    return output_paths


def main() -> int:
    args = parse_args()
    dist_dir = args.dist_dir

    try:
        source_files = resolve_source_files(args)
        generated_files: list[Path] = []
        seen_ids: set[str] = set()

        for source_file in source_files:
            agent = load_agent_definition(source_file)
            if agent.id in seen_ids:
                raise BuildError(
                    f"{source_file}: duplicate agent id '{agent.id}' would overwrite generated files"
                )
            seen_ids.add(agent.id)
            generated_files.extend(build_agent(agent, dist_dir))
    except BuildError as error:
        print(f"Error: {error}")
        return 1

    print(f"Built {len(generated_files)} files from {len(source_files)} agent definition(s).")
    for generated_file in generated_files:
        print(generated_file)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
