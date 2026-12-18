#!/usr/bin/env python3
"""Static inventory + oracle-verifier triage for SkillsBench tasks.

This is the pre-screening step for building a clean task-level benchmark. It
does not call any model. For every task directory it records:

- static features (category, timeouts, skill count/size, media inputs, files,
  solution env names that are absent from the current environment), and
- optionally runs ``benchflow run <task> --agent oracle --backend docker`` in
  the local Docker runtime, recording whether the reference solution passes the
  task verifier, fails, errors before verification, or times out.

The output JSON is written incrementally so a long run is resumable. Task
Docker images created by each oracle trial are removed after the trial to bound
disk use; base images and other containers are left alone.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import time
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}
PDF_EXTS = {".pdf"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".m4v"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"}


def _load_toml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))


def _files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted(p for p in root.rglob("*") if p.is_file())


def static_features(task_dir: Path, environ: dict[str, str]) -> dict[str, Any]:
    task_toml = _load_toml(task_dir / "task.toml")
    metadata = task_toml.get("metadata", {})
    env_cfg = task_toml.get("environment", {})
    agent_cfg = task_toml.get("agent", {})
    verifier_cfg = task_toml.get("verifier", {})
    solution_cfg = task_toml.get("solution", {})
    instruction_path = task_dir / "instruction.md"
    instruction = (
        instruction_path.read_text(encoding="utf-8", errors="replace")
        if instruction_path.is_file()
        else ""
    )
    env_dir = task_dir / "environment"
    env_files = _files(env_dir)
    ext_counts = Counter(p.suffix.lower() for p in env_files if p.suffix)
    media = {
        "images": sorted(str(p.relative_to(env_dir)) for p in env_files if p.suffix.lower() in IMAGE_EXTS),
        "pdf": sorted(str(p.relative_to(env_dir)) for p in env_files if p.suffix.lower() in PDF_EXTS),
        "videos": sorted(str(p.relative_to(env_dir)) for p in env_files if p.suffix.lower() in VIDEO_EXTS),
        "audio": sorted(str(p.relative_to(env_dir)) for p in env_files if p.suffix.lower() in AUDIO_EXTS),
    }
    mentioned = {
        "images": sorted({ext for ext in IMAGE_EXTS if ext[1:] in instruction.lower()}),
        "pdf": sorted({ext for ext in PDF_EXTS if ext[1:] in instruction.lower()}),
    }

    skills: list[dict[str, Any]] = []
    skills_dir = task_dir / "environment" / "skills"
    if skills_dir.is_dir():
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            skill_md = skill_dir / "SKILL.md"
            files = _files(skill_dir)
            text = skill_md.read_text(encoding="utf-8", errors="replace") if skill_md.is_file() else ""
            scripts = sorted(
                str(p.relative_to(skill_dir))
                for p in files
                if any(part in {"scripts", "references", "assets"} for part in p.parts)
            )
            skills.append({
                "name": skill_dir.name,
                "skill_md_bytes": skill_md.stat().st_size if skill_md.is_file() else 0,
                "skill_md_chars": len(text),
                "files": len(files),
                "total_bytes": sum(p.stat().st_size for p in files),
                "aux_files": scripts,
            })
    mentioned_skills = [
        s["name"]
        for s in skills
        if s["name"].lower() in instruction.lower()
    ]

    declared_env = sorted(
        key
        for section in (solution_cfg.get("env", {}), agent_cfg.get("env", {}))
        for key in section
    )
    missing_env = []
    seen = set()
    for key in declared_env:
        if key in seen:
            continue
        seen.add(key)
        if not environ.get(key):
            missing_env.append(key)

    test_files = _files(task_dir / "tests")
    solution_files = _files(task_dir / "solution")
    return {
        "task_id": task_dir.name,
        "path": str(task_dir),
        "category": metadata.get("category"),
        "difficulty": metadata.get("difficulty"),
        "author": metadata.get("author_name"),
        "tags": metadata.get("tags", []),
        "timeouts": {
            "agent_sec": agent_cfg.get("timeout_sec"),
            "verifier_sec": verifier_cfg.get("timeout_sec"),
            "build_sec": env_cfg.get("build_timeout_sec"),
        },
        "resources": {
            "cpus": env_cfg.get("cpus"),
            "memory_mb": env_cfg.get("memory_mb"),
            "gpus": env_cfg.get("gpus", 0),
            "allow_internet": env_cfg.get("allow_internet", True),
        },
        "instruction_chars": len(instruction),
        "instruction_mentions_skills": mentioned_skills,
        "skills": skills,
        "skill_count": len(skills),
        "skill_md_bytes_total": sum(s["skill_md_bytes"] for s in skills),
        "skill_total_bytes": sum(s["total_bytes"] for s in skills),
        "has_scripts_or_references": any(s["aux_files"] for s in skills),
        "env_files": len(env_files),
        "ext_counts": dict(sorted(ext_counts.items())),
        "media": media,
        "media_mentioned_in_instruction": mentioned,
        "has_media": any(media.values()),
        "has_dockerfile": (env_dir / "Dockerfile").is_file(),
        "solution_files": [str(p.relative_to(task_dir)) for p in solution_files],
        "has_oracle_solve": (task_dir / "solution" / "solve.sh").is_file(),
        "test_files": [str(p.relative_to(task_dir)) for p in test_files],
        "declared_env": declared_env,
        "missing_env": missing_env,
        "total_task_bytes": sum(p.stat().st_size for p in _files(task_dir)),
    }


def _oracle_timeout(task_toml: dict[str, Any]) -> int:
    agent = float(task_toml.get("agent", {}).get("timeout_sec", 900) or 900)
    verifier = float(task_toml.get("verifier", {}).get("timeout_sec", 600) or 600)
    build = float(task_toml.get("environment", {}).get("build_timeout_sec", 600) or 600)
    total = agent + min(verifier, 600) + min(build, 1200) + 300
    return int(min(4500, max(900, total)))


def _newest_result(job_dir: Path) -> Path | None:
    results = sorted(job_dir.glob("*/*/result.json"))
    return results[-1] if results else None


def _read_tail(path: Path, limit: int = 600) -> str:
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    return text[-limit:]


def _first_verifier_failure(trial_dir: Path) -> str:
    stdout = trial_dir / "verifier" / "test-stdout.txt"
    if not stdout.is_file():
        return ""
    lines = stdout.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in lines:
        text = line.strip()
        if not text:
            continue
        if any(
            token in text
            for token in ("FAILED", "AssertionError", "FileNotFoundError", "Error importing", "No solution")
        ):
            return text[:300]
    return "\n".join(lines[-3:])[:300]


async def _run_oracle_task(
    task_dir: Path,
    jobs_root: Path,
    logs_root: Path,
    semaphore: asyncio.Semaphore,
    env: dict[str, str],
    cleanup: bool,
) -> dict[str, Any]:
    task_name = task_dir.name
    task_logs = logs_root / task_name
    task_logs.mkdir(parents=True, exist_ok=True)
    job_dir = jobs_root / task_name
    job_dir.mkdir(parents=True, exist_ok=True)
    benchflow = shutil.which("benchflow") or "benchflow"
    task_toml = _load_toml(task_dir / "task.toml")
    timeout = _oracle_timeout(task_toml)
    cmd = [
        benchflow,
        "run",
        str(task_dir),
        "--agent",
        "oracle",
        "--backend",
        "docker",
        "--jobs-dir",
        str(job_dir),
        "--sandbox-user",
        "agent",
    ]
    skills_dir = task_dir / "environment" / "skills"
    if skills_dir.is_dir():
        cmd.extend(["--skills-dir", str(skills_dir)])
    async with semaphore:
        started = time.time()
        timed_out = False
        stdout_path = task_logs / "stdout.log"
        stderr_path = task_logs / "stderr.log"
        with stdout_path.open("wb") as stdout_f, stderr_path.open("wb") as stderr_f:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=stdout_f,
                stderr=stderr_f,
                env=env,
            )
            try:
                await asyncio.wait_for(proc.wait(), timeout=timeout)
            except TimeoutError:
                timed_out = True
                proc.kill()
                await proc.wait()
        elapsed = time.time() - started
        result_path = _newest_result(job_dir)
        trial_dir = result_path.parent if result_path is not None else None
        result: dict[str, Any] = {}
        if result_path is not None:
            try:
                result = json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                result = {}
        rewards = result.get("rewards")
        reward = rewards.get("reward") if isinstance(rewards, dict) else None
        error = result.get("error")
        verifier_error = result.get("verifier_error")
        if timed_out:
            status = "timeout"
        elif result_path is None:
            status = "no_result"
        elif error:
            status = "error"
        elif verifier_error:
            status = "verifier_error"
        elif reward == 1.0:
            status = "pass"
        else:
            status = "verifier_fail"
        detail = _first_verifier_failure(trial_dir) if trial_dir is not None else ""
        outcome: dict[str, Any] = {
            "status": status,
            "reward": reward,
            "error": (str(error)[:300] if error else None),
            "verifier_error": (str(verifier_error)[:300] if verifier_error else None),
            "verifier_failure": detail,
            "elapsed_sec": round(elapsed, 1),
            "returncode": proc.returncode,
            "timing": result.get("timing"),
            "result_path": str(result_path) if result_path is not None else None,
            "stdout_tail": _read_tail(stdout_path, 400),
            "stderr_tail": _read_tail(stderr_path, 400),
        }
        if cleanup:
            try:
                prefix = f"{task_name}__"
                listing = subprocess.run(
                    ["docker", "images", "--format", "{{.Repository}}"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                images = sorted({
                    line.strip()
                    for line in listing.stdout.splitlines()
                    if line.strip().startswith(prefix)
                })
                if images:
                    subprocess.run(
                        ["docker", "image", "rm", "-f", *images],
                        capture_output=True,
                        timeout=60,
                    )
                containers = subprocess.run(
                    ["docker", "ps", "-a", "--format", "{{.Names}}"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                stale = sorted({
                    line.strip()
                    for line in containers.stdout.splitlines()
                    if line.strip().startswith(prefix)
                })
                if stale:
                    subprocess.run(
                        ["docker", "rm", "-f", *stale],
                        capture_output=True,
                        timeout=60,
                    )
            except Exception as exc:  # noqa: BLE001 - cleanup is best effort
                outcome["cleanup_warning"] = str(exc)[:200]
        return outcome


async def _run_all(args: argparse.Namespace) -> None:
    tasks_dir = args.tasks_dir.expanduser().resolve()
    jobs_root = args.jobs_root.expanduser().resolve()
    logs_root = args.logs_root.expanduser().resolve() if args.logs_root else jobs_root / "logs"
    out_path = args.out.expanduser().resolve() if args.out else jobs_root / "triage.json"
    task_dirs = sorted(p for p in tasks_dir.iterdir() if p.is_dir())
    if args.only_tasks:
        wanted = {item.strip() for item in args.only_tasks.split(",") if item.strip()}
        task_dirs = [p for p in task_dirs if p.name in wanted]

    existing: dict[str, dict[str, Any]] = {}
    if out_path.is_file():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8")).get("tasks", {})
        except ValueError:
            existing = {}

    record: dict[str, Any] = {
        "tasks_dir": str(task_dirs[0].parent) if task_dirs else str(tasks_dir),
        "jobs_root": str(jobs_root),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "tasks": existing,
    }
    for task_dir in task_dirs:
        entry = record["tasks"].setdefault(task_dir.name, {})
        entry["static"] = static_features(task_dir, os.environ)
        if args.skip_oracle:
            continue
        if args.force:
            entry.pop("oracle", None)
        static = entry["static"]
        if (
            not static["has_oracle_solve"]
            or static["missing_env"]
            or not static["has_dockerfile"]
        ):
            reasons = []
            if not static["has_oracle_solve"]:
                reasons.append("missing solution/solve.sh")
            if not static["has_dockerfile"]:
                reasons.append("missing environment/Dockerfile")
            if static["missing_env"]:
                reasons.append("missing declared env: " + ", ".join(static["missing_env"]))
            entry["oracle"] = {
                "status": "skipped_missing_env" if static["missing_env"] else "skipped_no_oracle",
                "reason": "; ".join(reasons),
            }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp_path.replace(out_path)
    if args.skip_oracle:
        print(f"static triage written to {out_path} ({len(task_dirs)} tasks)")
        return

    jobs_root.mkdir(parents=True, exist_ok=True)
    logs_root.mkdir(parents=True, exist_ok=True)
    # Tasks skipped above already have a status; only unrun tasks remain.
    pending = [
        p for p in task_dirs
        if not record["tasks"][p.name].get("oracle", {}).get("status")
    ]
    print(f"oracle triage: {len(task_dirs)} tasks, {len(pending)} to run, concurrency={args.concurrency}", flush=True)
    semaphore = asyncio.Semaphore(max(1, args.concurrency))
    env = os.environ.copy()
    env.setdefault("PYTHONUNBUFFERED", "1")
    completed = 0
    lock = asyncio.Lock()

    async def worker(task_dir: Path) -> None:
        nonlocal completed
        result = await _run_oracle_task(
            task_dir, jobs_root, logs_root, semaphore, env, cleanup=args.cleanup,
        )
        attempt = 0
        while result["status"] in ("error", "no_result") and attempt < args.retries:
            attempt += 1
            await asyncio.sleep(20 * attempt)
            result = await _run_oracle_task(
                task_dir, jobs_root, logs_root, semaphore, env, cleanup=args.cleanup,
            )
        async with lock:
            record["tasks"][task_dir.name]["oracle"] = result
            completed += 1
            tmp = out_path.with_suffix(out_path.suffix + ".tmp")
            tmp.write_text(
                json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            tmp.replace(out_path)
            status = result["status"]
            print(
                f"[{completed}/{len(pending)}] {task_dir.name}: {status} "
                f"reward={result.get('reward')} {result.get('elapsed_sec')}s",
                flush=True,
            )

    await asyncio.gather(*(worker(p) for p in pending))
    print(f"triage complete: {out_path}", flush=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tasks-dir",
        type=Path,
        default=Path.home() / ".ontoskills" / "skillsbench" / "tasks",
    )
    parser.add_argument(
        "--jobs-root",
        type=Path,
        default=Path("bench-artifacts") / "oracle-triage",
    )
    parser.add_argument("--logs-root", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--only-tasks", default=None, help="comma-separated task ids")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--retries", type=int, default=1, help="retries for error/no_result outcomes")
    parser.add_argument("--skip-oracle", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-cleanup", dest="cleanup", action="store_false", default=True)
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(_run_all(parse_args()))
