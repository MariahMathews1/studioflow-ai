"""Check local prerequisites without installing tools or making network requests."""

from __future__ import annotations

from dataclasses import dataclass
import re
import shutil
import subprocess
import sys


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def check_python() -> CheckResult:
    """Inspect the running interpreter so the selected virtualenv is checked."""
    version = ".".join(str(part) for part in sys.version_info[:3])
    ok = sys.version_info[:2] == (3, 12)
    detail = f"{version} ({sys.executable})"
    if not ok:
        detail += "; requires Python 3.12.x"
    return CheckResult("Python", ok, detail)


def check_tool(
    name: str,
    executable: str,
    version_flag: str,
    *,
    required_major: int | None = None,
    minimum_major: int | None = None,
) -> CheckResult:
    """Resolve tools from PATH and bound how long a version command can run."""
    path = shutil.which(executable)
    if path is None:
        return CheckResult(name, False, f"{executable} not found on PATH")

    try:
        result = subprocess.run(
            [path, version_flag],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CheckResult(name, False, f"could not run {path}: {exc}")

    output = (result.stdout or result.stderr).strip()
    if result.returncode != 0 or not output:
        return CheckResult(
            name, False, f"{path} returned exit {result.returncode} or no version output"
        )

    version_line = output.splitlines()[0]
    detail = f"{version_line} ({path})"
    if required_major is not None or minimum_major is not None:
        match = re.search(r"(\d+)\.\d+", version_line)
        if match is None:
            return CheckResult(name, False, f"unrecognized version: {detail}")
        major = int(match.group(1))
        if required_major is not None and major != required_major:
            return CheckResult(
                name, False, f"{detail}; requires {name} {required_major}.x"
            )
        if minimum_major is not None and major < minimum_major:
            return CheckResult(
                name, False, f"{detail}; requires {name} >= {minimum_major}"
            )

    return CheckResult(name, True, detail)


def collect_checks() -> list[CheckResult]:
    return [
        check_python(),
        check_tool("Node.js", "node", "--version", required_major=22),
        check_tool("npm", "npm", "--version", minimum_major=10),
        check_tool("Git", "git", "--version"),
        check_tool("FFmpeg", "ffmpeg", "-version"),
        check_tool("FFprobe", "ffprobe", "-version"),
    ]


def main() -> int:
    results = collect_checks()
    for result in results:
        status = "PASS" if result.ok else "FAIL"
        print(f"[{status}] {result.name}: {result.detail}")
    failures = sum(not result.ok for result in results)
    print(f"\n{len(results) - failures}/{len(results)} checks passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
