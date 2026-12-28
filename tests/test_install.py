"""Runs install.sh into a temporary folder."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

SCRIPT = Path(__file__).parent.parent / "install.sh"


def install(folder, prefix, *args, python='exec "$REAL" "$@"'):
    """Run the script in `folder` with a `python3` that does what `python` says."""
    tools = folder / "tools"
    tools.mkdir(exist_ok=True)
    (tools / "python3").write_text(f"#!/bin/sh\n{python}\n")
    (tools / "python3").chmod(0o755)
    env = {**os.environ, "PREFIX": str(prefix), "PATH": f"{tools}:{os.environ['PATH']}",
           "REAL": sys.executable}
    return subprocess.run(["sh", str(SCRIPT), *args], cwd=folder, env=env, capture_output=True,
                          text=True)


def files(prefix):
    return {p.relative_to(prefix): p.read_bytes() for p in prefix.rglob("*") if p.is_file()}


def test_install_update_and_uninstall(tmp_path):
    prefix = tmp_path / "a folder"
    assert install(tmp_path, prefix).returncode == 0
    first = files(prefix)
    leftover = prefix / "lib/mouse-programmer/mouse_programmer/gone_in_the_update.py"
    leftover.write_text("")
    assert install(tmp_path, prefix).returncode == 0
    assert files(prefix) == first
    program = prefix / "bin/mouse-programmer"
    assert subprocess.run([program, "--version"], cwd="/", capture_output=True).returncode == 0
    assert install(tmp_path, prefix, "--uninstall").returncode == 0
    assert [p for p in files(prefix) if "__pycache__" not in p.parts] == []


@pytest.mark.parametrize("python", [
    'case "$*" in *PySide6*) exit 1;; esac; exec "$REAL" "$@"',             # PySide6 is missing
    'case "$*" in *version_info*3,*) exit 1;; esac; exec "$REAL" "$@"',     # Python is too old
])
def test_failed_update_keeps_the_installed_version(tmp_path, python):
    prefix = tmp_path / "prefix"
    install(tmp_path, prefix)
    before = files(prefix)
    assert install(tmp_path, prefix, python=python).returncode == 1
    assert before and files(prefix) == before


def test_relative_prefix(tmp_path):
    assert install(tmp_path, "out").returncode == 0
    program = tmp_path / "out/bin/mouse-programmer"
    assert subprocess.run([program, "--version"], cwd="/", capture_output=True).returncode == 0
