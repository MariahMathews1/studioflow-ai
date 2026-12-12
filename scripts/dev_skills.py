"""Pinned, local-only third-party development skills (Phase 5.6A).

Development skills help coding assistants (Claude Code, Codex) work on this
repository. They are never production-agent prompts. Third-party skills whose
licence does not clearly permit redistribution are not committed: this command
installs a reviewed, pinned copy into ignored `.claude/skills/<name>/` folders.

  install  copy the locked skills from a local checkout (--source) or from a
           fresh clone of the locked commit; refuses unless every skill's digest
           matches the lock and refuses to overwrite a modified install
  verify   compare installed skills with the lock (exit 1 on drift)

Only Markdown files are copied, so nothing executable is installed. Git runs
with hooks disabled; no third-party script is ever executed.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

LOCK = Path(".claude/third-party-skills.lock.json")
TARGET = Path(".claude/skills")
LOCK_SCHEMA = "studioflow.dev-skills-lock.v1"


class SkillLockError(ValueError):
    """The lock, source or installed copy does not match; nothing was written."""


def load_lock(path: Path = LOCK) -> dict:
    try:
        lock = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        raise SkillLockError("The skills lock is missing or invalid.") from None
    if lock.get("lock_schema") != LOCK_SCHEMA:
        raise SkillLockError("Unknown skills lock schema.")
    for source in lock.get("sources", []):
        if not re.fullmatch(r"[0-9a-f]{40}", source.get("commit", "")):
            raise SkillLockError(f"Source {source.get('id')} is not pinned to a full commit.")
        for skill in source.get("skills", []):
            if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", skill.get("name", "")):
                raise SkillLockError("Invalid skill name in lock.")
    return lock


def skill_files(directory: Path, exclude: list[str]) -> list[Path]:
    """Markdown files of one skill, relative paths, excluding listed sub-folders."""
    directory = Path(directory)
    files = []
    for path in sorted(directory.rglob("*.md")):
        relative = path.relative_to(directory)
        if path.is_file() and not path.is_symlink() and relative.parts[0] not in exclude:
            files.append(relative)
    return files


def digest(directory: Path, exclude: list[str] = ()) -> str:
    h = sha256()
    for relative in skill_files(directory, list(exclude)):
        h.update(f"{relative.as_posix()}\0{sha256((Path(directory) / relative).read_bytes()).hexdigest()}\n".encode())
    return h.hexdigest()


def _git(*args: str, cwd: Path | None = None) -> str:
    completed = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], cwd=cwd, capture_output=True, text=True)
    if completed.returncode != 0:
        raise SkillLockError(f"git {args[0]} failed.")
    return completed.stdout.strip()


def clone(repository: str, commit: str, into: Path) -> Path:
    _git("clone", "--quiet", "--no-checkout", repository, str(into))
    _git("checkout", "--quiet", commit, cwd=into)
    return into


def verify(lock: dict, target: Path = TARGET) -> dict:
    report = {}
    for source in lock["sources"]:
        for skill in source["skills"]:
            folder = Path(target) / skill["name"]
            report[skill["name"]] = ("missing" if not folder.exists()
                                     else "ok" if digest(folder) == skill["sha256"] else "modified")
    return report


def install(lock: dict, *, source: Path | None = None, target: Path = TARGET, cloner=clone) -> dict:
    target = Path(target)
    current = verify(lock, target)
    if any(state == "modified" for state in current.values()):
        raise SkillLockError("An installed skill differs from the lock; nothing was overwritten.")
    installed = {}
    for entry in lock["sources"]:
        with TemporaryDirectory() as tmp:
            root = Path(source) if source else cloner(entry["repository"], entry["commit"], Path(tmp) / "repo")
            if (root / ".git").exists() and _git("rev-parse", "HEAD", cwd=root) != entry["commit"]:
                raise SkillLockError(f"{root} is not at the locked commit {entry['commit']}.")
            planned = []
            for skill in entry["skills"]:
                folder = root / "skills" / skill["name"]
                if not folder.is_dir() or digest(folder, skill.get("exclude", [])) != skill["sha256"]:
                    raise SkillLockError(f"Skill {skill['name']} does not match the lock; nothing was written.")
                planned.append((skill, folder))
            for skill, folder in planned:
                if current[skill["name"]] == "ok":
                    installed[skill["name"]] = "unchanged"
                    continue
                for relative in skill_files(folder, skill.get("exclude", [])):
                    destination = target / skill["name"] / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(folder / relative, destination)
                installed[skill["name"]] = "installed"
    after = verify(lock, target)
    if any(state != "ok" for state in after.values()):
        raise SkillLockError("Installed skills do not verify against the lock.")
    return installed


def main(argv: list[str] | None = None, *, cloner=clone) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("install", "verify"))
    parser.add_argument("--lock", type=Path, default=LOCK)
    parser.add_argument("--target", type=Path, default=TARGET)
    parser.add_argument("--source", type=Path, help="local checkout at the locked commit (skips cloning)")
    args = parser.parse_args(argv)
    try:
        lock = load_lock(args.lock)
        if args.command == "verify":
            report = verify(lock, args.target)
            print(json.dumps(report, indent=2))
            return 0 if all(state == "ok" for state in report.values()) else 1
        print(json.dumps(install(lock, source=args.source, target=args.target, cloner=cloner), indent=2))
        return 0
    except (SkillLockError, OSError) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
