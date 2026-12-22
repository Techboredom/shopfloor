"""Task discovery, isolated temp workspaces, command execution, and grading."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


TASKS_ROOT = Path(__file__).resolve().parent.parent / "tasks"

DIFFICULTY_WEIGHTS: dict[str, int] = {
    "easy": 1,
    "medium": 2,
    "hard": 3,
}


def difficulty_weight(difficulty: str) -> int:
    return DIFFICULTY_WEIGHTS.get(str(difficulty).lower(), 1)


def parse_subtests(language: str, output: str, passed: bool) -> tuple[int, int]:
    """Parse (subtests_passed, subtests_total) from a grading command's output.

    Returns (0, 0) when compilation/import failed before tests could execute.
    """
    text = output or ""
    if language == "cpp":
        m = re.search(r"SUBTESTS:\s*(\d+)/(\d+)\s+passed", text)
        if m:
            return int(m.group(1)), int(m.group(2))
        return (1, 1) if passed else (0, 0)

    if language == "python":
        if "unittest.loader._FailedTest" in text or "Failed to import test module" in text:
            return (0, 0)
        m_ran = re.search(r"Ran\s+(\d+)\s+test", text)
        if not m_ran:
            return (1, 1) if passed else (0, 0)
        total = int(m_ran.group(1))
        if passed:
            return total, total
        fails = 0
        m_f = re.search(r"failures=(\d+)", text)
        m_e = re.search(r"errors=(\d+)", text)
        if m_f:
            fails += int(m_f.group(1))
        if m_e:
            fails += int(m_e.group(1))
        return max(0, total - fails), total

    if language == "typescript":
        m_tot = re.search(r"(?:^|\s)tests\s+(\d+)\b", text)
        m_pass = re.search(r"(?:^|\s)pass\s+(\d+)\b", text)
        if m_tot and m_pass:
            total = int(m_tot.group(1))
            ok = int(m_pass.group(1))
            # If a syntax/import error prevented test registration, total is 0 or 1 failed file
            if total == 0:
                return (0, 0)
            if ok == 0 and ("SyntaxError" in text or "ERR_INVALID_TYPESCRIPT_SYNTAX" in text or "Cannot find" in text):
                return (0, 0)
            return ok, total
        return (1, 1) if passed else (0, 0)

    if language == "rust":
        m = re.search(r"test result:\s*(?:ok|FAILED)\.\s*(\d+)\s+passed;\s*(\d+)\s+failed;", text)
        if m:
            ok = int(m.group(1))
            fail = int(m.group(2))
            return ok, ok + fail
        return (1, 1) if passed else (0, 0)

    return (1, 1) if passed else (0, 0)


def _looks_like_compile_error(language: str, output: str) -> bool:
    if not output:
        return False
    if language == "python":
        return (
            "unittest.loader._FailedTest" in output
            or "Failed to import test module" in output
            or "SyntaxError:" in output
            or "IndentationError:" in output
        )
    if language == "cpp":
        return "SUBTESTS:" not in output and (
            "error:" in output or "undefined reference" in output
        )
    if language == "typescript":
        return (
            "SyntaxError" in output
            or "ERR_INVALID_TYPESCRIPT_SYNTAX" in output
            or "ERR_MODULE_NOT_FOUND" in output
            or "does not provide an export named" in output
        )
    if language == "rust":
        return (
            "test result:" not in output
            and ("error[E" in output or "error: aborting due to" in output or "error:" in output)
        )
    return False


def classify_failure_mode(
    rec: dict[str, Any],
    *,
    run_max_tokens: int | None = None,
    run_max_turns: int | None = None,
) -> str:
    """Classify a task result into a standardized failure_mode string."""
    if rec.get("passed"):
        return "passed"
    err = str(rec.get("error") or "")
    out = str(rec.get("grade_output") or "")
    lang = str(rec.get("language") or "")
    mode = str(rec.get("mode") or "")
    finish_reason = str(rec.get("finish_reason") or "")

    if err and ("TimeoutError" in err or "timed out" in err.lower()):
        return "timeout"
    if err and "No file code blocks" not in err:
        return "api_error"
    if finish_reason == "length":
        return "truncated"
    if (
        mode == "oneshot"
        and run_max_tokens
        and int(rec.get("completion_tokens") or 0) >= int(run_max_tokens)
    ):
        return "truncated"
    if "No file code blocks" in err:
        return "extract_error"
    if int(rec.get("grade_returncode") or 0) == 124 or "[timed out]" in out:
        return "timeout"
    if _looks_like_compile_error(lang, out):
        return "compile_error"
    if (
        mode == "agent"
        and not rec.get("finished_normally", True)
        and run_max_turns
        and int(rec.get("turns") or 0) >= int(run_max_turns)
    ):
        return "max_turns"
    if rec.get("public_passed") is False:
        return "public_fail"
    return "hidden_fail"


@dataclass
class Task:
    id: str
    title: str
    language: str
    source_repo: str
    difficulty: str
    category: str
    prompt: str
    target_files: list[str]
    public_test_cmd: str
    grade_cmd: str
    timeout_sec: int
    docker_image: str | None
    task_dir: Path

    @property
    def starter_dir(self) -> Path:
        return self.task_dir / "starter"

    @property
    def grade_dir(self) -> Path:
        return self.task_dir / "grade"

    @property
    def reference_dir(self) -> Path:
        return self.task_dir / "reference"


@dataclass
class ExecResult:
    returncode: int
    stdout: str
    stderr: str
    elapsed_sec: float
    timed_out: bool = False

    @property
    def passed(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def combined_output(self, max_chars: int = 8000) -> str:
        parts = []
        if self.stdout.strip():
            parts.append(self.stdout.strip())
        if self.stderr.strip():
            parts.append("[stderr]\n" + self.stderr.strip())
        if self.timed_out:
            parts.append("[timed out]")
        text = "\n".join(parts)
        if len(text) > max_chars:
            half = max_chars // 2
            text = text[:half] + "\n... [output truncated] ...\n" + text[-half:]
        return text


def load_tasks(
    tasks_root: Path = TASKS_ROOT,
    languages: list[str] | None = None,
    task_ids: list[str] | None = None,
) -> list[Task]:
    tasks: list[Task] = []
    for meta_path in sorted(tasks_root.glob("*/task.json")):
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        task = Task(
            id=data["id"],
            title=data["title"],
            language=data["language"],
            source_repo=data["source_repo"],
            difficulty=data["difficulty"],
            category=data["category"],
            prompt=data["prompt"],
            target_files=list(data["target_files"]),
            public_test_cmd=data["public_test_cmd"],
            grade_cmd=data["grade_cmd"],
            timeout_sec=int(data.get("timeout_sec", 60)),
            docker_image=data.get("docker_image"),
            task_dir=meta_path.parent,
        )
        if languages and task.language not in languages:
            continue
        if task_ids and task.id not in task_ids:
            continue
        tasks.append(task)
    return tasks


def copy_tree_overlay(src: Path, dst: Path) -> None:
    """Copy all files from src into dst, overwriting existing files."""
    if not src.exists():
        return
    for root, _dirs, files in os.walk(src):
        rel_root = Path(root).relative_to(src)
        target_dir = dst / rel_root
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in files:
            shutil.copy2(Path(root) / name, target_dir / name)


def prepare_workspace(task: Task) -> Path:
    """Create a fresh isolated temp directory initialized from task.starter_dir."""
    workdir = Path(tempfile.mkdtemp(prefix=f"shopfloor_{task.id}_"))
    copy_tree_overlay(task.starter_dir, workdir)
    return workdir


def run_in_workspace(
    task: Task,
    workdir: Path,
    command: str,
    timeout_sec: int | None = None,
) -> ExecResult:
    """Run a shell command in workdir (natively or inside task.docker_image)."""
    timeout = timeout_sec or task.timeout_sec
    if task.docker_image:
        uid = os.getuid()
        gid = os.getgid()
        argv = [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--user",
            f"{uid}:{gid}",
            "-v",
            f"{workdir}:/work",
            "-w",
            "/work",
            task.docker_image,
            "sh",
            "-c",
            command,
        ]
        cwd = None
    else:
        argv = ["bash", "-c", command]
        cwd = str(workdir)

    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        return ExecResult(
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            elapsed_sec=time.monotonic() - t0,
            timed_out=False,
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return ExecResult(
            returncode=124,
            stdout=out,
            stderr=err,
            elapsed_sec=time.monotonic() - t0,
            timed_out=True,
        )


def grade_workspace(task: Task, workdir: Path) -> ExecResult:
    """Overlay hidden grading tests into a copy of workdir and run grade_cmd."""
    grade_dir = Path(tempfile.mkdtemp(prefix=f"shopfloor_grade_{task.id}_"))
    try:
        copy_tree_overlay(workdir, grade_dir)
        copy_tree_overlay(task.grade_dir, grade_dir)
        return run_in_workspace(task, grade_dir, task.grade_cmd)
    finally:
        shutil.rmtree(grade_dir, ignore_errors=True)


def validate_task(task: Task) -> dict[str, Any]:
    """Verify starter fails grading tests and reference solution passes."""
    starter_ws = prepare_workspace(task)
    ref_ws = prepare_workspace(task)
    try:
        starter_res = grade_workspace(task, starter_ws)
        copy_tree_overlay(task.reference_dir, ref_ws)
        ref_public = run_in_workspace(task, ref_ws, task.public_test_cmd)
        ref_grade = grade_workspace(task, ref_ws)
        ok = (not starter_res.passed) and ref_public.passed and ref_grade.passed
        return {
            "task_id": task.id,
            "ok": ok,
            "starter_failed": not starter_res.passed,
            "ref_public_passed": ref_public.passed,
            "ref_grade_passed": ref_grade.passed,
            "starter_output": starter_res.combined_output(1200) if starter_res.passed else "",
            "ref_public_output": "" if ref_public.passed else ref_public.combined_output(1500),
            "ref_grade_output": "" if ref_grade.passed else ref_grade.combined_output(1500),
            "grade_elapsed_sec": round(ref_grade.elapsed_sec, 3),
        }
    finally:
        shutil.rmtree(starter_ws, ignore_errors=True)
        shutil.rmtree(ref_ws, ignore_errors=True)
