import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from matelv_addon_manager import MatelvAddonManager

HOME = {"repository": "matelv-x/FAN113-Home"}
ORIGIN = "git@github.com:matelv-x/FAN113-Home.git"
CURRENT = "a" * 40


def result(code=0, stdout=""):
    return subprocess.CompletedProcess([], code, stdout, "")


class Fan113DownloadPolicy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.context = {"home_root": Path(temp.name)}
        self.bundle = Path(temp.name) / "sg1-backups/stellar-home-download/home.bundle"
        self.bundle.parent.mkdir(parents=True)
        self.manager = MatelvAddonManager(lambda: {})

    def test_missing_bundle_never_starts_remote_clone(self):
        for action in ("install", "update", "uninstall"):
            with self.subTest(action=action), patch.object(
                self.manager, "_repository_transport", return_value=(ORIGIN, {})
            ), patch.object(self.manager, "_remote_revision", return_value=(CURRENT, "")), patch.object(
                self.manager, "_cached_checkout", return_value=None
            ), patch.object(self.manager, "_run") as git:
                self.manager._run_action("fan113-home", action, HOME, self.context, None)
                git.assert_not_called()
                task = self.manager.tasks["fan113-home"]
                self.assertEqual(task["state"], "failed")
                self.assertIn("Stage a verified", task["message"])

    def test_stale_bundle_allows_metadata_check_only(self):
        self.bundle.touch()
        with patch.object(self.manager, "_repository_transport", return_value=(ORIGIN, {})), patch.object(
            self.manager, "_remote_revision", return_value=(CURRENT, "")
        ), patch.object(self.manager, "_run", return_value=result(stdout="b"*40 + " refs/heads/main")) as git:
            self.manager._run_action("fan113-home", "update", HOME, self.context, None)
            self.assertEqual(git.call_count, 1)
            self.assertEqual(git.call_args.args[0][:3], ["git", "bundle", "list-heads"])
            self.assertIn("does not match", self.manager.tasks["fan113-home"]["message"])

    def test_current_bundle_uses_local_clone_and_checks_objects(self):
        self.bundle.touch()
        with patch.object(self.manager, "_remote_revision", return_value=(CURRENT, "")), patch.object(
            self.manager, "_run",
            side_effect=[result(stdout=CURRENT+" refs/heads/main"), result(), result(stdout=CURRENT), result(), result()],
        ) as git:
            self.assertEqual(self.manager._staged_home(self.context, HOME, None, ORIGIN, self.bundle.parent/"out").returncode, 0)
            syntax = git.call_args_list[1].args[0]
            self.assertIn("fetch.fsckObjects=true", syntax)
            self.assertIn(str(self.bundle), syntax)
            self.assertNotIn(ORIGIN, syntax)

    def test_gate_without_local_staging_keeps_ordinary_fan113_download(self):
        self.bundle.parent.rmdir()
        with patch.object(self.manager, "_repository_transport", return_value=(ORIGIN, {})), patch.object(
            self.manager, "_run", return_value=result(code=1)
        ) as git:
            self.manager._run_action("fan113-home", "update", HOME, self.context, None)
            self.assertEqual(git.call_args.args[0][:5], ["git", "clone", "--depth", "1", ORIGIN])

    def test_other_addons_keep_existing_remote_download(self):
        origin = "https://github.com/matelv-x/Example-Addon.git"
        with patch.object(self.manager, "_repository_transport", return_value=(origin, {})), patch.object(
            self.manager, "_run", return_value=result(code=1)
        ) as git:
            self.manager._run_action("example-addon", "update", {"repository":"matelv-x/Example-Addon"}, self.context, None)
            self.assertEqual(git.call_args.args[0][:5], ["git", "clone", "--depth", "1", origin])


if __name__ == "__main__":
    unittest.main()
