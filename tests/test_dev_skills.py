"""Phase 5.6A: pinned, local-only third-party development skills."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts.dev_skills import LOCK, SkillLockError, digest, install, load_lock, main, verify

COMMIT = "a" * 40


class DevSkillsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        skill = self.source / "skills" / "remotion-markup"
        (skill / "remotion-maps").mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: remotion-markup\n---\nRules.\n")
        (skill / "timing.md").write_text("Timing.\n")
        (skill / "helper.mjs").write_text("console.log('never copied')\n")
        (skill / "remotion-maps" / "SKILL.md").write_text("Excluded.\n")
        self.target = self.root / "target"
        self.lock = self.make_lock(digest(skill, ["remotion-maps"]))

    def tearDown(self):
        self.temp.cleanup()

    def make_lock(self, sha, commit=COMMIT):
        return {"lock_schema": "studioflow.dev-skills-lock.v1", "sources": [{
            "id": "test", "repository": "https://example.invalid/skills", "commit": commit,
            "skills": [{"name": "remotion-markup", "exclude": ["remotion-maps"], "sha256": sha}]}]}

    def test_installs_only_locked_markdown_and_verifies(self):
        self.assertEqual(verify(self.lock, self.target), {"remotion-markup": "missing"})
        self.assertEqual(install(self.lock, source=self.source, target=self.target), {"remotion-markup": "installed"})
        installed = sorted(p.relative_to(self.target).as_posix() for p in self.target.rglob("*") if p.is_file())
        self.assertEqual(installed, ["remotion-markup/SKILL.md", "remotion-markup/timing.md"])  # no scripts, no excluded folder
        self.assertEqual(verify(self.lock, self.target), {"remotion-markup": "ok"})
        self.assertEqual(install(self.lock, source=self.source, target=self.target), {"remotion-markup": "unchanged"})

    def test_source_that_differs_from_the_lock_is_refused(self):
        (self.source / "skills" / "remotion-markup" / "timing.md").write_text("Changed upstream.\n")
        with self.assertRaisesRegex(SkillLockError, "does not match"):
            install(self.lock, source=self.source, target=self.target)
        self.assertFalse(self.target.exists())

    def test_modified_install_is_reported_and_never_overwritten(self):
        install(self.lock, source=self.source, target=self.target)
        edited = self.target / "remotion-markup" / "timing.md"
        edited.write_text("Local edit.\n")
        self.assertEqual(verify(self.lock, self.target), {"remotion-markup": "modified"})
        with self.assertRaisesRegex(SkillLockError, "nothing was overwritten"):
            install(self.lock, source=self.source, target=self.target)
        self.assertEqual(edited.read_text(), "Local edit.\n")

    def test_git_checkout_must_be_at_the_locked_commit(self):
        run = lambda *a: subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *a], cwd=self.source, check=True,  # noqa: E731
                                        capture_output=True)
        run("init", "-q")
        run("add", ".")
        run("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x")
        with self.assertRaisesRegex(SkillLockError, "not at the locked commit"):
            install(self.lock, source=self.source, target=self.target)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.source, capture_output=True, text=True).stdout.strip()
        lock = self.make_lock(self.lock["sources"][0]["skills"][0]["sha256"], commit=head)
        self.assertEqual(install(lock, source=self.source, target=self.target), {"remotion-markup": "installed"})

    def test_cloning_uses_the_locked_commit(self):
        calls = []

        def fake_clone(repository, commit, into):
            calls.append((repository, commit))
            shutil.copytree(self.source, into)
            return into
        install(self.lock, target=self.target, cloner=fake_clone)
        self.assertEqual(calls, [("https://example.invalid/skills", COMMIT)])

    def test_lock_must_pin_full_commits(self):
        path = self.root / "lock.json"
        for bad in ({**self.lock, "lock_schema": "other"},
                    self.make_lock("0" * 64, commit="main"), self.make_lock("0" * 64, commit="abc123")):
            path.write_text(json.dumps(bad))
            with self.subTest(bad=bad["sources"][0]["commit"]), self.assertRaises(SkillLockError):
                load_lock(path)

    def test_repository_lock_is_valid_and_pinned(self):
        lock = load_lock(LOCK)
        self.assertTrue(lock["sources"])
        for source in lock["sources"]:
            self.assertIn("license", source)
            self.assertIn("redistribution", source)
            self.assertTrue(all(len(skill["sha256"]) == 64 for skill in source["skills"]))
        ignored = subprocess.run(["git", "check-ignore", "-q", ".claude/skills/remotion-markup/SKILL.md"]).returncode
        self.assertEqual(ignored, 0, "third-party skills must stay out of version control")

    def test_command_line(self):
        path = self.root / "lock.json"
        path.write_text(json.dumps(self.lock))
        base = ["--lock", str(path), "--target", str(self.target)]
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["verify", *base]), 1)
            self.assertEqual(main(["install", *base, "--source", str(self.source)]), 0)
            self.assertEqual(main(["verify", *base]), 0)
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["verify", "--lock", str(self.root / "missing.json")]), 1)
        self.assertEqual(json.loads(out.getvalue())["error"], "SkillLockError")


if __name__ == "__main__":
    unittest.main()
