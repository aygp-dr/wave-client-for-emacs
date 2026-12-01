"""Servers started from this repo must listen on loopback unless told otherwise.

Reads tracked files only: it never imports or starts a server.
"""

import ast
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LOOPBACK = {"127.0.0.1", "::1"}
# Prose, vendored history and data: nothing here starts a server.
SKIPPED = (".beads/", "experiments/", "resources/", "specs/", "uv.lock")
THIS_FILE = Path(__file__).resolve().relative_to(REPO).as_posix()

WILDCARD = re.compile(r"(?<![\d.])0\.0\.0\.0(?![\d.])|\[::\]|--host[= ]+['\"]?::(?!1)")
HOST_OPTION = re.compile(r"--host[= ]+['\"]?([^\s'\"]+)")
SERVER_COMMAND = re.compile(r"\buvicorn\s+[\w.]+:\w+|prism-cli\s+mock\b")
PUBLISHED_PORT = re.compile(r"(?:\s-p|--publish)[= ]+['\"]?(\S+)")


def command_problems(text: str) -> list[str]:
    """Problems in TEXT's lines, after joining backslash continuations."""
    problems = []
    for line in re.sub(r"\\\n\s*", " ", text).splitlines():
        if WILDCARD.search(line):
            problems.append(f"wildcard address: {line.strip()}")
        elif SERVER_COMMAND.search(line):
            # An explicit --host also beats a UVICORN_HOST in the environment.
            hosts = HOST_OPTION.findall(line)
            if not hosts or not set(hosts) <= LOOPBACK:
                problems.append(f"server without a loopback --host: {line.strip()}")
        if re.search(r"\b(podman|docker)\b.*\brun\b", line):
            for published in PUBLISHED_PORT.findall(line):
                if not published.startswith(("127.0.0.1:", "[::1]:")):
                    problems.append(f"port published beyond loopback: {line.strip()}")
    return problems


def python_problems(source: str) -> list[str]:
    """uvicorn.run / uvicorn.Config calls whose host isn't a loopback literal."""
    problems = []
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"run", "Config"}
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "uvicorn"
        ):
            hosts = [
                keyword.value.value
                for keyword in node.keywords
                if keyword.arg == "host" and isinstance(keyword.value, ast.Constant)
            ]
            if not hosts or hosts[0] not in LOOPBACK:
                problems.append(f"line {node.lineno}: host must be a loopback literal")
    return problems


def tracked_files() -> list[str]:
    listing = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "-z"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [
        name
        for name in listing.split("\0")
        if name
        and not name.startswith(SKIPPED)
        and name != THIS_FILE
        and (REPO / name).is_file()
    ]


def test_no_tracked_default_opens_to_the_network():
    names = tracked_files()
    assert {"Makefile", "src/wave_client_server/__init__.py"} <= set(names)
    problems = []
    for name in names:
        try:
            text = (REPO / name).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # image or other binary
        found = command_problems(text)
        if name.endswith(".py"):
            found += python_problems(text)
        problems += [f"{name}: {problem}" for problem in found]
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    "line",
    [
        "uv run uvicorn pkg.mod:app --host 0.0.0.0 --port 1",
        "uv run uvicorn pkg.mod:app --port 1",
        "uv run uvicorn pkg.mod:app --host 192.168.1.5",
        "uv run uvicorn pkg.mod:app --host $(HOST)",
        "uv run uvicorn pkg.mod:app --host ::",
        "uv run uvicorn pkg.mod:app \\\n  --port 1 --reload",
        "npx @stoplight/prism-cli mock spec.yaml --port 4010",
        "podman run -d -p 9897:9898 image",
        "docker run --publish=0.0.0.0:1:1 image",
    ],
)
def test_check_rejects_open_commands(line):
    assert command_problems(line)


@pytest.mark.parametrize(
    "line",
    [
        "uv run uvicorn pkg.mod:app --host 127.0.0.1 --port 1",
        "uv run uvicorn pkg.mod:app \\\n  --host 127.0.0.1",
        "uv run uvicorn pkg.mod:app --host ::1",
        "podman run -d -p 127.0.0.1:9897:9898 image",
    ],
)
def test_check_accepts_loopback_commands(line):
    assert not command_problems(line)


@pytest.mark.parametrize(
    "call, is_open",
    [
        ('uvicorn.run(app, host="0.0.0.0")', True),
        ('uvicorn.run(app, host="")', True),
        ("uvicorn.run(app)", True),
        ("uvicorn.run(app, host=HOST)", True),
        ('uvicorn.run(app, host="127.0.0.1", reload=True)', False),
    ],
)
def test_check_reads_python_calls(call, is_open):
    assert bool(python_problems(call)) == is_open
