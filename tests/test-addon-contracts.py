#!/usr/bin/env python3
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AddonContractTests(unittest.TestCase):
    def registry(self):
        return json.loads((ROOT / "matelv_addons.json").read_text(encoding="utf-8"))["addons"]

    def test_every_registered_addon_requires_surgical_uninstall_v2(self):
        addons = [addon for addon in self.registry() if not addon.get("update_only")]
        self.assertEqual(len(addons), 18)
        for addon in addons:
            with self.subTest(addon=addon["id"]):
                self.assertEqual(addon.get("maintenance_contract"), 1)
                self.assertEqual(addon.get("uninstall_contract"), 2)
                self.assertIsInstance(addon.get("uninstall"), dict)
                self.assertTrue(addon["uninstall"].get("argv"))

    def test_hardware_addons_are_private_and_default_to_led_only(self):
        addons = {addon["id"]: addon for addon in self.registry()}
        for addon_id in ("white-led-watcher", "first-boot-hardware-configurator"):
            self.assertEqual(addons[addon_id]["visibility"], "private")
            self.assertEqual(addons[addon_id]["platforms"], ["v4"])
        hardware = addons["first-boot-hardware-configurator"]
        self.assertEqual(hardware["install_options"][0]["default"], "led-only")

    def test_lamp_mode_detection_uses_only_owned_markers(self):
        lamp = next(addon for addon in self.registry() if addon["id"] == "lamp-mode")
        self.assertEqual(lamp["detect"], {"any": [
            {"path": "web/js/debug.js", "contains": "Lamp Mode controls"},
            {"path": "classes/web_server.py", "contains": "# LAMP_MODE_WEB_START"},
        ]})

    def test_dynamic_wormhole_detection_supports_legacy_and_current_installs(self):
        addon = next(addon for addon in self.registry() if addon["id"] == "dynamic-wormhole")
        self.assertEqual(addon["detect"], {"all": [
            {"path": "classes/StargateMilkyWay/wormhole_manager.py", "contains": "manual_dynamic_override"},
            {"path": "classes/web_server.py", "contains": "/do/dynamic_wormhole_on"},
            {"path": "config/milkyway-config.json", "contains": '"use_dynamic_wormhole"'},
        ]})

    def test_fan113_home_has_surgical_static_integration(self):
        addon = next(addon for addon in self.registry() if addon["id"] == "fan113-home")
        self.assertTrue(addon["restart_required"])
        self.assertEqual(addon["repository"], "matelv-x/FAN113-Home")
        self.assertIn("web/js/home_redirect.js", addon["archive_integration_files"])

    def test_alarm_clock_declares_every_archive_navigation_surface(self):
        addon = next(addon for addon in self.registry() if addon["id"] == "alarm-clock")
        self.assertIn("web/address_book.htm", addon["archive_integration_files"])
        self.assertIn("web/retro/js/navigation.js", addon["archive_integration_files"])

    def test_lan_discovery_declares_shared_status_manager(self):
        addon = next(addon for addon in self.registry() if addon["id"] == "lan-discovery")
        self.assertIn("classes/stargate_address_manager.py", addon["archive_integration_files"])

    def test_visual_volume_meter_preserves_shared_debug_page(self):
        addon = next(addon for addon in self.registry() if addon["id"] == "visual-volume-meter")
        self.assertFalse(addon["restart_required"])
        self.assertEqual(addon["archive_integration_files"], ["web/debug.htm"])
        self.assertEqual(addon["detect"]["all"][0]["contains"], "BEGIN STARGATE VISUAL VOLUME METER ADD-ON")

    def test_iris_lights_declares_iris_dependency_and_reapply_policy(self):
        addon = next(addon for addon in self.registry() if addon["id"] == "sg1-iris-lights")
        self.assertEqual(addon["depends_on"], ["sg1-iris"])
        self.assertTrue(addon["reapply_after_dependency_update"])
        self.assertIn("classes/web_server.py", addon["archive_integration_files"])


if __name__ == "__main__":
    unittest.main()
