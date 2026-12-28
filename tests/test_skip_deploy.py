"""The script Vercel runs before each deployment: hourly data commits are skipped, everything else is built.

Vercel reads the exit code: 0 skips the deployment, 1 builds it, and anything else marks it as failed.
"""
import os
import subprocess
import tempfile
import unittest
from typing import Dict, Optional

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "skip-deploy.sh")
SKIP, BUILD = 0, 1
IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def git(folder: str, *args: str) -> str:
    done = subprocess.run(["git", *IDENTITY, *args], cwd=folder, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def commit(folder: str, files: Dict[str, str]) -> str:
    """Write the files, commit them and return the new commit's id."""
    for path, text in files.items():
        full = os.path.join(folder, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "change")
    return git(folder, "rev-parse", "HEAD")


def run_script(folder: str, previous: Optional[str]) -> int:
    env = {key: value for key, value in os.environ.items() if key != "VERCEL_GIT_PREVIOUS_SHA"}
    if previous is not None:
        env["VERCEL_GIT_PREVIOUS_SHA"] = previous
    return subprocess.run(["sh", SCRIPT], cwd=folder, env=env, capture_output=True, text=True).returncode


class SkipDeployTest(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = holder.name
        self.repo = os.path.join(self.root, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        self.deployed = commit(self.repo, {"docs/index.html": "page", "docs/data.json": "1", "docs/version.json": "1"})

    def data_commit(self, stamp: str) -> str:
        return commit(self.repo, {"docs/data.json": stamp, "docs/version.json": stamp})

    def test_skips_when_only_the_hourly_data_changed(self):
        self.data_commit("2")
        self.data_commit("3")
        self.assertEqual(run_script(self.repo, self.deployed), SKIP)

    def test_builds_when_the_page_changed(self):
        commit(self.repo, {"docs/index.html": "new page"})
        self.assertEqual(run_script(self.repo, self.deployed), BUILD)

    def test_builds_when_the_page_changed_before_later_data_commits(self):
        commit(self.repo, {"docs/js/main.js": "code"})
        self.data_commit("2")
        self.assertEqual(run_script(self.repo, self.deployed), BUILD)

    def test_compares_with_the_commit_before_when_nothing_was_deployed_yet(self):
        self.data_commit("2")
        self.assertEqual(run_script(self.repo, None), SKIP)
        commit(self.repo, {"vercel.json": "{}"})
        self.assertEqual(run_script(self.repo, None), BUILD)

    def test_builds_when_there_is_no_earlier_commit_to_compare_with(self):
        self.assertEqual(run_script(self.repo, None), BUILD)

    def test_builds_when_the_last_deployed_commit_is_not_a_real_commit(self):
        self.data_commit("2")
        self.assertEqual(run_script(self.repo, "0" * 40), BUILD)

    def test_builds_when_the_last_deployed_commit_is_older_than_the_shallow_clone(self):
        # Vercel clones only the newest few commits. After enough hourly data commits the last
        # deployed commit is no longer among them, and the comparison has nothing to compare with.
        for stamp in ("2", "3", "4"):
            self.data_commit(stamp)
        shallow = os.path.join(self.root, "shallow")
        git(self.root, "clone", "-q", "--depth", "2", f"file://{self.repo}", shallow)
        self.assertEqual(run_script(shallow, self.deployed), BUILD)

    def test_skips_in_a_shallow_clone_that_still_holds_the_last_deployed_commit(self):
        self.data_commit("2")
        shallow = os.path.join(self.root, "shallow")
        git(self.root, "clone", "-q", "--depth", "2", f"file://{self.repo}", shallow)
        self.assertEqual(run_script(shallow, self.deployed), SKIP)


if __name__ == "__main__":
    unittest.main()
