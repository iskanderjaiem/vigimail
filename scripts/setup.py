"""Prepare a virtual environment to test Vigimail. Needs uv (https://docs.astral.sh/uv/).

    python scripts/setup.py            the latest Home Assistant the test tools know
    python scripts/setup.py --oldest   the oldest Home Assistant that Vigimail supports

Then run `.venv/bin/pytest`.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).parent.parent
PYTHON = ROOT / ".venv" / "bin" / "python"
TOOLS = "pytest-homeassistant-custom-component"
OLDEST = "0.13.354"  # Home Assistant 2026.8.0
# What Vigimail and its tests load
INTEGRATIONS = [
    "ai_task", "automation", "binary_sensor", "button", "calendar", "diagnostics", "event",
    "homeassistant", "persistent_notification", "repairs", "sensor",
]  # fmt: skip


def _install(*packages: str) -> None:
    subprocess.run(["uv", "pip", "install", "--python", PYTHON, *packages], check=True)


def _requirements(components: Path) -> list[str]:
    """Return what Home Assistant would install at runtime."""
    found: set[str] = set()
    waiting, seen = list(INTEGRATIONS), set()
    while waiting:
        name = waiting.pop()
        path = components / name / "manifest.json"
        if name in seen or not path.exists():
            continue
        seen.add(name)
        manifest = json.loads(path.read_text("utf-8"))
        found.update(manifest.get("requirements", []))
        waiting += manifest.get("dependencies", []) + manifest.get("after_dependencies", [])
    return sorted(found)


def _name(package: str) -> str:
    return re.sub(r"[-_.]+", "-", package).lower()


def main() -> None:
    subprocess.run(["uv", "venv", "--clear", "--python", "3.14", ROOT / ".venv"], check=True)
    own = json.loads((ROOT / "custom_components/vigimail/manifest.json").read_text("utf-8"))
    tools = f"{TOOLS}=={OLDEST}" if "--oldest" in sys.argv[1:] else TOOLS
    _install(tools, "aiodns", *own["requirements"])

    home = next((ROOT / ".venv" / "lib").glob("python*/site-packages/homeassistant"))
    _install(*_requirements(home / "components"))

    # The test tools take the newest libraries, Home Assistant wants precise versions
    wanted = {}
    for line in (home / "package_constraints.txt").read_text("utf-8").splitlines():
        if pinned := re.fullmatch(r"([\w.\-]+)==(\S+)", line.strip()):
            wanted[_name(pinned[1])] = pinned[2]
    listed = subprocess.run(
        ["uv", "pip", "list", "--python", PYTHON, "--format", "json"],
        check=True,
        capture_output=True,
    )
    installed = {_name(one["name"]): one["version"] for one in json.loads(listed.stdout)}
    _install(
        *(
            f"{name}=={version}"
            for name, version in wanted.items()
            if installed.get(name, version) != version
        ),
        "ruff",
    )


if __name__ == "__main__":
    main()
