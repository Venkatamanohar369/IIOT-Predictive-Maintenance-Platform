"""Unit tests for `plantpulse.py`, root wrappers, and `scripts/` helpers."""

from __future__ import annotations

import ast
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import plantpulse
from scripts import env_checks, stack

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_temp_repo(tmp: str) -> Path:
    root = Path(tmp)
    (root / ".env.example").write_text(
        "# sample\nMQTT_HOST=mosquitto\nBACKEND_PORT=8000\n",
        encoding="utf-8",
    )
    (root / "backend").mkdir()
    (root / "simulator").mkdir()
    (root / "frontend").mkdir()
    return root


class TestLauncherStructure(unittest.TestCase):
    def test_root_cli_and_helpers_use_only_stdlib(self) -> None:
        allowed_local = {"scripts"}
        files = [
            REPO_ROOT / "plantpulse.py",
            REPO_ROOT / "scripts" / "env_checks.py",
            REPO_ROOT / "scripts" / "stack.py",
        ]
        stdlib = sys.stdlib_module_names
        for file_path in files:
            tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, stdlib | allowed_local, f"{file_path}: {top}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertIn(top, stdlib | allowed_local, f"{file_path}: {top}")

    def test_root_wrappers_exist_and_target_plantpulse_py(self) -> None:
        bat = REPO_ROOT / "plantpulse.bat"
        sh = REPO_ROOT / "plantpulse.sh"
        self.assertTrue(bat.is_file())
        self.assertTrue(sh.is_file())

        bat_text = bat.read_text(encoding="utf-8")
        sh_bytes = sh.read_bytes()
        sh_text = sh_bytes.decode("utf-8")

        self.assertIn("plantpulse.py", bat_text)
        self.assertIn("plantpulse.py", sh_text)
        self.assertTrue(sh_text.startswith("#!/usr/bin/env bash\n"))
        self.assertNotIn(b"\r\n", sh_bytes, "plantpulse.sh must use LF line endings")


class TestSetupAndConfig(unittest.TestCase):
    def test_setup_env_only_and_config_set_preserve_existing_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_temp_repo(tmp)

            rc = plantpulse.main(["setup", "--env-only"], repo_root=root)
            self.assertEqual(rc, 0)
            env_file = root / ".env"
            self.assertTrue(env_file.is_file())
            self.assertEqual(env_checks.parse_env_file(env_file)["MQTT_HOST"], "mosquitto")

            rc = plantpulse.main(
                ["config", "--set", "MQTT_HOST=localhost", "--set", "CUSTOM_FLAG=true"],
                repo_root=root,
            )
            self.assertEqual(rc, 0)
            parsed = env_checks.parse_env_file(env_file)
            self.assertEqual(parsed["MQTT_HOST"], "localhost")
            self.assertEqual(parsed["CUSTOM_FLAG"], "true")

            # Non-forced setup keeps existing .env edits intact
            rc = plantpulse.main(["setup", "--env-only"], repo_root=root)
            self.assertEqual(rc, 0)
            self.assertEqual(env_checks.parse_env_file(env_file)["MQTT_HOST"], "localhost")

            # Forced reset restores template values
            rc = plantpulse.main(["config", "--reset"], repo_root=root)
            self.assertEqual(rc, 0)
            self.assertEqual(env_checks.parse_env_file(env_file)["MQTT_HOST"], "mosquitto")

    def test_config_invalid_set_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_temp_repo(tmp)
            rc = plantpulse.main(["config", "--set", "NO_EQUALS"], repo_root=root)
            self.assertEqual(rc, 2)


