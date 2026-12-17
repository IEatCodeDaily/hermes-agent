"""HERMES_LOCAL_COMPUTE_POLICY gates local execution before anything runs."""

import os
import stat

from terminal_backends.local import LocalEnvironment


def _checker(tmp_path, body):
    path = tmp_path / "checker"
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


def test_denied_command_never_runs(tmp_path, monkeypatch):
    marker = tmp_path / "ran"
    env = LocalEnvironment(cwd=str(tmp_path), timeout=30)
    monkeypatch.setenv("HERMES_LOCAL_COMPUTE_POLICY",
                       _checker(tmp_path, 'grep -q make && { echo "BLOCKED: no make"; exit 1; }; exit 0\n'))
    denied = env.execute(f"make && touch {marker}")
    assert denied["returncode"] == 126 and "BLOCKED: no make" in denied["output"]
    assert not marker.exists()
    allowed = env.execute(f"touch {marker}")
    assert allowed["returncode"] == 0 and marker.exists()


def test_broken_checker_fails_closed(tmp_path, monkeypatch):
    env = LocalEnvironment(cwd=str(tmp_path), timeout=30)
    monkeypatch.setenv("HERMES_LOCAL_COMPUTE_POLICY", str(tmp_path / "missing"))
    result = env.execute("true")
    assert result["returncode"] == 126 and "failed closed" in result["output"]
    assert os.environ["HERMES_LOCAL_COMPUTE_POLICY"].endswith("missing")


def test_denied_background_command_never_runs(tmp_path, monkeypatch):
    import time

    import hermes_cli.config as _cfg
    from terminal_backends.process_registry import ProcessRegistry

    monkeypatch.setattr(_cfg, "read_raw_config", lambda *a, **k: {})
    monkeypatch.setenv("HERMES_LOCAL_COMPUTE_POLICY",
                       _checker(tmp_path, 'grep -q make && { echo "BLOCKED: no make"; exit 1; }; exit 0\n'))
    marker = tmp_path / "ran"
    session = ProcessRegistry().spawn_local(f"make; touch {marker}", cwd=str(tmp_path), task_id="t")
    deadline = time.monotonic() + 15
    while not session.exited and time.monotonic() < deadline:
        time.sleep(0.05)
    assert session.exit_code == 126 and "BLOCKED: no make" in session.output_buffer
    assert session.command == f"make; touch {marker}" and not marker.exists()
