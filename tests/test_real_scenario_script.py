from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_real_code_review.py"
sys.path.insert(0, str(ROOT / "scripts"))
import run_real_code_review as runner  # noqa: E402


class RealScenarioScriptTests(unittest.TestCase):
    def test_script_exists_and_is_executable(self) -> None:
        self.assertTrue(SCRIPT.exists())
        self.assertTrue(os.access(SCRIPT, os.X_OK))

    def test_script_runs_with_mock_provider_against_current_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            output = Path(tmp) / "output"
            repo.mkdir()

            subprocess.run(["git", "init"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)
            (repo / "example.txt").write_text("first\n", encoding="utf-8")
            subprocess.run(["git", "add", "example.txt"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "Initial"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            (repo / "example.txt").write_text("first\nsecond\n", encoding="utf-8")
            subprocess.run(["git", "add", "example.txt"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "Update"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            env = os.environ.copy()
            env["PROVIDER"] = "mock"
            env["DELIBRA_OUTPUT_DIR"] = str(output)
            env["DELIBRA_GIT_ROOT"] = str(repo)
            env["DELIBRA_BIN"] = f'"{sys.executable}" -m delibra'
            env["PYTHONPATH"] = str(ROOT / "src")
            result = subprocess.run(
                [sys.executable, str(SCRIPT)],
                cwd=ROOT,
                env=env,
                check=False,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("waiting for delibra run", result.stdout)
            self.assertIn("Delibra real code review scenario complete.", result.stdout)
            self.assertTrue((output / "input.patch").exists())
            self.assertTrue((output / "run.json").exists())
            self.assertTrue((output / "trace.json").exists())
            self.assertTrue((output / "inspect.txt").exists())
            self.assertTrue((output / "final_synthesis.txt").exists())
            self.assertIn(
                "mock response for step final role synthesizer",
                (output / "final_synthesis.txt").read_text(encoding="utf-8"),
            )
            patch_stat = (output / "input.patch").stat()
            if os.name == "posix":
                self.assertEqual(patch_stat.st_mode & 0o777, 0o600)
            else:
                # Windows has no POSIX mode bits; effective permissions depend
                # on the location and the applicable ACLs. Only the produced
                # content is asserted here.
                self.assertGreater(patch_stat.st_size, 0)

    def test_script_rejects_invalid_explicit_range(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            output = Path(tmp) / "output"
            repo.mkdir()

            subprocess.run(["git", "init"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)
            (repo / "example.txt").write_text("first\n", encoding="utf-8")
            subprocess.run(["git", "add", "example.txt"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "Initial"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            env = os.environ.copy()
            env["PROVIDER"] = "mock"
            env["DELIBRA_OUTPUT_DIR"] = str(output)
            env["DELIBRA_GIT_ROOT"] = str(repo)
            env["DELIBRA_BIN"] = f'"{sys.executable}" -m delibra'
            env["PYTHONPATH"] = str(ROOT / "src")

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "not-a-real-ref..also-not-real"],
                cwd=ROOT,
                env=env,
                check=False,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid git range", result.stderr)

    def test_script_rejects_empty_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            output = Path(tmp) / "output"
            repo.mkdir()

            subprocess.run(["git", "init"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)
            (repo / "example.txt").write_text("first\n", encoding="utf-8")
            subprocess.run(["git", "add", "example.txt"], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-m", "Initial"], cwd=repo, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            env = os.environ.copy()
            env["PROVIDER"] = "mock"
            env["DELIBRA_OUTPUT_DIR"] = str(output)
            env["DELIBRA_GIT_ROOT"] = str(repo)
            env["DELIBRA_BIN"] = f'"{sys.executable}" -m delibra'
            env["PYTHONPATH"] = str(ROOT / "src")

            result = subprocess.run(
                [sys.executable, str(SCRIPT)],
                cwd=ROOT,
                env=env,
                check=False,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No diff found. Nothing to review.", result.stderr)

    def test_openai_provider_requires_environment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env["PROVIDER"] = "openai"
            env["DELIBRA_OUTPUT_DIR"] = str(Path(tmp) / "output")
            env.pop("OPENAI_API_KEY", None)
            env.pop("OPENAI_MODEL", None)

            result = subprocess.run(
                [sys.executable, str(SCRIPT)],
                cwd=ROOT,
                env=env,
                check=False,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("OPENAI_API_KEY is required", result.stderr)


class RunnerInternalsTests(unittest.TestCase):
    def test_delibra_bin_with_quoted_spaces(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"DELIBRA_BIN": '"C:\\Program Files\\Python313\\python.exe" -m delibra'},
        ):
            self.assertEqual(
                runner._delibra_command(),
                ["C:\\Program Files\\Python313\\python.exe", "-m", "delibra"],
            )

    def test_delibra_bin_without_quotes_splits_on_spaces(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"DELIBRA_BIN": "C:\\Program Files\\Python313\\python.exe -m delibra"},
        ):
            self.assertEqual(
                runner._delibra_command(),
                ["C:\\Program", "Files\\Python313\\python.exe", "-m", "delibra"],
            )

    def test_relative_paths_resolve_from_repository_root(self) -> None:
        self.assertEqual(runner._from_root("out"), runner.ROOT / "out")
        absolute = Path(tempfile.gettempdir()) / "out"
        self.assertEqual(runner._from_root(str(absolute)), absolute)

    def test_inspect_failure_fails_scenario(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            output.mkdir()

            def fake_run(command, **kwargs):
                if "inspect" in command:
                    return subprocess.CompletedProcess(command, 3, stdout="", stderr="boom")
                if "rev-parse" in command:
                    return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
                return subprocess.CompletedProcess(
                    command, 0, stdout=b"diff --git a b\n", stderr=b""
                )

            env = {
                "PROVIDER": "mock",
                "DELIBRA_OUTPUT_DIR": str(output),
                "DELIBRA_GIT_ROOT": tmp,
            }
            with mock.patch.dict(os.environ, env), mock.patch.object(
                runner, "_run_with_heartbeat"
            ), mock.patch.object(runner, "_extract_final_synthesis"), mock.patch.object(
                runner.subprocess, "run", side_effect=fake_run
            ):
                with self.assertRaises(SystemExit) as raised:
                    runner.main([])
            self.assertEqual(raised.exception.code, 3)

    def test_automatic_diff_failure_does_not_continue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def fake_run(command, **kwargs):
                if "rev-parse" in command:
                    return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
                return subprocess.CompletedProcess(command, 2, stdout=b"", stderr=b"")

            with mock.patch.object(runner.subprocess, "run", side_effect=fake_run):
                with self.assertRaises(SystemExit) as raised:
                    runner._select_diff(Path(tmp), Path(tmp), "")
            self.assertEqual(raised.exception.code, 2)

    def test_heartbeat_preserves_child_exit_code(self) -> None:
        class FakeChild:
            def poll(self) -> int:
                return 7

            def wait(self, timeout: float | None = None) -> int:
                return 7

        with mock.patch.object(runner.subprocess, "Popen", return_value=FakeChild()):
            with self.assertRaises(SystemExit) as raised:
                runner._run_with_heartbeat("fake", ["fake"], 0.01, {})
        self.assertEqual(raised.exception.code, 7)

    class BoundedChild:
        def __init__(self, always_times_out: bool = False) -> None:
            self.terminated = False
            self.killed = False
            self.waits: list[float | None] = []
            self.always_times_out = always_times_out

        def poll(self) -> None:
            return None

        def terminate(self) -> None:
            self.terminated = True

        def kill(self) -> None:
            self.killed = True

        def wait(self, timeout: float | None = None) -> int:
            self.waits.append(timeout)
            if self.always_times_out or len(self.waits) == 1:
                raise subprocess.TimeoutExpired("fake", timeout)
            return 0

    def test_stop_child_is_bounded(self) -> None:
        child = self.BoundedChild()
        self.assertTrue(runner._stop_child(child))  # type: ignore[arg-type]
        self.assertTrue(child.terminated)
        self.assertTrue(child.killed)
        self.assertEqual(len(child.waits), 2)
        self.assertTrue(all(timeout is not None for timeout in child.waits))

    def test_stop_child_reports_unconfirmed_termination(self) -> None:
        child = self.BoundedChild(always_times_out=True)
        self.assertFalse(runner._stop_child(child))  # type: ignore[arg-type]
        self.assertTrue(child.killed)
        self.assertEqual(len(child.waits), 2)
        self.assertTrue(all(timeout is not None for timeout in child.waits))

    def test_unconfirmed_termination_is_reported_on_interrupt(self) -> None:
        class InterruptingChild:
            def poll(self) -> int:
                raise KeyboardInterrupt

            def wait(self, timeout: float | None = None) -> int:
                return 0

        buffer = io.StringIO()
        with mock.patch.object(
            runner.subprocess, "Popen", return_value=InterruptingChild()
        ), mock.patch.object(runner, "_stop_child", return_value=False), mock.patch(
            "sys.stderr", buffer
        ):
            with self.assertRaises(KeyboardInterrupt):
                runner._run_with_heartbeat("fake", ["fake"], 0.01, {})
        self.assertIn("child termination could not be confirmed", buffer.getvalue())

    def test_children_run_from_repository_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            output.mkdir()
            popen_calls: list[dict] = []
            inspect_calls: list[dict] = []

            class FakeChild:
                def poll(self) -> int:
                    return 0

                def wait(self, timeout: float | None = None) -> int:
                    return 0

            def fake_popen(command, **kwargs):
                popen_calls.append(kwargs)
                return FakeChild()

            def fake_run(command, **kwargs):
                if "inspect" in command:
                    inspect_calls.append(kwargs)
                    return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")
                if "rev-parse" in command:
                    return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
                return subprocess.CompletedProcess(
                    command, 0, stdout=b"diff --git a b\n", stderr=b""
                )

            (output / "final_synthesis.txt").write_text("synthesis\n", encoding="utf-8")
            env = {
                "PROVIDER": "mock",
                "DELIBRA_OUTPUT_DIR": str(output),
                "DELIBRA_GIT_ROOT": tmp,
            }
            with mock.patch.dict(os.environ, env), mock.patch.object(
                runner.subprocess, "Popen", side_effect=fake_popen
            ), mock.patch.object(
                runner.subprocess, "run", side_effect=fake_run
            ), mock.patch.object(
                runner, "_extract_final_synthesis"
            ):
                self.assertEqual(runner.main([]), 0)
            self.assertEqual(popen_calls[0]["cwd"], runner.ROOT)
            self.assertEqual(inspect_calls[0]["cwd"], runner.ROOT)


if __name__ == "__main__":
    unittest.main()