class TestOpenAndDoctorCommands(unittest.TestCase):
    def test_find_open_url_priority_and_browser_launch(self) -> None:
        fake_services = {
            "dashboard": {"running": False, "url": "http://localhost:5173/", "port": 5173},
            "backend": {
                "running": True,
                "url": "http://localhost:8000",
                "docs_url": "http://localhost:8000/docs",
                "port": 8000,
                "health": {"status": "ok"},
            },
            "simulator": {
                "running": True,
                "url": "http://localhost:8100",
                "docs_url": "http://localhost:8100/docs",
                "port": 8100,
            },
            "mqtt": {"running": False, "port": 1883},
            "influxdb": {"running": False, "url": "http://localhost:8086", "port": 8086},
        }
        with (
            patch("scripts.env_checks.discover_services", return_value=fake_services),
            patch("scripts.stack.webbrowser.open", return_value=True) as mock_open,
        ):
            rc = plantpulse.main(["open"], repo_root=REPO_ROOT)
            self.assertEqual(rc, 0)
            mock_open.assert_called_once_with("http://localhost:8000/docs")

        # When dashboard is running, auto mode chooses dashboard first
        fake_services["dashboard"]["running"] = True
        with (
            patch("scripts.env_checks.discover_services", return_value=fake_services),
            patch("scripts.stack.webbrowser.open") as mock_open,
        ):
            rc = plantpulse.main(["open", "--no-browser"], repo_root=REPO_ROOT)
            self.assertEqual(rc, 0)
            mock_open.assert_not_called()

    def test_open_fails_cleanly_when_nothing_running(self) -> None:
        down = {
            "dashboard": {"running": False, "url": "http://localhost:5173/", "port": 5173},
            "backend": {"running": False, "url": "http://localhost:8000", "docs_url": "http://localhost:8000/docs", "port": 8000, "health": None},
            "simulator": {"running": False, "url": "http://localhost:8100", "docs_url": "http://localhost:8100/docs", "port": 8100},
            "mqtt": {"running": False, "port": 1883},
            "influxdb": {"running": False, "url": "http://localhost:8086", "port": 8086},
        }
        with patch("scripts.env_checks.discover_services", return_value=down):
            rc = plantpulse.main(["open"], repo_root=REPO_ROOT)
            self.assertEqual(rc, 1)

    def test_doctor_json_and_strict_mode(self) -> None:
        fake_report = {
            "platform": {"system": "Linux", "release": "6.0", "python_version": "3.12.0", "python_executable": sys.executable, "repo_root": str(REPO_ROOT)},
            "tools": {"docker": {"available": False, "version": None}, "docker_compose": {"available": False, "command": None, "version": None}, "node": {"available": False, "version": None}, "npm": {"available": False, "command": None, "version": None}},
            "config": {"env_exists": False, "env_example_exists": True, "env_path": str(REPO_ROOT / ".env")},
            "dependencies": {"python_installed": [], "python_missing": ["fastapi"], "python_ready": False, "frontend_node_modules": False},
            "services": {
                "dashboard": {"running": False, "url": "http://localhost:5173/", "port": 5173},
                "backend": {"running": False, "url": "http://localhost:8000", "docs_url": "http://localhost:8000/docs", "port": 8000, "health": None},
                "simulator": {"running": False, "url": "http://localhost:8100", "docs_url": "http://localhost:8100/docs", "port": 8100},
                "mqtt": {"running": False, "port": 1883},
                "influxdb": {"running": False, "url": "http://localhost:8086", "port": 8086},
            },
            "ready_modes": {"docker": False, "local_dev": False},
        }
        buf = io.StringIO()
        with (
            patch("scripts.stack.collect_diagnostics", return_value=fake_report),
            redirect_stdout(buf),
        ):
            rc = plantpulse.main(["doctor", "--json", "--strict"], repo_root=REPO_ROOT)
        self.assertEqual(rc, 1)
        parsed = json.loads(buf.getvalue())
        self.assertFalse(parsed["ready_modes"]["docker"])


