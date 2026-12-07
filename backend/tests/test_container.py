"""Container settings that keep the API alive for weeks: no zombie processes.

A shell-form HEALTHCHECK runs `/bin/sh -c "<cmd>"`. When a check times out Docker kills the shell, its child is
re-parented to PID 1 (uvicorn, node or caddy), which never reaps it: one zombie per timed-out check, until pids_limit
is reached and the server can no longer start a worker or run its health check (seen on 2026-12-07: 188 zombies).
Two guards: every check in exec form, and an init process (tini, `init: true`) as PID 1 in every service."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _dockerfiles() -> list[Path]:
    return [p for p in REPO.rglob("Dockerfile*") if "node_modules" not in p.parts and ".dart_tool" not in p.parts]


def _services(compose: str) -> dict[str, str]:
    """Top-level services of a compose file and their block of text (no YAML dependency)."""
    block = compose.split("\nservices:\n", 1)[1]
    block = re.split(r"\n(?=[a-z])", block, maxsplit=1)[0]  # up to the next top-level key
    parts = re.split(r"\n  ([a-z][\w-]*):\n", "\n" + block)
    return dict(zip(parts[1::2], parts[2::2]))


def test_every_healthcheck_is_in_exec_form():
    checks = [(p.relative_to(REPO), line.strip()) for p in _dockerfiles() for line in p.read_text().splitlines() if line.lstrip().startswith("HEALTHCHECK")]
    assert checks, "no HEALTHCHECK found"
    shell_form = [c for c in checks if not re.search(r"\bCMD \[", c[1]) and "NONE" not in c[1]]
    assert not shell_form, f"shell-form HEALTHCHECK leaks a zombie per timed-out check: {shell_form}"


def test_every_platform_service_runs_an_init_process():
    services = _services((REPO / "compose.platform.yaml").read_text())
    assert services, "no services parsed"
    missing = [name for name, body in services.items() if not re.search(r"^\s+init: true\s*(#.*)?$", body, re.M)]
    assert not missing, f"services without `init: true` (PID 1 would not reap zombies): {missing}"
