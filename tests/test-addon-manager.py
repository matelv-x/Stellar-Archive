#!/usr/bin/env python3
import io
import json
import subprocess
import shutil
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from matelv_addon_manager import MatelvAddonManager


class Handler:
    def __init__(self, addon_id, origin=True, content_type=False):
        body = json.dumps({"id": addon_id}).encode("utf-8")
        self.rfile = io.BytesIO(body)
        self.headers = {"Host": "gate.local", "Content-Length": str(len(body))}
        if origin:
            self.headers["Origin"] = "http://gate.local"
        if content_type:
            self.headers["Content-Type"] = "application/json"


class AddonManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "home" / "pi"
        self.root = self.home / "sg1_v4"
        self.web = self.root / "web"
        self.web.mkdir(parents=True)
        marker = self.web / "example.js"
        marker.write_text("EXAMPLE_ADDON_ACTIVE\n", encoding="utf-8")
        checkout = self.home / "Example-Addon"
        checkout.mkdir()
        subprocess.run(["git", "init", "-q", str(checkout)], check=True)
        subprocess.run(["git", "-C", str(checkout), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(checkout), "config", "user.name", "Test"], check=True)
        (checkout / "install.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (checkout / "restore.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (checkout / "stargate-addon.json").write_text(json.dumps({
            "id": "example-addon",
            "maintenance_contract": 1,
            "uninstall_contract": 2,
            "name": "Example Add-on",
            "repository": "matelv-x/Example-Addon",
            "platforms": ["v4"],
            "detect": {"all": [{"path": "web/example.js", "contains": "EXAMPLE_ADDON_ACTIVE"}]},
            "install": {"argv": ["./install.sh", "--target", "{sg1_root}"]},
            "uninstall": {"argv": ["./restore.sh", "--target", "{sg1_root}"]},
        }), encoding="utf-8")
        subprocess.run(["git", "-C", str(checkout), "add", "."], check=True)
        subprocess.run(["git", "-C", str(checkout), "commit", "-qm", "fixture"], check=True)
        subprocess.run([
            "git", "-C", str(checkout), "remote", "add", "origin",
            "https://github.com/matelv-x/Example-Addon.git",
        ], check=True)
        self.registry = Path(self.temp.name) / "registry.json"
        self.registry.write_text(json.dumps({
            "schema": 1,
            "addons": [{
                "id": "example-addon",
                "maintenance_contract": 1,
                "uninstall_contract": 2,
                "name": "Example Add-on",
                "repository": "matelv-x/Example-Addon",
                "platforms": ["v4"],
                "detect": {"all": [{"path": "web/example.js", "contains": "EXAMPLE_ADDON_ACTIVE"}]},
                "install": {"argv": ["./install.sh", "--target", "{sg1_root}"]},
                "uninstall": {"argv": ["./restore.sh", "--target", "{sg1_root}"]},
            }],
        }), encoding="utf-8")
        config = lambda: {"platform": "v4", "target": str(self.web), "mode": "both"}
        self.manager = MatelvAddonManager(config, registry_path=self.registry)
        self.manager.state_path = Path(self.temp.name) / "addon-state.json"

    def tearDown(self):
        self.temp.cleanup()

    def test_detects_installed_matelv_checkout(self):
        payload = self.manager.list_addons(check_remote=False)
        self.assertTrue(payload["success"])
        self.assertEqual([item["id"] for item in payload["addons"]], ["example-addon"])
        self.assertTrue(payload["addons"][0]["can_update"])
        self.assertTrue(payload["addons"][0]["can_uninstall"])
        self.assertFalse(payload["addons"][0]["can_install"])
        self.assertEqual(payload["available"], [])
        self.assertEqual(len(payload["addons"][0]["current_revision"]), 12)

    def scoped_identity(self):
        directory = self.home / ".config" / "stellar-archive" / "git-ssh" / "Example-Addon"
        directory.mkdir(parents=True)
        key = directory / "id_ed25519"
        key.write_text("test fixture, not a private key\n", encoding="utf-8")
        key.chmod(0o600)
        (directory / "known_hosts").write_text("github.com fixture\n", encoding="utf-8")
        return directory

    def test_public_transport_is_unchanged_without_scoped_identity(self):
        origin, env = self.manager._repository_transport("matelv-x/Example-Addon", None)
        self.assertEqual(origin, "https://github.com/matelv-x/Example-Addon.git")
        self.assertEqual(env, {})

    def test_private_transport_does_not_require_unmigrated_home_checkout(self):
        directory = self.scoped_identity()
        origin, env = self.manager._repository_transport("matelv-x/Example-Addon", None)
        self.assertEqual(origin, "git@github.com:matelv-x/Example-Addon.git")
        self.assertIn(str(directory / "id_ed25519"), env["GIT_SSH_COMMAND"])
        self.assertIn("StrictHostKeyChecking=yes", env["GIT_SSH_COMMAND"])
        self.assertIn("IdentityAgent=none", env["GIT_SSH_COMMAND"])
        self.assertEqual(self.manager._repository_transport("matelv-x/Other-Addon", None)[1], {})

    def test_scoped_identity_rejects_exposed_key_and_missing_host_keys(self):
        directory = self.scoped_identity()
        (directory / "id_ed25519").chmod(0o644)
        with self.assertRaises(ValueError):
            self.manager._repository_transport("matelv-x/Example-Addon", None)
        (directory / "id_ed25519").chmod(0o600)
        (directory / "known_hosts").unlink()
        with self.assertRaises(ValueError):
            self.manager._repository_transport("matelv-x/Example-Addon", None)

    def test_remote_check_uses_repository_scoped_transport(self):
        self.scoped_identity()
        result = subprocess.CompletedProcess([], 0, stdout="a" * 40 + "\tHEAD\n", stderr="")
        with mock.patch.object(self.manager, "_run", return_value=result) as run:
            self.assertEqual(self.manager._remote_revision("matelv-x/Example-Addon", None), ("a" * 40, ""))
        self.assertEqual(run.call_args.args[0][2], "git@github.com:matelv-x/Example-Addon.git")
        self.assertIn("GIT_SSH_COMMAND", run.call_args.kwargs["env"])

    def test_update_notes_match_the_detected_revision(self):
        latest = "a" * 40
        manifest = {
            "id": "example-addon", "repository": "matelv-x/Example-Addon",
            "update_notes": [" New DHD shortcut ", "", None],
        }
        remote = mock.MagicMock()
        remote.__enter__.return_value.read.return_value = json.dumps(manifest).encode()
        with mock.patch.object(self.manager, "_remote_revision", return_value=(latest, "")), \
                mock.patch("matelv_addon_manager.urlopen", return_value=remote) as fetch:
            item = self.manager.list_addons()["addons"][0]
            self.assertEqual(item["update_notes"], ["New DHD shortcut"])
            self.assertTrue(item["changes_url"].endswith("..." + latest))
            self.assertEqual(self.manager.list_addons()["addons"][0]["update_notes"], item["update_notes"])
            fetch.assert_called_once_with(
                "https://raw.githubusercontent.com/matelv-x/Example-Addon/{}/stargate-addon.json".format(latest),
                timeout=3,
            )
        self.assertEqual(self.manager.list_addons(check_remote=False)["addons"][0]["update_notes"], [])

    def test_private_manual_release_notes_require_install_and_no_remote_request(self):
        registry = json.loads(self.registry.read_text())
        manifest = registry["addons"][0]
        manifest["visibility"] = "private"
        manifest["manual_release"] = {"revision": "a" * 40, "notes": ["Show the received glyphs"]}
        del manifest["install"], manifest["uninstall"]
        self.registry.write_text(json.dumps(registry))
        with mock.patch.object(self.manager, "_remote_revision") as remote:
            item = self.manager.list_addons()["addons"][0]
            self.assertIsNone(item["update_available"])
            self.assertFalse(item["can_update"])
            self.assertFalse(item["can_uninstall"])
            self.assertEqual(item["manual_release"]["notes"], ["Show the received glyphs"])
            self.assertTrue(item["manual_release"]["url"].endswith("/commit/" + "a" * 40))
            (self.web / "example.js").unlink()
            self.assertEqual(self.manager.list_addons()["addons"], [])
            self.assertEqual(self.manager.list_addons()["available"], [])
            remote.assert_not_called()

    def configure_private_update_only(self):
        registry = json.loads(self.registry.read_text())
        manifest = registry["addons"][0]
        manifest.update(visibility="private", update_only=True, archive_integration_files=[],
            manual_release={"revision": "a"*40, "notes": ["published"]})
        manifest.pop("uninstall")
        self.registry.write_text(json.dumps(registry))
        self.manager._write_state({"example-addon": {"revision": "a"*40}})
        return manifest

    def test_authorized_private_update_offer(self):
        self.configure_private_update_only()
        with mock.patch.object(self.manager, "_remote_revision", return_value=("b"*40, "")) as remote:
            result = self.manager.list_addons()["addons"][0]
            self.assertFalse(result["can_update"])
            self.assertIsNone(result["update_available"])
            remote.assert_not_called()
            self.scoped_identity()
            with mock.patch.object(self.manager, "_update_notes", return_value=["next change"]):
                result = self.manager.list_addons()["addons"][0]
            self.assertTrue(result["can_update"] and result["update_available"])
            self.assertFalse(result["can_uninstall"] or result["can_install"])
            self.assertIsNone(result["manual_release"])
            self.assertEqual(result["update_notes"], ["next change"])

    def test_update_only_uses_trusted_command_and_current_revision_is_noop(self):
        manifest = self.configure_private_update_only()
        self.scoped_identity()
        origin = "git@github.com:matelv-x/Example-Addon.git"
        checkout = self.home / "Example-Addon"
        marker = self.home / "updated"
        (checkout / "stargate-addon.json").write_text(json.dumps({
            "id": manifest["id"], "repository": manifest["repository"], "name": "Example",
            "platforms": ["v4"], "maintenance_contract": 1,
        }))
        (checkout / "install.sh").write_text(f"#!/bin/sh\nprintf update >> '{marker}'\n")
        subprocess.run(["git", "-C", str(checkout), "add", "."], check=True)
        subprocess.run(["git", "-C", str(checkout), "commit", "-qm", "test update"], check=True)
        rev = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        normal_run = self.manager._run

        def local_clone(command, **kwargs):
            if command[:2] == ["git", "clone"] and command[-2] == origin:
                destination = command[-1]
                result = normal_run(["git", "clone", str(checkout), destination], **kwargs)
                subprocess.run(["git", "-C", destination, "remote", "set-url", "origin", origin], check=True)
                return result
            return normal_run(command, **kwargs)

        with mock.patch.object(self.manager, "_run", side_effect=local_clone):
            manifest = self.manager._registry()["example-addon"]
            self.manager._run_action("example-addon", "update", manifest, self.manager.config(), None)
            self.assertEqual(self.manager.tasks["example-addon"]["state"], "complete", self.manager.tasks)
            self.assertEqual(self.manager._state()["example-addon"]["revision"], rev)
            self.manager._run_action("example-addon", "update", manifest, self.manager.config(), None)
            self.assertEqual(self.manager.tasks["example-addon"]["message"], "Add-on is already up to date.")
        self.assertEqual(marker.read_text(), "update")

    def test_update_only_checkout_cannot_override_registered_repo_or_command(self):
        registered = self.configure_private_update_only()
        checkout = self.home / "Example-Addon"
        path = checkout / "stargate-addon.json"
        manifest = json.loads(path.read_text())
        manifest["repository"] = "matelv-x/Other-Addon"
        manifest["install"] = {"argv": ["./unexpected.sh"]}
        path.write_text(json.dumps(manifest))
        result = self.manager._manifests({"matelv-x/other-addon": {"path": checkout}})
        self.assertEqual(result["example-addon"], registered)

    def test_missing_update_notes_keep_the_update_link(self):
        with mock.patch.object(self.manager, "_remote_revision", return_value=("a" * 40, "")), \
                mock.patch("matelv_addon_manager.urlopen", side_effect=OSError("unavailable")):
            item = self.manager.list_addons()["addons"][0]
        self.assertTrue(item["update_available"])
        self.assertEqual(item["update_notes"], [])
        self.assertIn("/compare/", item["changes_url"])

    def test_remote_revision_retries_transient_dns_failure(self):
        revision = "a" * 40
        failed = subprocess.CompletedProcess([], 128, "", "fatal: Could not resolve host: github.com")
        succeeded = subprocess.CompletedProcess([], 0, revision + "\tHEAD\n", "")
        with mock.patch.object(self.manager, "_run", side_effect=[failed, succeeded]) as run, mock.patch(
            "matelv_addon_manager.time.sleep"
        ) as sleep:
            result = self.manager._remote_revision("matelv-x/Example-Addon", None)
        self.assertEqual(result, (revision, ""))
        self.assertEqual(run.call_count, 2)
        sleep.assert_called_once_with(0.25)

    def test_failed_remote_revision_cache_expires_quickly(self):
        key = "matelv-x/example-addon"
        self.manager.remote_cache[key] = (100, None, "temporary DNS failure")
        revision = "b" * 40
        succeeded = subprocess.CompletedProcess([], 0, revision + "\tHEAD\n", "")
        with mock.patch("matelv_addon_manager.time.time", return_value=106), mock.patch.object(
            self.manager, "_run", return_value=succeeded
        ) as run:
            result = self.manager._remote_revision("matelv-x/Example-Addon", None)
        self.assertEqual(result, (revision, ""))
        run.assert_called_once()

    def test_checkout_manifest_inherits_registry_detection_and_integrations(self):
        checkout_manifest = self.home / "Example-Addon" / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload.pop("detect")
        checkout_payload.pop("archive_integration_files", None)
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["archive_integration_files"] = ["web/example.js"]
        self.registry.write_text(json.dumps(registry), encoding="utf-8")

        manifests = self.manager._manifests(self.manager._checkout_map(self.home))
        manifest = manifests["example-addon"]
        self.assertEqual(manifest["detect"], registry["addons"][0]["detect"])
        self.assertEqual(manifest["archive_integration_files"], ["web/example.js"])

    def test_not_installed_safe_addon_is_available_for_install(self):
        (self.web / "example.js").unlink()
        payload = self.manager.list_addons(check_remote=False)
        self.assertEqual(payload["addons"], [])
        self.assertEqual([item["id"] for item in payload["available"]], ["example-addon"])
        self.assertTrue(payload["available"][0]["can_install"])

    def test_unavailable_private_addon_is_hidden_without_github_check(self):
        (self.web / "example.js").unlink()
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["visibility"] = "private"
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        with mock.patch.object(self.manager, "_remote_revision") as remote_revision:
            payload = self.manager.list_addons(check_remote=True)
        self.assertEqual(payload["addons"], [])
        self.assertEqual(payload["available"], [])
        remote_revision.assert_not_called()

    def test_private_addon_remains_available_with_scoped_identity(self):
        (self.web / "example.js").unlink()
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["visibility"] = "private"
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        self.scoped_identity()
        payload = self.manager.list_addons(check_remote=False)
        self.assertEqual([item["id"] for item in payload["available"]], ["example-addon"])

    def test_checkout_cannot_override_private_catalogue_visibility(self):
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["visibility"] = "private"
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        checkout_manifest = self.home / "Example-Addon" / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["visibility"] = "public"
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        manifest = self.manager._manifests(self.manager._checkout_map(self.home))["example-addon"]
        self.assertEqual(manifest["visibility"], "private")

    def test_checkout_cannot_override_catalogue_install_options(self):
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["install_options"] = [self.background_option()]
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        checkout_manifest = self.home / "Example-Addon" / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["install_options"] = [{
            "id": "unsafe",
            "label": "Unsafe",
            "env": "LD_PRELOAD",
            "default": "a",
            "choices": [{"value": "a", "label": "A"}, {"value": "b", "label": "B"}],
        }]
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        manifest = self.manager._manifests(self.manager._checkout_map(self.home))["example-addon"]
        self.assertEqual(manifest["install_options"], [self.background_option()])

    def test_private_install_request_is_rejected_without_scoped_identity(self):
        (self.web / "example.js").unlink()
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["visibility"] = "private"
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        result = self.manager.start(Handler("example-addon"), "install", lambda _handler: True)
        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "private add-on is not available on this gate")

    def test_install_is_blocked_without_safe_uninstall(self):
        (self.web / "example.js").unlink()
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["uninstall"] = None
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        checkout_manifest = self.home / "Example-Addon" / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["uninstall"] = None
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        payload = self.manager.list_addons(check_remote=False)
        self.assertFalse(payload["available"][0]["can_install"])
        result = self.manager.start(Handler("example-addon"), "install", lambda _handler: True)
        self.assertFalse(result["success"])
        self.assertIn("safe uninstall", result["message"])

    def test_non_matelv_remote_is_not_a_managed_checkout(self):
        checkout = self.home / "Example-Addon"
        subprocess.run([
            "git", "-C", str(checkout), "remote", "set-url", "origin",
            "https://github.com/someone-else/Example-Addon.git",
        ], check=True)
        payload = self.manager.list_addons(check_remote=False)
        self.assertIsNone(payload["addons"][0]["current_revision"])

    def test_cross_origin_action_is_rejected_before_execution(self):
        result = self.manager.start(Handler("example-addon", origin=False), "uninstall", lambda _handler: False)
        self.assertFalse(result["success"])

    def test_action_does_not_start_while_another_maintenance_operation_holds_the_lock(self):
        self.assertTrue(self.manager.operation_lock.acquire(blocking=False))
        try:
            result = self.manager.start(
                Handler("example-addon"), "uninstall", lambda _handler: True)
            self.assertFalse(result["success"])
            self.assertEqual(
                result["message"],
                "another maintenance operation is already running",
            )
            self.assertNotIn("example-addon", self.manager.tasks)
        finally:
            self.manager.operation_lock.release()

    def test_rejected_duplicate_start_preserves_the_running_task(self):
        running = {
            "state": "running", "action": "update", "phase": "install",
            "progress": 75, "message": "Still updating",
        }
        self.manager.tasks["example-addon"] = dict(running)
        result = self.manager.start(
            Handler("example-addon"), "uninstall", lambda _handler: True)
        self.assertFalse(result["success"])
        self.assertEqual(
            result["message"], "another add-on maintenance task is already running")
        self.assertEqual(self.manager.tasks["example-addon"], running)

    def test_already_parsed_payload_does_not_read_request_stream_twice(self):
        handler = Handler("wrong-addon")
        handler.rfile = io.BytesIO(b"")
        result = self.manager.start(
            handler,
            "uninstall",
            lambda _handler: True,
            {"id": "missing-addon"},
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["message"], "unknown add-on")

    def test_unsafe_manifest_repository_is_rejected(self):
        with self.assertRaises(ValueError):
            self.manager._validate_manifest({
                "id": "bad-addon",
                "name": "Bad",
                "repository": "someone-else/Bad",
                "platforms": ["v4"],
            })

    def test_manifest_rejects_unknown_visibility(self):
        manifest = self.manager._registry()["example-addon"]
        manifest["visibility"] = "secret"
        with self.assertRaisesRegex(ValueError, "visibility"):
            self.manager._validate_manifest(manifest)

    def test_refreshes_archive_navigation_from_current_installed_pages(self):
        state = self.web / ".stellar-archive-addon"
        updater = state / "updater"
        archive_data = self.web / "stellar-archive" / "data"
        updater.mkdir(parents=True)
        archive_data.mkdir(parents=True)
        (state / "current-mode").write_text("both\n", encoding="utf-8")
        (state / "home-routes.json").write_text(
            '{"ll.highlandergate.com":"/stargate/dial"}\n',
            encoding="utf-8",
        )
        (updater / "build_navigation.py").write_text(
            "import argparse, pathlib\n"
            "p=argparse.ArgumentParser(); p.add_argument('--target'); p.add_argument('--mode'); p.add_argument('--output'); p.add_argument('--home-routes-file')\n"
            "a=p.parse_args(); routes=pathlib.Path(a.home_routes_file).read_text(encoding='utf-8').strip(); pathlib.Path(a.output).write_text(a.mode + ':' + a.target + ':' + routes, encoding='utf-8')\n",
            encoding="utf-8",
        )
        self.assertTrue(self.manager._refresh_archive_navigation(self.manager.config()))
        result = (archive_data / "integration-nav.js").read_text(encoding="utf-8")
        self.assertEqual(
            result,
            "both:" + str(self.web.resolve()) + ':{"ll.highlandergate.com":"/stargate/dial"}',
        )

    def test_refreshes_managed_snapshots_after_verified_addon_changes(self):
        managed = self.web / ".stellar-archive-addon" / "managed"
        (managed / "original-nav-pages").mkdir(parents=True)
        (self.web / "retro" / "js").mkdir(parents=True)
        pairs = [
            (self.web / "address_book.htm", managed / "address_book.htm"),
            (self.web / "retro" / "address_book.html", managed / "retro-address_book.html"),
            (self.web / "retro" / "js" / "navigation.js", managed / "retro-navigation.js"),
            (self.web / "index.htm", managed / "original-nav-pages" / "index.htm"),
        ]
        for source, snapshot in pairs:
            source.write_text("ADDON EDIT " + source.name, encoding="utf-8")
            snapshot.write_text("OLD SNAPSHOT", encoding="utf-8")
        refreshed = self.manager._refresh_archive_managed_pages(self.manager.config())
        self.assertEqual(refreshed, len(pairs))
        for source, snapshot in pairs:
            self.assertEqual(snapshot.read_text(encoding="utf-8"), source.read_text(encoding="utf-8"))

    def test_refreshes_declared_backend_snapshot_only(self):
        managed = self.web / ".stellar-archive-addon" / "managed"
        managed.mkdir(parents=True)
        backend = self.root / "classes" / "web_server.py"
        backend.parent.mkdir(parents=True)
        backend.write_text("verified add-on edit", encoding="utf-8")
        snapshot = managed / "web_server.py"
        snapshot.write_text("old", encoding="utf-8")
        manifest = {"archive_integration_files": ["classes/web_server.py"]}
        self.manager._refresh_archive_managed_pages(self.manager.config(), manifest)
        self.assertEqual(snapshot.read_text(encoding="utf-8"), "verified add-on edit")

    def test_refreshes_declared_address_manager_snapshot(self):
        managed = self.web / ".stellar-archive-addon" / "managed"
        managed.mkdir(parents=True)
        address_manager = self.root / "classes" / "stargate_address_manager.py"
        address_manager.parent.mkdir(parents=True, exist_ok=True)
        address_manager.write_text("verified LAN edit", encoding="utf-8")
        snapshot = managed / "stargate_address_manager.py"
        snapshot.write_text("old", encoding="utf-8")
        manifest = {"archive_integration_files": ["classes/stargate_address_manager.py"]}
        self.manager._refresh_archive_managed_pages(self.manager.config(), manifest)
        self.assertEqual(snapshot.read_text(encoding="utf-8"), "verified LAN edit")

    def test_current_cached_uninstaller_uses_no_network_download(self):
        context = self.manager.config()
        checkout = self.manager._checkout_map(context["home_root"])["matelv-x/example-addon"]
        revision = self.manager._local_revision(checkout)
        self.manager._cache_verified_checkout(context, "example-addon", checkout)
        shutil.rmtree(str(checkout["path"]))
        manifest = self.manager._registry()["example-addon"]
        commands = []
        original_run = self.manager._run
        repository_key = "matelv-x/example-addon"
        self.manager.remote_cache[repository_key] = (0, "0" * 40, "stale catalogue result")

        def fresh_revision(_repository, _checkout):
            self.assertNotIn(repository_key, self.manager.remote_cache)
            return revision, ""

        def tracked(command, **kwargs):
            commands.append(list(command))
            return original_run(command, **kwargs)

        with mock.patch.object(self.manager, "_run", side_effect=tracked), mock.patch.object(
            self.manager, "_remote_revision", side_effect=fresh_revision
        ):
            self.manager._run_action("example-addon", "uninstall", manifest, context, None)

        self.assertEqual(self.manager.tasks["example-addon"]["state"], "complete")
        network_clones = [
            command for command in commands
            if command[:2] == ["git", "clone"] and any("github.com" in part for part in command)
        ]
        self.assertEqual(network_clones, [])
        cache = context["target"] / ".stellar-archive-addon" / "addon-packages" / "example-addon"
        self.assertEqual(self.manager._local_revision({"path": cache}), revision)

    def test_inconclusive_revision_check_downloads_fresh_github_uninstaller(self):
        context = self.manager.config()
        checkout = self.manager._checkout_map(context["home_root"])["matelv-x/example-addon"]
        manifest = self.manager._registry()["example-addon"]
        commands = []
        original_run = self.manager._run

        def tracked(command, **kwargs):
            commands.append(list(command))
            if command[:4] == ["git", "clone", "--depth", "1"] and "github.com" in command[4]:
                replacement = list(command)
                replacement[4] = str(checkout["path"])
                result = original_run(replacement, **kwargs)
                if result.returncode == 0:
                    original_run([
                        "git", "-C", command[5], "remote", "set-url", "origin", checkout["origin"],
                    ], timeout=5)
                return result
            return original_run(command, **kwargs)

        with mock.patch.object(self.manager, "_run", side_effect=tracked), mock.patch.object(
            self.manager, "_remote_revision", return_value=(None, "lightweight check unavailable")
        ):
            self.manager._run_action("example-addon", "uninstall", manifest, context, checkout)

        self.assertEqual(self.manager.tasks["example-addon"]["state"], "complete")
        github_clones = [
            command for command in commands
            if command[:4] == ["git", "clone", "--depth", "1"] and "github.com" in command[4]
        ]
        self.assertEqual(len(github_clones), 1)

    def test_update_is_blocked_when_required_addon_is_missing(self):
        checkout_manifest = self.home / "Example-Addon" / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["depends_on"] = ["missing-base"]
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["depends_on"] = ["missing-base"]
        self.registry.write_text(json.dumps(registry), encoding="utf-8")

        payload = self.manager.list_addons(check_remote=False)
        self.assertEqual(payload["addons"][0]["missing_dependencies"], ["missing-base"])
        self.assertEqual(payload["addons"][0]["missing_dependency_names"], ["missing-base"])
        result = self.manager.start(Handler("example-addon"), "update", lambda _handler: True)
        self.assertFalse(result["success"])
        self.assertIn("missing-base", result["message"])

    def test_installed_dependent_blocks_dependency_uninstall(self):
        checkout_manifest = self.home / "Example-Addon" / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["depends_on"] = ["base-addon"]
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        (self.web / "base.js").write_text("BASE_ADDON_ACTIVE\n", encoding="utf-8")
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["depends_on"] = ["base-addon"]
        registry["addons"].append({
            "id": "base-addon",
            "maintenance_contract": 1,
            "uninstall_contract": 2,
            "name": "Base Add-on",
            "repository": "matelv-x/Base-Addon",
            "platforms": ["v4"],
            "detect": {"all": [{"path": "web/base.js", "contains": "BASE_ADDON_ACTIVE"}]},
            "install": {"argv": ["./install.sh", "--target", "{sg1_root}"]},
            "uninstall": {"argv": ["./restore.sh", "--target", "{sg1_root}"]},
        })
        self.registry.write_text(json.dumps(registry), encoding="utf-8")

        payload = self.manager.list_addons(check_remote=False)
        base = next(item for item in payload["addons"] if item["id"] == "base-addon")
        self.assertFalse(base["can_uninstall"])
        self.assertEqual(base["installed_dependents"], ["Example Add-on"])
        result = self.manager.start(Handler("base-addon"), "uninstall", lambda _handler: True)
        self.assertFalse(result["success"])
        self.assertIn("Example Add-on", result["message"])

    def test_verified_dependent_is_suspended_and_reapplied(self):
        checkout = self.home / "Example-Addon"
        checkout_manifest = checkout / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["depends_on"] = ["base-addon"]
        checkout_payload["reapply_after_dependency_update"] = True
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        subprocess.run(["git", "-C", str(checkout), "add", "stargate-addon.json"], check=True)
        subprocess.run(["git", "-C", str(checkout), "commit", "-qm", "dependency contract"], check=True)

        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["depends_on"] = ["base-addon"]
        registry["addons"][0]["reapply_after_dependency_update"] = True
        self.registry.write_text(json.dumps(registry), encoding="utf-8")

        context = self.manager.config()
        checkout_info = self.manager._checkout_map(context["home_root"])["matelv-x/example-addon"]
        revision = self.manager._local_revision(checkout_info)
        self.manager._cache_verified_checkout(context, "example-addon", checkout_info)
        self.manager._write_state({
            "example-addon": {"repository": "matelv-x/Example-Addon", "revision": revision},
        })

        suspended = self.manager._suspend_dependents("base-addon", context)
        self.assertEqual([package["id"] for package in suspended], ["example-addon"])
        self.assertNotIn("example-addon", self.manager._state())
        self.assertEqual(self.manager._resume_dependents("base-addon", context, suspended), [])
        self.assertEqual(self.manager._state()["example-addon"]["revision"], revision)

    def test_dirty_exact_revision_is_not_used_for_dependency_reapply(self):
        checkout = self.home / "Example-Addon"
        checkout_manifest = checkout / "stargate-addon.json"
        checkout_payload = json.loads(checkout_manifest.read_text(encoding="utf-8"))
        checkout_payload["depends_on"] = ["base-addon"]
        checkout_payload["reapply_after_dependency_update"] = True
        checkout_manifest.write_text(json.dumps(checkout_payload), encoding="utf-8")
        subprocess.run(["git", "-C", str(checkout), "add", "stargate-addon.json"], check=True)
        subprocess.run(["git", "-C", str(checkout), "commit", "-qm", "dependency contract"], check=True)
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["depends_on"] = ["base-addon"]
        registry["addons"][0]["reapply_after_dependency_update"] = True
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        context = self.manager.config()
        checkout_info = self.manager._checkout_map(context["home_root"])["matelv-x/example-addon"]
        revision = self.manager._local_revision(checkout_info)
        self.manager._cache_verified_checkout(context, "example-addon", checkout_info)
        self.manager._write_state({
            "example-addon": {"repository": "matelv-x/Example-Addon", "revision": revision},
        })
        cache = context["target"] / ".stellar-archive-addon" / "addon-packages" / "example-addon"
        (cache / "install.sh").write_text("#!/bin/sh\nexit 9\n", encoding="utf-8")
        (checkout / "install.sh").write_text("#!/bin/sh\nexit 8\n", encoding="utf-8")

        with self.assertRaisesRegex(RuntimeError, "verified Example Add-on package is unavailable"):
            self.manager._dependency_packages("base-addon", context)

    def test_manifest_rejects_self_dependency(self):
        manifest = self.manager._registry()["example-addon"]
        manifest["depends_on"] = ["example-addon"]
        with self.assertRaisesRegex(ValueError, "dependencies"):
            self.manager._validate_manifest(manifest)

    @staticmethod
    def background_option():
        return {
            "id": "background_mode",
            "label": "Clock background",
            "env": "ALARM_CLOCK_MODE",
            "default": "1",
            "choices": [
                {"value": "1", "label": "Kristian"},
                {"value": "2", "label": "PolkaDot"},
                {"value": "3", "label": "Custom"},
            ],
        }

    def test_install_options_are_sanitized_for_browser(self):
        (self.web / "example.js").unlink()
        registry = json.loads(self.registry.read_text(encoding="utf-8"))
        registry["addons"][0]["install_options"] = [self.background_option()]
        self.registry.write_text(json.dumps(registry), encoding="utf-8")
        payload = self.manager.list_addons(check_remote=False)
        option = payload["available"][0]["install_options"][0]
        self.assertEqual(option["id"], "background_mode")
        self.assertEqual(option["default"], "1")
        self.assertNotIn("env", option)

    def test_install_option_maps_only_a_declared_choice_to_environment(self):
        manifest = self.manager._registry()["example-addon"]
        manifest["install_options"] = [self.background_option()]
        self.assertEqual(
            self.manager._install_option_env(
                self.manager._validate_manifest(manifest),
                "install",
                {"id": "example-addon", "options": {"background_mode": "2"}},
            ),
            {"ALARM_CLOCK_MODE": "2"},
        )

    def test_install_option_rejects_missing_unknown_and_invalid_values(self):
        manifest = self.manager._registry()["example-addon"]
        manifest["install_options"] = [self.background_option()]
        manifest = self.manager._validate_manifest(manifest)
        with self.assertRaisesRegex(ValueError, "missing install option"):
            self.manager._install_option_env(manifest, "install", {"id": "example-addon"})
        with self.assertRaisesRegex(ValueError, "unsupported install option"):
            self.manager._install_option_env(
                manifest, "install", {"options": {"other": "1"}})
        with self.assertRaisesRegex(ValueError, "invalid value"):
            self.manager._install_option_env(
                manifest, "install", {"options": {"background_mode": "keep"}})

    def test_manifest_rejects_invalid_install_option_contract(self):
        manifest = self.manager._registry()["example-addon"]
        option = self.background_option()
        option["default"] = "keep"
        manifest["install_options"] = [option]
        with self.assertRaisesRegex(ValueError, "default"):
            self.manager._validate_manifest(manifest)


if __name__ == "__main__":
    unittest.main()