class TestInteractiveMenuAndOrchestration(unittest.TestCase):
    def test_interactive_menu_runs_when_no_args_and_exits_cleanly(self) -> None:
        choices = iter(["99", "4", "0"])
        with (
            patch("plantpulse.collect_diagnostics", return_value={"config": {"env_exists": True}, "ready_modes": {"docker": False, "local_dev": True}}),
            patch("plantpulse.find_open_url", return_value=(None, "none")),
            patch("plantpulse.cmd_doctor", return_value=0) as mock_doctor,
            patch("builtins.input", side_effect=lambda _prompt="": next(choices)),
        ):
            rc = plantpulse.main([], repo_root=REPO_ROOT)
        self.assertEqual(rc, 0)
        mock_doctor.assert_called_once_with(REPO_ROOT)

    def test_up_and_down_invoke_docker_compose_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_temp_repo(tmp)
            with (
                patch("scripts.stack.find_compose_command", return_value=["docker", "compose"]),
                patch("scripts.stack._run_step", return_value=0) as mock_step,
            ):
                rc_up = plantpulse.main(["up", "--no-wait"], repo_root=root)
                rc_down = plantpulse.main(["down", "--volumes"], repo_root=root)

            self.assertEqual(rc_up, 0)
            self.assertEqual(rc_down, 0)
            self.assertEqual(mock_step.call_args_list[0].args[0], ["docker", "compose", "up", "-d", "--build"])
            self.assertEqual(mock_step.call_args_list[1].args[0], ["docker", "compose", "down", "-v"])

    def test_seed_uses_local_module_when_docker_not_running(self) -> None:
        with (
            patch("scripts.stack.find_compose_command", return_value=None),
            patch("scripts.stack._run_step", return_value=0) as mock_step,
        ):
            rc = plantpulse.main(["seed", "--minutes", "5"], repo_root=REPO_ROOT)
        self.assertEqual(rc, 0)
        cmd = mock_step.call_args.args[0]
        self.assertIn("backend.scripts.seed_data", cmd)
        self.assertIn("5", cmd)

    def test_test_command_dispatches_python_and_frontend(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_temp_repo(tmp)
            (root / "frontend" / "node_modules").mkdir(parents=True)
            with (
                patch("scripts.stack.find_npm_command", return_value="npm"),
                patch("scripts.stack._run_step", return_value=0) as mock_step,
            ):
                rc = plantpulse.main(["test", "--target", "all"], repo_root=root)
        self.assertEqual(rc, 0)
        calls = [call.args[0] for call in mock_step.call_args_list]
        self.assertEqual(calls[0], [sys.executable, "-m", "pytest"])
        self.assertEqual(calls[1], ["npm", "run", "build"])

    def test_test_command_when_frontend_deps_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_temp_repo(tmp)
            with (
                patch("scripts.stack.find_npm_command", return_value="npm"),
                patch("scripts.stack._run_step", return_value=0) as mock_step,
            ):
                rc_all = plantpulse.main(["test", "--target", "all"], repo_root=root)
                rc_fe = plantpulse.main(["test", "--target", "frontend"], repo_root=root)

        self.assertEqual(rc_all, 0)
        self.assertEqual(rc_fe, 1)
        mock_step.assert_called_once_with([sys.executable, "-m", "pytest"], cwd=root)

    def test_build_auto_handles_missing_toolchains_and_frontend_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = _make_temp_repo(tmp)
            with (
                patch("scripts.stack.find_compose_command", return_value=None),
                patch("scripts.stack.find_npm_command", return_value=None),
            ):
                rc_empty = plantpulse.main(["build", "--target", "auto"], repo_root=root)
            self.assertEqual(rc_empty, 1)

            (root / "frontend" / "node_modules").mkdir(parents=True)
            with (
                patch("scripts.stack.find_compose_command", return_value=None),
                patch("scripts.stack.find_npm_command", return_value="npm"),
                patch("scripts.stack._run_step", return_value=0) as mock_step,
            ):
                rc_fe = plantpulse.main(["build", "--target", "auto"], repo_root=root)
            self.assertEqual(rc_fe, 0)
            mock_step.assert_called_once_with(["npm", "run", "build"], cwd=root / "frontend")

    def test_export_csv_dispatches_backend_script(self) -> None:
        with patch("scripts.stack._run_step", return_value=0) as mock_step:
            rc = plantpulse.main(
                ["export-csv", "--node", "line-2/motor-1", "--fault", "bearing_wear", "--output", "out.csv"],
                repo_root=REPO_ROOT,
            )
        self.assertEqual(rc, 0)
        cmd = mock_step.call_args.args[0]
        self.assertIn("backend.scripts.export_sample_csv", cmd)
        self.assertIn("line-2/motor-1", cmd)
        self.assertIn("bearing_wear", cmd)
        self.assertIn("out.csv", cmd)


if __name__ == "__main__":
    unittest.main()
