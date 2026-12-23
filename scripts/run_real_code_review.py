#!/usr/bin/env python3
"""Run the code_review preset against a real Git diff.

Portable replacement for the former Bash script. It is a repository developer
workflow, not a stable package interface.

Environment:
    PROVIDER                        mock (default) or openai
    DELIBRA_OUTPUT_DIR              output directory (default: a new temp dir)
    DELIBRA_GIT_ROOT                repository used to select the diff
    DELIBRA_BIN                     command used to run Delibra
                                    (default: "<python> -m delibra"); arguments
                                    containing spaces must be quoted, as with
                                    the former Bash runner
    DELIBRA_PROGRESS_INTERVAL_SECONDS  heartbeat interval (default: 2)
    OPENAI_API_KEY, OPENAI_MODEL    required with PROVIDER=openai

Relative DELIBRA_OUTPUT_DIR and DELIBRA_GIT_ROOT values resolve against the
repository root, preserving the historical Bash contract (`cd "$ROOT"`).
On interruption the runner attempts to stop the direct child with bounded
waits and reports when its termination cannot be confirmed; it does not claim
to cancel any remote provider request or to stop descendants.
"""

from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHILD_STOP_TIMEOUT_SECONDS = 10.0


def _from_root(value: str) -> Path:
    """Resolve a relative value against the repository root, like the Bash runner did."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def _handle_sigterm(signum: int, frame: object) -> None:
    raise KeyboardInterrupt


def _install_sigterm_handler() -> None:
    if os.name == "posix":
        signal.signal(signal.SIGTERM, _handle_sigterm)


def _stop_child(
    child: subprocess.Popen[bytes], timeout: float = CHILD_STOP_TIMEOUT_SECONDS
) -> bool:
    """Terminate the direct child with bounded waits.

    Returns True when termination is confirmed, False when it could not be
    confirmed after kill(). Descendants are not guaranteed to stop, and no
    remote provider request is cancelled.
    """
    if child.poll() is not None:
        return True
    child.terminate()
    try:
        child.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        child.kill()
        try:
            child.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            return False


def _delibra_command() -> list[str]:
    raw = os.environ.get("DELIBRA_BIN", "")
    if raw == "":
        return [sys.executable, "-m", "delibra"]
    parts = shlex.split(raw, posix=False)
    return [
        part[1:-1] if len(part) > 1 and part[0] == part[-1] and part[0] in "\"'" else part
        for part in parts
    ]


def _git_diff(git_root: Path, output_dir: Path, label: str, selector: list[str]) -> None:
    result = subprocess.run(
        ["git", "-C", str(git_root), "diff", "--no-ext-diff", "--no-textconv", *selector],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if result.returncode != 0:
        print(
            f"run_real_code_review: git diff failed for {label} "
            f"(exit {result.returncode})",
            file=sys.stderr,
        )
        raise SystemExit(result.returncode if result.returncode > 0 else 1)
    (output_dir / "input.patch").write_bytes(result.stdout)


def _select_diff(git_root: Path, output_dir: Path, explicit_range: str) -> str:
    patch = output_dir / "input.patch"
    if explicit_range:
        label = explicit_range
        print(f"run_real_code_review: selecting diff range {label}")
        result = subprocess.run(
            ["git", "-C", str(git_root), "diff", "--no-ext-diff", "--no-textconv", explicit_range],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            raise SystemExit(f"run_real_code_review: invalid git range: {label}")
        patch.write_bytes(result.stdout)
    elif (
        subprocess.run(
            ["git", "-C", str(git_root), "rev-parse", "--verify", "HEAD~1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode
        == 0
    ):
        label = "HEAD~1..HEAD"
        print(f"run_real_code_review: selecting default diff range {label}")
        _git_diff(git_root, output_dir, label, [label])
    else:
        label = "working tree"
        print("run_real_code_review: selecting working tree diff")
        _git_diff(git_root, output_dir, label, [])
    if patch.stat().st_size == 0:
        print(
            f"run_real_code_review: No diff found. Nothing to review. ({label})",
            file=sys.stderr,
        )
        print(
            "run_real_code_review: pass a non-empty git range, create a commit, "
            "or add tracked working tree changes",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return label


def _run_with_heartbeat(
    label: str, command: list[str], interval: float, env: dict[str, str]
) -> None:
    print(f"run_real_code_review: waiting for {label}", end="", flush=True)
    child = subprocess.Popen(command, env=env, cwd=ROOT)
    try:
        while child.poll() is None:
            time.sleep(interval)
            if child.poll() is None:
                print(".", end="", flush=True)
    except KeyboardInterrupt:
        if not _stop_child(child):
            print(
                "run_real_code_review: child termination could not be confirmed",
                file=sys.stderr,
            )
        raise
    status = child.wait()
    print()
    if status != 0:
        print(f"run_real_code_review: {label} failed", file=sys.stderr)
        raise SystemExit(status)


def _extract_final_synthesis(run_path: Path, output_path: Path) -> None:
    run = json.loads(run_path.read_text(encoding="utf-8"))
    final_artifact = None
    for artifact in run.get("artifacts", []):
        if artifact.get("output") == "final_synthesis":
            final_artifact = artifact
    if final_artifact is None:
        raise SystemExit("run_real_code_review: final_synthesis artifact not found")
    payload = final_artifact.get("payload", {})
    content = payload.get("content")
    if not isinstance(content, str) or not content:
        content = json.dumps(payload, indent=2, sort_keys=True)
    with output_path.open("w", encoding="utf-8") as stream:
        stream.write(content)
        if not content.endswith("\n"):
            stream.write("\n")


def main(argv: list[str] | None = None) -> int:
    args = [] if argv is None else argv
    if len(args) > 1:
        print(
            "run_real_code_review: expected zero or one git range argument",
            file=sys.stderr,
        )
        return 1
    if os.name != "nt":
        os.umask(0o077)
    _install_sigterm_handler()

    provider = os.environ.get("PROVIDER", "mock")
    configured_output = os.environ.get("DELIBRA_OUTPUT_DIR")
    output_dir = (
        _from_root(configured_output)
        if configured_output
        else Path(tempfile.mkdtemp(prefix="delibra-code-review."))
    )
    configured_git_root = os.environ.get("DELIBRA_GIT_ROOT")
    git_root = _from_root(configured_git_root) if configured_git_root else ROOT
    explicit_range = args[0] if args else ""
    interval = float(os.environ.get("DELIBRA_PROGRESS_INTERVAL_SECONDS", "2"))
    delibra_command = _delibra_command()

    if provider not in {"mock", "openai"}:
        print(f"run_real_code_review: unsupported PROVIDER: {provider}", file=sys.stderr)
        return 1
    if provider == "openai":
        if not os.environ.get("OPENAI_API_KEY"):
            print(
                "run_real_code_review: OPENAI_API_KEY is required when PROVIDER=openai",
                file=sys.stderr,
            )
            return 1
        if not os.environ.get("OPENAI_MODEL"):
            print(
                "run_real_code_review: OPENAI_MODEL is required when PROVIDER=openai",
                file=sys.stderr,
            )
            return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"run_real_code_review: provider={provider}")
    if provider == "openai":
        print(f"run_real_code_review: openai_model={os.environ['OPENAI_MODEL']}")
        print(
            "run_real_code_review: openai_timeout_seconds="
            f"{os.environ.get('OPENAI_TIMEOUT_SECONDS', '120')}"
        )
        print(
            "run_real_code_review: openai_max_output_tokens="
            f"{os.environ.get('OPENAI_MAX_OUTPUT_TOKENS', '800')}"
        )
        if os.environ.get("DELIBRA_DEBUG_PROVIDER") == "1":
            print("run_real_code_review: provider debug enabled")
    print(f"run_real_code_review: output_dir={output_dir}")
    print(f"run_real_code_review: git_root={git_root}")
    print(f"run_real_code_review: progress_interval_seconds={interval:g}")

    diff_label = _select_diff(git_root, output_dir, explicit_range)
    patch = output_dir / "input.patch"
    print(f"run_real_code_review: captured {len(patch.read_text(encoding='utf-8', errors='replace').splitlines())} diff lines")
    print("run_real_code_review: starting delibra run")

    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    _run_with_heartbeat(
        "delibra run",
        delibra_command
        + [
            "run",
            "--protocol",
            str(ROOT / "presets" / "code_review.yaml"),
            "--provider",
            provider,
            "--input-text",
            patch.read_text(encoding="utf-8"),
            "--run-output",
            str(output_dir / "run.json"),
            "--trace-output",
            str(output_dir / "trace.json"),
        ],
        interval,
        env,
    )
    print("run_real_code_review: delibra run completed")

    print("run_real_code_review: extracting final synthesis")
    _extract_final_synthesis(output_dir / "run.json", output_dir / "final_synthesis.txt")

    print("run_real_code_review: inspecting durable outputs")
    inspect = subprocess.run(
        delibra_command
        + [
            "inspect",
            "--run",
            str(output_dir / "run.json"),
            "--trace",
            str(output_dir / "trace.json"),
        ],
        env=env,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    (output_dir / "inspect.txt").write_text(inspect.stdout, encoding="utf-8")
    if inspect.returncode != 0:
        print("run_real_code_review: inspect failed", file=sys.stderr)
        if inspect.stderr:
            print(inspect.stderr, file=sys.stderr)
        raise SystemExit(inspect.returncode if inspect.returncode > 0 else 1)
    print("run_real_code_review: inspect completed")
    print(inspect.stdout)

    print()
    print("Final synthesis preview:")
    lines = (output_dir / "final_synthesis.txt").read_text(encoding="utf-8").splitlines()
    print("\n".join(lines[:80]))

    print()
    print("Delibra real code review scenario complete.")
    print(f"Provider: {provider}")
    print(f"Diff: {diff_label}")
    print(f"Output directory: {output_dir}")
    print()
    print("Generated files:")
    for name in ("input.patch", "run.json", "trace.json", "inspect.txt", "final_synthesis.txt"):
        print(f"  {output_dir / name}")
    print()
    print("Next steps:")
    print("  Read final_synthesis.txt for the review text.")
    print("  Review inspect.txt for the artifact summary.")
    print("  Open run.json for durable artifacts.")
    if provider == "openai":
        print(
            "  OpenAI mode sent the selected diff to the configured provider and may incur API cost."
        )
    if provider == "mock":
        print(
            "  Mock output validates the scenario mechanics; use PROVIDER=openai for a real model review."
        )
    print("  Treat generated outputs as sensitive; do not commit or share them blindly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
