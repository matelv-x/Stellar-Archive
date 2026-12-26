#!/usr/bin/env python3
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from stellar_archive_maintenance import StellarArchiveMaintenance


class Headers(dict):
    def get(self, key, default=None):
        return super().get(key, default)


class Handler:
    def __init__(self, same_origin=True):
        self.headers = Headers({"Host": "gate.local"})
        if same_origin:
            self.headers["Origin"] = "http://gate.local"


class TestController(StellarArchiveMaintenance):
    def __init__(self, config_path, release, assets):
        super().__init__(config_path)
        self.release = release
        self.assets = assets

    def latest_release(self):
        return dict(self.release)

    def _download(self, url, destination, progress_range=None, message="Downloading update"):
        if progress_range:
            self._set_update_progress("download", progress_range[1], message + " · 100%")
        shutil.copy2(self.assets[url], destination)


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.marker = self.root / "args.txt"
        package = self.root / "package"
        package.mkdir()
        installer = package / "install.sh"
        installer.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$@\" > '{}'\n".format(self.marker), encoding="utf-8")
        self.installed_config = self.root / "installed-config.json"
        with installer.open("a", encoding="utf-8") as script:
            script.write("if [ -f '{}' ]; then cp '{}' '{}'; fi\n".format(
                self.installed_config, self.installed_config, self.root / "config.json"))
        installer.chmod(0o755)
        self.zip_path = self.root / "release.zip"
        with zipfile.ZipFile(self.zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(installer, "sg1-v3-v4-stellar-archive-universal-v1.5.30/install.sh")
        digest = hashlib.sha256(self.zip_path.read_bytes()).hexdigest()
        self.sha_path = self.root / "release.zip.sha256"
        self.sha_path.write_text("{}  release.zip\n".format(digest), encoding="utf-8")
        self.cached = self.root / "cached-install.sh"
        self.cached.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$@\" > '{}'\n".format(self.root / "uninstall.txt"), encoding="utf-8")
        self.cached.chmod(0o755)
        self.config_path = self.root / "config.json"
        self.config_path.write_text(json.dumps({
            "version": "1.2.9",
            "platform": "v4",
            "target": "/tmp/example-web",
            "mode": "standalone",
            "repository": "example/archive",
            "installer": str(self.cached),
            "restart_service": "stargate-test.service",
        }), encoding="utf-8")
        updated = json.loads(self.config_path.read_text(encoding="utf-8"))
        updated["version"] = "1.5.30"
        self.installed_config.write_text(json.dumps(updated), encoding="utf-8")
        release = {"version": "1.5.30", "zip_name": "release.zip", "zip_url": "zip", "sha_url": "sha", "release_url": "https://example.invalid"}
        self.controller = TestController(self.config_path, release, {"zip": self.zip_path, "sha": self.sha_path})

    def tearDown(self):
        self.temp.cleanup()

    def wait(self):
        for _ in range(100):
            if self.controller.task.get("state") != "running":
                return
            time.sleep(0.02)
        self.fail("maintenance task did not complete")

    def test_release_notes_use_the_detected_release_tag(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["repository"] = "matelv-x/Stellar-Archive"
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "tag_name": "v1.5.30", "body": "## Changes\n- New release notes panel",
        }).encode()
        with mock.patch("stellar_archive_maintenance.urllib.request.urlopen", return_value=response) as fetch:
            self.assertEqual(self.controller.check()["update_notes"], ["New release notes panel"])
            self.assertEqual(self.controller.check()["update_notes"], ["New release notes panel"])
            self.assertEqual(fetch.call_count, 1)
            self.assertTrue(fetch.call_args.args[0].full_url.endswith("/tags/v1.5.30"))

    def test_verified_update_runs_platform_installer(self):
        result = self.controller.start_update(Handler())
        self.assertTrue(result["success"])
        self.wait()
        self.assertEqual(self.controller.task["state"], "complete")
        self.assertEqual(self.controller.task["phase"], "complete")
        self.assertEqual(self.controller.task["progress"], 100)
        self.assertEqual(self.controller.task["target_version"], "1.5.30")
        args = self.marker.read_text(encoding="utf-8").splitlines()
        self.assertEqual(args, ["--platform", "v4", "--target", "/tmp/example-web", "--replace", "standalone"])

    def test_local_update_verifies_checksum_without_accessing_github(self):
        local_zip = self.root / "sg1_v3_v4_stellar_archive_universal_1.5.30.zip"
        shutil.copyfile(self.zip_path, local_zip)
        with zipfile.ZipFile(local_zip, "a") as package:
            package.writestr("sg1-v3-v4-stellar-archive-universal-v1.5.30/VERSION", "1.5.30\n")
        checksum = local_zip.with_suffix(".zip.sha256")
        staged = {"version": "1.5.30", "zip_name": local_zip.name, "local_zip": local_zip, "release_url": ""}
        with mock.patch.object(self.controller, "local_release", return_value=staged), mock.patch.object(
            self.controller, "_copy_local_release_file", side_effect=lambda source, target, limit: shutil.copyfile(source, target)
        ), mock.patch.object(self.controller, "latest_release") as latest, mock.patch.object(
            self.controller, "_download"
        ) as download:
            checksum.write_text("{}  {}\n".format("0" * 64, local_zip.name))
            self.assertTrue(self.controller.start_update(Handler(), local=True)["success"])
            self.wait()
            self.assertEqual(self.controller.task["state"], "failed")
            self.assertIn("SHA-256", self.controller.task["message"])
            self.assertFalse(self.marker.exists())

            checksum.write_text("{}  {}\n".format(hashlib.sha256(local_zip.read_bytes()).hexdigest(), local_zip.name))
            self.assertTrue(self.controller.start_update(Handler(), local=True)["success"])
            self.wait()
            self.assertEqual(self.controller.task["state"], "complete", self.controller.task)
            latest.assert_not_called()
            download.assert_not_called()

    def test_update_fails_when_installer_records_the_old_version(self):
        self.installed_config.unlink()
        result = self.controller.start_update(Handler())
        self.assertTrue(result["success"])
        self.wait()
        self.assertEqual(self.controller.task["state"], "failed")
        self.assertIn("installer recorded version 1.2.9 instead of 1.5.30", self.controller.task["message"])

    def test_update_does_not_start_while_another_operation_holds_the_lock(self):
        self.assertTrue(self.controller.operation_lock.acquire(blocking=False))
        try:
            result = self.controller.start_update(Handler())
            self.assertFalse(result["success"])
            self.assertEqual(result["message"], "another maintenance operation is already running")
            self.assertEqual(self.controller.task["state"], "idle")
            self.assertFalse(self.marker.exists())
        finally:
            self.controller.operation_lock.release()

    def test_uninstall_does_not_start_while_another_operation_holds_the_lock(self):
        self.assertTrue(self.controller.operation_lock.acquire(blocking=False))
        try:
            result = self.controller.start_uninstall(Handler())
            self.assertFalse(result["success"])
            self.assertEqual(result["message"], "another maintenance operation is already running")
            self.assertEqual(self.controller.task["state"], "idle")
        finally:
            self.controller.operation_lock.release()

    def test_active_update_status_is_local_and_does_not_query_github(self):
        self.controller.task = {
            "state": "running",
            "action": "update",
            "phase": "download",
            "progress": 42,
            "target_version": "1.5.30",
            "release_url": "https://example.invalid/releases/tag/v1.5.30",
            "message": "Downloading",
        }
        self.controller.latest_release = mock.Mock(side_effect=AssertionError("GitHub must not be queried"))
        status = self.controller.check()
        self.assertTrue(status["success"])
        self.assertEqual(status["latest_version"], "1.5.30")
        self.assertTrue(status["update_available"])
        self.assertEqual(status["task"]["progress"], 42)
        self.controller.latest_release.assert_not_called()

    @mock.patch("stellar_archive_maintenance.urllib.request.urlopen")
    def test_large_download_uses_verified_parallel_ranges(self, urlopen):
        content = bytes(range(256)) * (40 * 1024)

        class Response(io.BytesIO):
            def __init__(self, payload, status, headers):
                super().__init__(payload)
                self.status = status
                self.headers = headers

            def getcode(self):
                return self.status

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        def response_for(request, timeout=0):
            range_header = request.get_header("Range")
            self.assertEqual(request.get_header("Accept-encoding"), "identity")
            self.assertEqual(timeout, 30)
            self.assertIsNotNone(range_header)
            start, end = (int(value) for value in range_header[6:].split("-", 1))
            return Response(
                content[start:end + 1],
                206,
                {"Content-Range": "bytes {}-{}/{}".format(start, end, len(content))},
            )

        urlopen.side_effect = response_for
        destination = self.root / "parallel.zip"
        controller = StellarArchiveMaintenance(self.config_path)
        controller._download("https://example.invalid/release.zip", destination, (5, 68), "Downloading test")
        self.assertEqual(destination.read_bytes(), content)
        ranges = [call.args[0].get_header("Range") for call in urlopen.call_args_list]
        self.assertEqual(ranges[0], "bytes=0-0")
        self.assertEqual(len(ranges), 5)
        self.assertEqual(controller.task["progress"], 68)
        self.assertIn("4 connections", controller.task["message"])

    @mock.patch("stellar_archive_maintenance.urllib.request.urlopen")
    def test_download_falls_back_when_ranges_are_unavailable(self, urlopen):
        content = b"fallback" * (1024 * 1024)

        class Response(io.BytesIO):
            status = 200

            def __init__(self, payload):
                super().__init__(payload)
                self.headers = {"Content-Length": str(len(payload))}

            def getcode(self):
                return self.status

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        urlopen.side_effect = [Response(content), Response(content)]
        destination = self.root / "fallback.zip"
        controller = StellarArchiveMaintenance(self.config_path)
        controller._download("https://example.invalid/release.zip", destination, (5, 68), "Downloading fallback")
        self.assertEqual(destination.read_bytes(), content)
        self.assertEqual(len(urlopen.call_args_list), 2)
        self.assertIsNotNone(urlopen.call_args_list[0].args[0].get_header("Range"))
        self.assertIsNone(urlopen.call_args_list[1].args[0].get_header("Range"))

    @mock.patch("stellar_archive_maintenance.urllib.request.urlopen")
    def test_latest_release_uses_public_redirect_without_github_api(self, urlopen):
        response = mock.MagicMock()
        response.geturl.return_value = "https://github.com/example/archive/releases/tag/v1.5.30"
        urlopen.return_value.__enter__.return_value = response
        release = StellarArchiveMaintenance(self.config_path).latest_release()
        self.assertEqual(release["version"], "1.5.30")
        self.assertEqual(
            release["zip_url"],
            "https://github.com/example/archive/releases/download/v1.5.30/sg1_v3_v4_stellar_archive_universal_1.5.30.zip",
        )
        self.assertEqual(release["sha_url"], release["zip_url"] + ".sha256")
        requested = urlopen.call_args.args[0]
        self.assertEqual(requested.full_url, "https://github.com/example/archive/releases/latest")
        self.assertNotIn("api.github.com", requested.full_url)

    @mock.patch("stellar_archive_maintenance.urllib.request.urlopen")
    def test_latest_release_rejects_redirect_outside_configured_repository(self, urlopen):
        response = mock.MagicMock()
        response.geturl.return_value = "https://example.invalid/releases/tag/v9.9.9"
        urlopen.return_value.__enter__.return_value = response
        with self.assertRaisesRegex(ValueError, "redirect is unavailable"):
            StellarArchiveMaintenance(self.config_path).latest_release()

    def test_uninstall_uses_cached_installer(self):
        result = self.controller.start_uninstall(Handler())
        self.assertTrue(result["success"])
        self.wait()
        args = (self.root / "uninstall.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(args, ["--platform", "v4", "--target", "/tmp/example-web", "--uninstall"])

    def test_cross_origin_is_rejected(self):
        result = self.controller.start_update(Handler(False))
        self.assertFalse(result["success"])

    def test_safari_json_post_without_origin_is_accepted(self):
        handler = Handler(False)
        handler.headers["Content-Type"] = "application/json; charset=UTF-8"
        self.assertTrue(self.controller.same_origin(handler))

    def test_explicit_foreign_origin_is_rejected_even_for_json(self):
        handler = Handler(False)
        handler.headers["Origin"] = "https://attacker.invalid"
        handler.headers["Content-Type"] = "application/json"
        handler.headers["X-Stellar-Archive-Request"] = "same-origin"
        handler.headers["Sec-Fetch-Site"] = "cross-site"
        self.assertFalse(self.controller.same_origin(handler))

    def test_proxy_mismatched_origin_accepts_marked_same_origin_json(self):
        handler = Handler(False)
        handler.headers["Host"] = "localhost:8080"
        handler.headers["Origin"] = "http://198.51.100.20"
        handler.headers["Content-Type"] = "application/json"
        handler.headers["X-Stellar-Archive-Request"] = "same-origin"
        handler.headers["Sec-Fetch-Site"] = "same-origin"
        self.assertTrue(self.controller.same_origin(handler))

    def test_opaque_mobile_origin_accepts_marked_same_origin_json(self):
        handler = Handler(False)
        handler.headers["Origin"] = "null"
        handler.headers["Content-Type"] = "application/json"
        handler.headers["X-Stellar-Archive-Request"] = "same-origin"
        self.assertTrue(self.controller.same_origin(handler))

    @mock.patch("stellar_archive_maintenance.subprocess.Popen")
    def test_restart_uses_only_configured_service(self, popen):
        result = self.controller.restart_service(Handler())
        self.assertTrue(result["success"])
        self.assertEqual(result["service"], "stargate-test.service")
        argv = popen.call_args.args[0]
        self.assertEqual(argv[-3:], ["systemctl", "restart", "stargate-test.service"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    @mock.patch("stellar_archive_maintenance.subprocess.Popen")
    def test_restart_rejects_unsafe_service_name(self, popen):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["restart_service"] = "stargate.service; reboot"
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        result = self.controller.restart_service(Handler())
        self.assertFalse(result["success"])
        popen.assert_not_called()

    def catalogue_fixture(self, revision):
        target = self.root / "catalogue-target"
        archive = target / "stellar-archive"
        (archive / "data").mkdir(parents=True, exist_ok=True)
        (archive / "assets").mkdir(parents=True, exist_ok=True)
        world = {
            "id": "fan-001-test", "name": "Test", "category": "fan",
            "storedAddress": [1, 2, 3, 4, 5, 6], "fullAddress": [1, 2, 3, 4, 5, 6, 1],
            "pointOfOrigin": 1, "visualAsset": "archive-concept-fan-001-test-v1.png",
        }
        payload = {"schemaVersion": 2, "catalogueRevision": revision, "count": 1, "worlds": [world]}
        data = json.dumps(payload, separators=(",", ":"))
        files = {
            "data/worlds.json": (json.dumps(payload, indent=2) + "\n").encode(),
            "data/worlds.js": ("window.STELLAR_ARCHIVE_DATA=" + data + ";\n").encode(),
            "world-styles.css": b".visual-fan-001-test{}\n",
            "thumbnail-sprite.css": b":root{--catalogue-sprite:url('assets/optimized/" + (b"a" * 64) + b".webp')}\n",
            "assets/archive-concept-fan-001-test-v1.png": b"fixture-image",
            "assets/optimized/" + ("a" * 64) + ".webp": b"fixture-sprite",
        }
        return target, archive, files

    @staticmethod
    def catalogue_manifest(revision, files):
        records = []
        for path, content in files.items():
            records.append({
                "path": path,
                "source": "payload/stellar-archive/" + path,
                "sha256": hashlib.sha256(content).hexdigest(),
                "size": len(content),
            })
        return {"schemaVersion": 1, "revision": revision, "files": records}

    def test_catalogue_sync_applies_verified_content_and_keeps_previous_files(self):
        target, archive, old_files = self.catalogue_fixture("2026-11-19.3")
        for relative, content in old_files.items():
            path = archive / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        _, _, new_files = self.catalogue_fixture("2026-11-19.4")
        manifest = self.catalogue_manifest("2026-11-19.4", new_files)
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config.update({
            "target": str(target),
            "catalogue_manifest_url": "https://example.invalid/catalogue/manifest.json",
            "catalogue_base_url": "https://example.invalid/",
            "catalogue_autostart": False,
        })
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        controller = StellarArchiveMaintenance(self.config_path)
        controller._read_verified_catalogue_manifest = lambda config: manifest
        controller._download_catalogue_file = lambda url, destination, size, digest: (
            destination.parent.mkdir(parents=True, exist_ok=True),
            destination.write_bytes(new_files[url.split("payload/stellar-archive/", 1)[1]]),
        )
        self.assertTrue(controller.sync_catalogue())
        installed = json.loads((archive / "data/worlds.json").read_text(encoding="utf-8"))
        self.assertEqual(installed["catalogueRevision"], "2026-11-19.4")
        state_root = target / ".stellar-archive-addon" / "catalogue-content"
        self.assertTrue((state_root / "previous" / "data/worlds.json").is_file())
        self.assertEqual(json.loads((state_root / "state.json").read_text(encoding="utf-8"))["revision"], "2026-11-19.4")
        self.assertEqual(controller.catalogue_check()["catalogue"]["records"], 1)

    def test_catalogue_manifest_requires_a_valid_ed25519_signature(self):
        openssl = shutil.which("openssl")
        if not openssl:
            self.skipTest("OpenSSL is unavailable")
        private_key = self.root / "test-private.pem"
        public_key = self.root / "test-public.pem"
        manifest = self.root / "manifest.json"
        signature = self.root / "manifest.sig"
        manifest.write_bytes(b'{"schemaVersion":1,"revision":"test","files":[]}\n')
        subprocess.run([openssl, "genpkey", "-algorithm", "Ed25519", "-out", str(private_key)], check=True)
        subprocess.run([openssl, "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)], check=True)
        subprocess.run([
            openssl, "pkeyutl", "-sign", "-inkey", str(private_key), "-rawin",
            "-in", str(manifest), "-out", str(signature),
        ], check=True)
        StellarArchiveMaintenance._verify_catalogue_manifest_signature(
            manifest.read_bytes(), signature.read_bytes(), public_key.read_bytes()
        )
        with self.assertRaisesRegex(ValueError, "verification failed"):
            StellarArchiveMaintenance._verify_catalogue_manifest_signature(
                manifest.read_bytes() + b" ", signature.read_bytes(), public_key.read_bytes()
            )

    def test_catalogue_sync_rejects_a_signed_older_revision(self):
        target, archive, installed_files = self.catalogue_fixture("2026-11-19.5")
        for relative, content in installed_files.items():
            path = archive / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        _, _, older_files = self.catalogue_fixture("2026-11-19.4")
        manifest = self.catalogue_manifest("2026-11-19.4", older_files)
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config.update({
            "target": str(target),
            "catalogue_manifest_url": "https://example.invalid/catalogue/manifest.json",
            "catalogue_signature_url": "https://example.invalid/catalogue/manifest.sig",
            "catalogue_base_url": "https://example.invalid/",
            "catalogue_autostart": False,
        })
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        controller = StellarArchiveMaintenance(self.config_path)
        controller._read_verified_catalogue_manifest = lambda config: manifest
        controller._download_catalogue_file = lambda *args: self.fail("rollback must stop before download")
        self.assertFalse(controller.sync_catalogue())
        self.assertIn("rollback rejected", controller.catalogue_status["message"])
        installed = json.loads((archive / "data/worlds.json").read_text(encoding="utf-8"))
        self.assertEqual(installed["catalogueRevision"], "2026-11-19.5")

    def test_catalogue_manifest_rejects_path_traversal(self):
        manifest = {
            "schemaVersion": 1,
            "revision": "bad",
            "files": [{"path": "../app.js", "source": "payload/stellar-archive/../app.js", "sha256": "0" * 64, "size": 1}],
        }
        with self.assertRaisesRegex(ValueError, "unsafe"):
            StellarArchiveMaintenance._validate_catalogue_manifest(manifest)


if __name__ == "__main__":
    unittest.main()
