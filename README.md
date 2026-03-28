# Cross-Platform Agent Definition Generator

This repository contains a minimal builder that reads shared YAML agent definitions from `agents/` and generates prompt files for multiple coding tools.

## Source format

Each file in `agents/` must be YAML with this shape:

- `id`: string
- `title`: string
- `description`: string
- `prompt`: multiline string
- `globs`: optional string[]
- `tools`: optional string[]
- `model`: optional string
- `alwaysApply`: optional boolean

Example:

```yaml
id: reviewer
title: Code Reviewer
description: Reviews code for correctness, maintainability, and testing gaps.
prompt: |
  You are a senior code reviewer.

  Focus order:
  1. correctness
  2. security
  3. maintainability
  4. missing tests

  Be concrete and concise.
globs:
  - "**/*.ts"
  - "**/*.tsx"
tools:
  - Read
  - Glob
  - Grep
model: sonnet
alwaysApply: false
```

## How to run

Install the single dependency:

```bash
python3 -m pip install -r requirements.txt
```

Run the builder from the repository root:

```bash
python3 build_agents.py
```

The builder reads `*.yaml` and `*.yml` files from `agents/` and writes generated files into `dist/`.

To build just one source file:

```bash
python3 build_agents.py --input-file agents/planner.yaml
```

## Generated outputs

For each agent definition, the builder creates:

- `dist/codex/<id>/<id>.toml`
- `dist/claude/<id>.md`
- `dist/cursor/<id>.mdc`

The repository includes generated examples for `agents/reviewer.yaml`.
