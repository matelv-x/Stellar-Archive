#!/usr/bin/env python3
import argparse
from pathlib import Path

IMPORT_ANCHOR = "from http.server import SimpleHTTPRequestHandler"
GET_ANCHOR = "            request_path, get_vars = self.parse_get_vars()"
POST_ANCHOR = "            if self.path == '/do/shutdown':"
IMPORT_BLOCK = """# STELLAR_ARCHIVE_MAINTENANCE_IMPORT_BEGIN
from stellar_archive_maintenance import get_maintenance_controller, system_status
# STELLAR_ARCHIVE_MAINTENANCE_IMPORT_END"""
GET_BLOCK = """            # STELLAR_ARCHIVE_MAINTENANCE_GET_BEGIN
            if request_path == "/get/stellar_archive_system_status":
                self.send_json_response(system_status())
                return
            if request_path == "/get/stellar_archive_update":
                self.send_json_response(get_maintenance_controller().check())
                return
            if request_path == "/get/stellar_archive_addons":
                self.send_json_response(get_maintenance_controller().list_addons())
                return
            if request_path == "/get/stellar_archive_catalogue":
                self.send_json_response(get_maintenance_controller().catalogue_check())
                return
            # STELLAR_ARCHIVE_MAINTENANCE_GET_END

"""
POST_BLOCK = """            # STELLAR_ARCHIVE_MAINTENANCE_POST_BEGIN
            if self.path == '/do/stellar_archive_update_local':
                self.send_json_response(get_maintenance_controller().start_update(self, local=True))
                return
            if self.path == '/do/stellar_archive_update':
                self.send_json_response(get_maintenance_controller().start_update(self))
                return
            if self.path == '/do/stellar_archive_uninstall':
                self.send_json_response(get_maintenance_controller().start_uninstall(self))
                return
            if self.path == '/do/stellar_archive_addon_update':
                self.send_json_response(get_maintenance_controller().start_addon_update(self, data))
                return
            if self.path == '/do/stellar_archive_addon_install':
                self.send_json_response(get_maintenance_controller().start_addon_install(self, data))
                return
            if self.path == '/do/stellar_archive_addon_uninstall':
                self.send_json_response(get_maintenance_controller().start_addon_uninstall(self, data))
                return
            if self.path == '/do/stellar_archive_restart':
                self.send_json_response(get_maintenance_controller().restart_service(self))
                return
            # STELLAR_ARCHIVE_MAINTENANCE_POST_END

"""


def replace_marked_block(source, name, replacement):
    begin = "# STELLAR_ARCHIVE_MAINTENANCE_{}_BEGIN".format(name)
    end = "# STELLAR_ARCHIVE_MAINTENANCE_{}_END".format(name)
    if source.count(begin) != 1 or source.count(end) != 1:
        raise ValueError("expected exactly one marked block: {}".format(name))
    marker = source.index(begin)
    start = source.rfind("\n", 0, marker) + 1
    finish = source.index(end, marker) + len(end)
    return source[:start] + replacement.strip("\n") + source[finish:]


def patch(source):
    if "STELLAR_ARCHIVE_MAINTENANCE_" in source:
        source = replace_marked_block(source, "IMPORT", IMPORT_BLOCK)
        source = replace_marked_block(source, "GET", GET_BLOCK)
        source = replace_marked_block(source, "POST", POST_BLOCK)
        return source
    for anchor in (IMPORT_ANCHOR, GET_ANCHOR, POST_ANCHOR):
        if source.count(anchor) != 1:
            raise ValueError("expected exactly one anchor: {}".format(anchor))
    source = source.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + "\n" + IMPORT_BLOCK)
    source = source.replace(GET_ANCHOR, GET_ANCHOR + "\n\n" + GET_BLOCK.rstrip())
    source = source.replace(POST_ANCHOR, POST_BLOCK + POST_ANCHOR)
    return source


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = Path(args.file)
    updated = patch(path.read_text(encoding="utf-8"))
    if not args.check:
        path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
