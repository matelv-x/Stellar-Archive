"""Safe maintenance manager for installed matelv-x Stargate add-ons.

The manager never guesses a shell command.  It accepts only declarative
manifests from the installer-owned registry or a checkout whose origin is a
matelv-x GitHub repository.  Commands are argument arrays and are executed
without a shell.
"""

from __future__ import print_function

import json
import os
import re
import signal
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


REPOSITORY_RE = re.compile(
    r"^(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"matelv-x/([A-Za-z0-9_.-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)
ADDON_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
OPTION_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
ENV_NAME_RE = re.compile(r"^[A-Z_][A-Z0-9_]{0,63}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
MAX_BODY_BYTES = 4096
MAX_OUTPUT_CHARS = 1600


class MatelvAddonManager:
    def __init__(self, config_provider, operation_lock=None, registry_path=None):
        self.config_provider = config_provider
        self.operation_lock = operation_lock or threading.Lock()
        self.registry_path = Path(registry_path or Path(__file__).with_name("matelv_addons.json"))
        self.state_path = Path(__file__).with_name(".matelv-addon-state.json")
        self.task_lock = threading.Lock()
        self.tasks = {}
        self.remote_cache = {}
        self.update_notes_cache = {}

    def config(self):
        config = dict(self.config_provider())
        platform = config.get("platform")
        target = Path(config.get("target", "")).resolve()
        if platform == "v4":
            sg1_root = target.parent
        elif platform == "v3":
            sg1_root = target
        else:
            raise ValueError("unsupported configured platform")
        return {
            "platform": platform,
            "target": target,
            "sg1_root": sg1_root,
            "home_root": sg1_root.parent,
            "mode": config.get("mode", "standalone"),
        }

    def _refresh_archive_navigation(self, context):
        """Rebuild SG1_v4 Archive navigation after an add-on changes pages."""
        if context["platform"] != "v4":
            return False
        target = context["target"]
        state_dir = target / ".stellar-archive-addon"
        builder = state_dir / "updater" / "build_navigation.py"
        output = target / "stellar-archive" / "data" / "integration-nav.js"
        mode_file = state_dir / "current-mode"
        if not builder.is_file() or not output.parent.is_dir() or not mode_file.is_file():
            return False
        mode = mode_file.read_text(encoding="utf-8").strip()
        if mode not in ("original", "retro", "both", "standalone"):
            raise RuntimeError("Archive integration mode is invalid")
        temporary = output.with_name(output.name + ".tmp")
        command = [
            sys.executable,
            str(builder),
            "--target", str(target),
            "--mode", mode,
            "--output", str(temporary),
        ]
        home_routes = state_dir / "home-routes.json"
        if home_routes.is_file():
            command.extend(["--home-routes-file", str(home_routes)])
        result = self._run(command, timeout=30)
        if result.returncode:
            try:
                temporary.unlink()
            except OSError:
                pass
            detail = (result.stderr or result.stdout).strip()[-400:]
            raise RuntimeError("Archive navigation refresh failed: {}".format(detail or "unknown error"))
        os.replace(str(temporary), str(output))
        return True

    @staticmethod
    def _refresh_archive_managed_pages(context, manifest=None):
        """Accept verified add-on edits to Archive-managed navigation pages."""
        if context["platform"] != "v4":
            return 0
        target = context["target"]
        managed = target / ".stellar-archive-addon" / "managed"
        pairs = [
            (target / "address_book.htm", managed / "address_book.htm"),
            (target / "retro" / "address_book.html", managed / "retro-address_book.html"),
            (target / "retro" / "js" / "navigation.js", managed / "retro-navigation.js"),
            (target / "js" / "address_book.js", managed / "address_book.js"),
        ]
        declared = set((manifest or {}).get("archive_integration_files", []))
        if "classes/web_server.py" in declared:
            pairs.append((context["sg1_root"] / "classes" / "web_server.py", managed / "web_server.py"))
        if "classes/stargate_address_manager.py" in declared:
            pairs.append((
                context["sg1_root"] / "classes" / "stargate_address_manager.py",
                managed / "stargate_address_manager.py",
            ))
        original_navigation = managed / "original-nav-pages"
        if original_navigation.is_dir():
            for snapshot in original_navigation.glob("*.htm"):
                pairs.append((target / snapshot.name, snapshot))
        refreshed = 0
        for source, snapshot in pairs:
            if not source.is_file() or not snapshot.is_file():
                continue
            temporary = snapshot.with_name(snapshot.name + ".tmp")
            shutil.copyfile(str(source), str(temporary))
            os.replace(str(temporary), str(snapshot))
            refreshed += 1
        return refreshed

    def _registry(self):
        payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        if payload.get("schema") != 1 or not isinstance(payload.get("addons"), list):
            raise ValueError("invalid matelv-x add-on registry")
        result = {}
        for manifest in payload["addons"]:
            normalized = self._validate_manifest(manifest)
            result[normalized["id"]] = normalized
        return result

    @staticmethod
    def _validate_manifest(manifest):
        if not isinstance(manifest, dict):
            raise ValueError("add-on manifest must be an object")
        addon_id = str(manifest.get("id", ""))
        repository = str(manifest.get("repository", ""))
        if not ADDON_ID_RE.fullmatch(addon_id):
            raise ValueError("invalid add-on id")
        if not repository.lower().startswith("matelv-x/") or repository.count("/") != 1:
            raise ValueError("add-on repository must belong to matelv-x")
        if not manifest.get("name") or not isinstance(manifest.get("platforms"), list):
            raise ValueError("incomplete add-on manifest")
        visibility = manifest.get("visibility", "public")
        if visibility not in ("public", "private"):
            raise ValueError("invalid add-on visibility")
        update_only = manifest.get("update_only", False)
        if not isinstance(update_only, bool) or (update_only and (
                visibility != "private" or not manifest.get("install") or manifest.get("uninstall"))):
            raise ValueError("invalid update-only add-on manifest")
        manual_release = manifest.get("manual_release")
        if manual_release is not None:
            if (not isinstance(manual_release, dict)
                    or not SHA_RE.fullmatch(str(manual_release.get("revision", "")))
                    or not isinstance(manual_release.get("notes"), list)
                    or not 1 <= len(manual_release["notes"]) <= 6
                    or any(not isinstance(note, str) or not note.strip() or len(note) > 240
                           for note in manual_release["notes"])
                    or (not update_only and any(action in manifest for action in ("install", "uninstall")))):
                raise ValueError("invalid manual add-on release notes")
        dependencies = manifest.get("depends_on", [])
        if (not isinstance(dependencies, list)
                or any(not isinstance(item, str) or not ADDON_ID_RE.fullmatch(item)
                       for item in dependencies)
                or addon_id in dependencies
                or len(set(dependencies)) != len(dependencies)):
            raise ValueError("invalid add-on dependencies")
        if ("reapply_after_dependency_update" in manifest
                and not isinstance(manifest["reapply_after_dependency_update"], bool)):
            raise ValueError("invalid dependency reapply policy")
        install_options = manifest.get("install_options", [])
        if not isinstance(install_options, list) or len(install_options) > 8:
            raise ValueError("invalid install options")
        option_ids = set()
        option_envs = set()
        for option in install_options:
            if not isinstance(option, dict):
                raise ValueError("install option must be an object")
            option_id = option.get("id")
            label = option.get("label")
            env_name = option.get("env")
            choices = option.get("choices")
            default = option.get("default")
            if (not isinstance(option_id, str) or not OPTION_ID_RE.fullmatch(option_id)
                    or option_id in option_ids):
                raise ValueError("invalid install option id")
            if not isinstance(label, str) or not label.strip() or len(label) > 80:
                raise ValueError("invalid install option label")
            if (not isinstance(env_name, str) or not ENV_NAME_RE.fullmatch(env_name)
                    or env_name in option_envs):
                raise ValueError("invalid install option environment")
            if not isinstance(choices, list) or not 2 <= len(choices) <= 12:
                raise ValueError("invalid install option choices")
            values = set()
            for choice in choices:
                if (not isinstance(choice, dict)
                        or not isinstance(choice.get("value"), str)
                        or not choice["value"] or len(choice["value"]) > 80
                        or choice["value"] in values
                        or not isinstance(choice.get("label"), str)
                        or not choice["label"].strip() or len(choice["label"]) > 80):
                    raise ValueError("invalid install option choice")
                values.add(choice["value"])
            if default not in values:
                raise ValueError("install option default must match a choice")
            option_ids.add(option_id)
            option_envs.add(env_name)
        for action in ("install", "uninstall"):
            value = manifest.get(action)
            if value is None:
                continue
            if not isinstance(value, dict) or not isinstance(value.get("argv"), list) or not value["argv"]:
                raise ValueError("{} command must be an argument array".format(action))
            if any(not isinstance(item, str) or not item for item in value["argv"]):
                raise ValueError("{} command contains an invalid argument".format(action))
            command_env = value.get("env", {})
            if not isinstance(command_env, dict) or any(
                not isinstance(key, str) or not key or not isinstance(item, str)
                for key, item in command_env.items()
            ):
                raise ValueError("{} command contains an invalid environment".format(action))
        return dict(manifest)

    @staticmethod
    def _repo_from_remote(remote):
        match = REPOSITORY_RE.fullmatch(str(remote).strip())
        return "matelv-x/{}".format(match.group(1)) if match else None

    @staticmethod
    def _run(command, cwd=None, timeout=30, env=None):
        process_env = os.environ.copy()
        process_env.update({"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"})
        if env:
            process_env.update(env)
        if os.name == "posix" and command[:1] == ["git"]:
            # A timed-out Git parent can leave its SSH transfer alive.
            with subprocess.Popen(command, cwd=str(cwd) if cwd else None,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=process_env, start_new_session=True) as proc:
                try:
                    out, err = proc.communicate(timeout=timeout)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.communicate()
                    raise
                return subprocess.CompletedProcess(command, proc.returncode, out, err)
        return subprocess.run(
            command,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=process_env,
        )

    def _checkout_map(self, home_root):
        result = {}
        if not home_root.is_dir():
            return result
        for candidate in home_root.iterdir():
            if not candidate.is_dir() or not (candidate / ".git").is_dir():
                continue
            remote = self._run(["git", "-C", str(candidate), "remote", "get-url", "origin"], timeout=5)
            if remote.returncode:
                continue
            repository = self._repo_from_remote(remote.stdout)
            if repository:
                result.setdefault(repository.lower(), {"path": candidate, "origin": remote.stdout.strip()})
        return result

    def _manifests(self, checkouts):
        manifests = self._registry()
        for repository_key, checkout in checkouts.items():
            path = checkout["path"] / "stargate-addon.json"
            if not path.is_file():
                continue
            try:
                manifest = self._validate_manifest(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            if manifest["repository"].lower() != repository_key:
                continue
            registered = manifests.get(manifest["id"])
            # Update-only permissions and their installer are controlled by the shipped registry.
            if (registered or {}).get("update_only") or manifest.get("update_only"):
                continue
            if registered:
                merged = dict(registered)
                merged.update(manifest)
                # Repository visibility is an Archive catalogue policy.  A
                # checkout must not be able to turn a registered private
                # add-on into a public one or redefine which installer
                # environment variables its browser choices may control.
                merged["visibility"] = registered.get("visibility", "public")
                merged["install_options"] = registered.get("install_options", [])
                if "manual_release" in registered:
                    merged["manual_release"] = registered["manual_release"]
                    merged.pop("install", None)
                    merged.pop("uninstall", None)
                manifest = self._validate_manifest(merged)
            manifests[manifest["id"]] = manifest
        return manifests

    def _state(self):
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError, json.JSONDecodeError):
            return {}

    def _write_state(self, value):
        temporary = self.state_path.with_name(self.state_path.name + ".tmp")
        temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(str(temporary), str(self.state_path))

    @staticmethod
    def _expand(value, context):
        allowed = {
            "sg1_root": str(context["sg1_root"]),
            "web_root": str(context["sg1_root"] / "web"),
            "home_root": str(context["home_root"]),
        }
        output = str(value)
        for key, replacement in allowed.items():
            output = output.replace("{" + key + "}", replacement)
        if "{" in output or "}" in output:
            raise ValueError("unsupported command placeholder")
        return output

    def _path_rule_matches(self, rule, context):
        if not isinstance(rule, dict) or not rule.get("path"):
            return False
        path = Path(self._expand(rule["path"], context))
        if not path.is_absolute():
            path = context["sg1_root"] / path
        if not path.exists():
            return False
        contains = rule.get("contains")
        if contains is None:
            return True
        if not path.is_file() or path.stat().st_size > 5 * 1024 * 1024:
            return False
        try:
            return str(contains) in path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False

    def _is_installed(self, manifest, context):
        detection = manifest.get("detect", {})
        all_rules = detection.get("all", [])
        any_rules = detection.get("any", [])
        if not all_rules and not any_rules:
            return False
        if all_rules and not all(self._path_rule_matches(rule, context) for rule in all_rules):
            return False
        if any_rules and not any(self._path_rule_matches(rule, context) for rule in any_rules):
            return False
        return True

    def _local_revision(self, checkout):
        if not checkout:
            return None
        result = self._run(["git", "-C", str(checkout["path"]), "rev-parse", "HEAD"], timeout=5)
        value = result.stdout.strip().lower()
        return value if result.returncode == 0 and SHA_RE.fullmatch(value) else None

    def _checkout_is_clean(self, checkout):
        if not checkout:
            return False
        result = self._run(
            ["git", "-C", str(checkout["path"]), "status", "--porcelain", "--untracked-files=all"],
            timeout=10,
        )
        return result.returncode == 0 and not result.stdout.strip()

    def _cached_checkout(self, context, addon_id, expected_repository):
        path = context["target"] / ".stellar-archive-addon" / "addon-packages" / addon_id
        if not (path / ".git").is_dir():
            return None
        remote = self._run(["git", "-C", str(path), "remote", "get-url", "origin"], timeout=5)
        if remote.returncode:
            return None
        repository = self._repo_from_remote(remote.stdout)
        if not repository or repository.lower() != expected_repository.lower():
            return None
        return {"path": path, "origin": remote.stdout.strip()}

    def _clone_local_checkout(self, source, destination):
        result = self._run(
            ["git", "clone", "--depth", "1", "--no-hardlinks", str(source["path"]), str(destination)],
            timeout=60,
        )
        if result.returncode:
            return result
        return self._run(
            ["git", "-C", str(destination), "remote", "set-url", "origin", source["origin"]],
            timeout=5,
        )

    def _cache_verified_checkout(self, context, addon_id, checkout):
        cache_root = context["target"] / ".stellar-archive-addon" / "addon-packages"
        cache_root.mkdir(parents=True, exist_ok=True)
        destination = cache_root / addon_id
        temporary = cache_root / (addon_id + ".tmp")
        shutil.rmtree(str(temporary), ignore_errors=True)
        result = self._clone_local_checkout(checkout, temporary)
        if result.returncode:
            shutil.rmtree(str(temporary), ignore_errors=True)
            raise RuntimeError("could not cache the verified maintenance package")
        shutil.rmtree(str(destination), ignore_errors=True)
        os.replace(str(temporary), str(destination))

    def _repository_transport(self, repository, checkout):
        """Use an optional repository-scoped, read-only deployment identity.

        Credentials live outside the served web tree. Public repositories and
        installations without an identity retain their existing transport.
        No personal token, global Git setting, or unchecked host key is used.
        """
        origin = checkout["origin"] if checkout else "https://github.com/{}.git".format(repository)
        if self._repo_from_remote("https://github.com/{}.git".format(repository)) != repository:
            raise ValueError("invalid repository for scoped Git transport")
        directory = (self.config()["home_root"] / ".config" / "stellar-archive"
                     / "git-ssh" / repository.split("/", 1)[1])
        key = directory / "id_ed25519"
        hosts = directory / "known_hosts"
        if not key.exists() and not hosts.exists():
            return origin, {}
        if (not key.is_file() or key.is_symlink() or not hosts.is_file()
                or hosts.is_symlink() or key.stat().st_mode & 0o077):
            raise ValueError("scoped Git SSH identity is incomplete or has unsafe permissions")
        command = ["ssh", "-F", "/dev/null", "-i", str(key),
                   "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
                   "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                   "-o", "UserKnownHostsFile=" + str(hosts),
                   "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=10"]
        return "git@github.com:{}.git".format(repository), {
            "GIT_SSH_COMMAND": " ".join(shlex.quote(part) for part in command),
        }

    def _has_scoped_repository_access(self, repository):
        """Return true only for a complete, safely permissioned identity."""
        directory = (self.config()["home_root"] / ".config" / "stellar-archive"
                     / "git-ssh" / repository.split("/", 1)[1])
        key = directory / "id_ed25519"
        hosts = directory / "known_hosts"
        try:
            return (key.is_file() and not key.is_symlink()
                    and hosts.is_file() and not hosts.is_symlink()
                    and not key.stat().st_mode & 0o077)
        except OSError:
            return False

    def _remote_revision(self, repository, checkout):
        now = time.time()
        cached = self.remote_cache.get(repository.lower())
        cache_seconds = 300 if cached and cached[1] else 5
        if cached and now - cached[0] < cache_seconds:
            return cached[1], cached[2]
        origin, transport_env = self._repository_transport(repository, checkout)
        result = None
        for attempt in range(3):
            result = self._run(["git", "ls-remote", origin, "HEAD"], timeout=20, env=transport_env)
            diagnostic = (result.stderr or result.stdout).lower()
            transient_dns = (
                "could not resolve host" in diagnostic
                or "temporary failure in name resolution" in diagnostic
            )
            if result.returncode == 0 or not transient_dns or attempt == 2:
                break
            time.sleep(0.25 * (attempt + 1))
        value = result.stdout.split()[0].lower() if result.returncode == 0 and result.stdout.split() else ""
        revision = value if SHA_RE.fullmatch(value) else None
        error = "" if revision else ((result.stderr or result.stdout).strip()[-400:] or "repository access unavailable")
        self.remote_cache[repository.lower()] = (now, revision, error)
        return revision, error

    def _private_update_notes(self, manifest, revision):
        origin, transport_env = self._repository_transport(manifest["repository"], None)
        if not transport_env:
            return None
        with tempfile.TemporaryDirectory(prefix="matelv-addon-notes-") as directory:
            clone = self._run(["git", "clone", "--depth", "1", "--filter=blob:none",
                               "--no-checkout", origin, directory], timeout=20, env=transport_env)
            if clone.returncode:
                return None
            head = self._run(["git", "rev-parse", "HEAD"], cwd=directory, timeout=5)
            if head.returncode or head.stdout.strip() != revision:
                return None
            data = self._run(["git", "show", "HEAD:stargate-addon.json"], cwd=directory,
                             timeout=10, env=transport_env)
            return json.loads(data.stdout) if data.returncode == 0 and len(data.stdout) <= 32768 else None

    def _update_notes(self, manifest, revision):
        repository = manifest["repository"]
        cached = self.update_notes_cache.get(repository)
        if cached and cached[0] == revision and time.monotonic() - cached[1] < 300:
            return cached[2]
        notes = []
        if self._repo_from_remote("https://github.com/{}.git".format(repository)) == repository:
            try:
                data = None
                if manifest.get("visibility", "public") == "public":
                    url = "https://raw.githubusercontent.com/{}/{}/stargate-addon.json".format(repository, revision)
                    with urlopen(url, timeout=3) as response:
                        data = json.loads(response.read(32769))
                elif manifest.get("visibility") == "private" and not manifest.get("manual_release"):
                    data = self._private_update_notes(manifest, revision)
                if (isinstance(data, dict) and data.get("id") == manifest["id"]
                        and data.get("repository", "").lower() == repository.lower()
                        and isinstance(data.get("update_notes"), list)):
                    notes = [note.strip()[:240] for note in data["update_notes"][:6]
                             if isinstance(note, str) and note.strip()]
            except (OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired):
                pass
        self.update_notes_cache[repository] = (revision, time.monotonic(), notes)
        return notes

    def list_addons(self, check_remote=True):
        context = self.config()
        checkouts = self._checkout_map(context["home_root"])
        saved_state = self._state()
        platform_manifests = [
            manifest for manifest in self._manifests(checkouts).values()
            if context["platform"] in manifest["platforms"]
        ]
        installed_by_id = {
            manifest["id"]: self._is_installed(manifest, context)
            for manifest in platform_manifests
        }
        visible_manifests = [
            manifest for manifest in platform_manifests
            if (installed_by_id[manifest["id"]]
                or (not manifest.get("manual_release")
                    and (manifest.get("visibility", "public") != "private"
                         or self._has_scoped_repository_access(manifest["repository"]))))
        ]
        current_by_id = {}
        for manifest in visible_manifests:
            addon_id = manifest["id"]
            if installed_by_id[addon_id]:
                checkout = checkouts.get(manifest["repository"].lower())
                current_by_id[addon_id] = (
                    saved_state.get(addon_id, {}).get("revision") or self._local_revision(checkout)
                )
        remote_results = {}
        notes_by_id = {}
        update_enabled = {
            manifest["id"]: bool(manifest.get("update_only") and installed_by_id[manifest["id"]]
                                 and self._has_scoped_repository_access(manifest["repository"]))
            for manifest in visible_manifests
        }
        remote_manifests = [manifest for manifest in visible_manifests
                            if not manifest.get("manual_release") or update_enabled[manifest["id"]]]
        if check_remote and remote_manifests:
            workers = min(2, len(remote_manifests))
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {
                    executor.submit(
                        self._remote_revision,
                        manifest["repository"],
                        checkouts.get(manifest["repository"].lower()),
                    ): manifest["repository"]
                    for manifest in remote_manifests
                }
                for future in as_completed(futures):
                    repository = futures[future]
                    try:
                        remote_results[repository.lower()] = future.result()
                    except Exception as error:
                        remote_results[repository.lower()] = (None, str(error))
                note_futures = {}
                for manifest in visible_manifests:
                    addon_id = manifest["id"]
                    current = current_by_id.get(addon_id)
                    latest, _ = remote_results.get(manifest["repository"].lower(), (None, ""))
                    if current and latest and current != latest and SHA_RE.fullmatch(latest):
                        note_futures[executor.submit(self._update_notes, manifest, latest)] = addon_id
                for future in as_completed(note_futures):
                    notes_by_id[note_futures[future]] = future.result()
        names_by_id = {manifest["id"]: manifest["name"] for manifest in visible_manifests}
        installed_addons = []
        available_addons = []
        for manifest in visible_manifests:
            checkout = checkouts.get(manifest["repository"].lower())
            installed = installed_by_id[manifest["id"]]
            missing_dependencies = [
                dependency for dependency in manifest.get("depends_on", [])
                if not installed_by_id.get(dependency, False)
            ]
            installed_dependents = [
                candidate["name"] for candidate in platform_manifests
                if installed_by_id.get(candidate["id"], False)
                and manifest["id"] in candidate.get("depends_on", [])
            ]
            current = current_by_id.get(manifest["id"])
            latest = None
            error = ""
            manual_release = None if update_enabled[manifest["id"]] else manifest.get("manual_release")
            if manual_release:
                latest = manual_release["revision"]
            elif check_remote:
                latest, error = remote_results.get(manifest["repository"].lower(), (None, "update check unavailable"))
            task = dict(self.tasks.get(manifest["id"], {"state": "idle", "message": "Ready"}))
            changes_url = ""
            if current and latest and current != latest and SHA_RE.fullmatch(latest):
                path = ("compare/{}...{}".format(current, latest) if SHA_RE.fullmatch(current)
                        else "commit/{}".format(latest))
                changes_url = "https://github.com/{}/{}".format(manifest["repository"], path)
            item = {
                "id": manifest["id"],
                "name": manifest["name"],
                "repository": manifest["repository"],
                "repository_url": "https://github.com/{}".format(manifest["repository"]),
                "current_revision": current[:12] if current else None,
                "latest_revision": latest[:12] if latest else None,
                "installed": installed,
                "update_available": None if manual_release or not installed or not current or not latest else current != latest,
                "check_error": error,
                "update_notes": notes_by_id.get(manifest["id"], []),
                "manual_release": ({
                    "notes": manual_release["notes"],
                    "url": "https://github.com/{}/commit/{}".format(manifest["repository"], latest),
                } if manual_release else None),
                "changes_url": changes_url,
                "can_install": (not installed and not missing_dependencies
                                and bool(manifest.get("install")) and bool(manifest.get("uninstall"))),
                "can_update": (installed and not missing_dependencies and bool(manifest.get("install"))
                               and (not manifest.get("update_only") or update_enabled[manifest["id"]])),
                "can_uninstall": (installed and not installed_dependents
                                  and bool(manifest.get("uninstall"))),
                "depends_on": list(manifest.get("depends_on", [])),
                "dependency_names": [
                    names_by_id.get(dependency, dependency)
                    for dependency in manifest.get("depends_on", [])
                ],
                "missing_dependencies": missing_dependencies,
                "missing_dependency_names": [
                    names_by_id.get(dependency, dependency)
                    for dependency in missing_dependencies
                ],
                "installed_dependents": installed_dependents,
                "restart_required": bool(manifest.get("restart_required", True)),
                "install_options": [
                    {
                        "id": option["id"],
                        "label": option["label"],
                        "default": option["default"],
                        "choices": [dict(choice) for choice in option["choices"]],
                    }
                    for option in manifest.get("install_options", [])
                ],
                "task": task,
            }
            (installed_addons if installed else available_addons).append(item)
        installed_addons.sort(key=lambda item: item["name"].lower())
        available_addons.sort(key=lambda item: item["name"].lower())
        return {"success": True, "addons": installed_addons, "available": available_addons}

    @staticmethod
    def _read_request(handler):
        try:
            length = int(handler.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            length = 0
        if length < 2 or length > MAX_BODY_BYTES:
            raise ValueError("invalid request size")
        payload = json.loads(handler.rfile.read(length).decode("utf-8"))
        addon_id = payload.get("id") if isinstance(payload, dict) else None
        if not isinstance(addon_id, str) or not ADDON_ID_RE.fullmatch(addon_id):
            raise ValueError("invalid add-on id")
        return payload

    @staticmethod
    def _install_option_env(manifest, action, payload):
        supplied = payload.get("options", {}) if isinstance(payload, dict) else {}
        if not isinstance(supplied, dict):
            raise ValueError("install options must be an object")
        definitions = manifest.get("install_options", [])
        if action != "install":
            if supplied:
                raise ValueError("install options are supported only during installation")
            return {}
        known = {option["id"]: option for option in definitions}
        unknown = sorted(set(supplied) - set(known))
        if unknown:
            raise ValueError("unsupported install option: {}".format(", ".join(unknown)))
        missing = [option["id"] for option in definitions if option["id"] not in supplied]
        if missing:
            raise ValueError("missing install option: {}".format(", ".join(missing)))
        result = {}
        for option_id, value in supplied.items():
            if not isinstance(value, str):
                raise ValueError("invalid value for install option {}".format(option_id))
            option = known[option_id]
            allowed = {choice["value"] for choice in option["choices"]}
            if value not in allowed:
                raise ValueError("invalid value for install option {}".format(option_id))
            result[option["env"]] = value
        return result

    def start(self, handler, action, same_origin, payload=None):
        if not same_origin(handler):
            return {"success": False, "message": "same-origin request required"}
        if action not in ("install", "update", "uninstall"):
            return {"success": False, "message": "unsupported add-on action"}
        operation_acquired = False
        task_created = False
        try:
            if payload is None:
                request_payload = self._read_request(handler)
            else:
                request_payload = payload
                addon_id = request_payload.get("id") if isinstance(request_payload, dict) else None
                if not isinstance(addon_id, str) or not ADDON_ID_RE.fullmatch(addon_id):
                    raise ValueError("invalid add-on id")
            addon_id = request_payload["id"]
            context = self.config()
            checkouts = self._checkout_map(context["home_root"])
            manifests = self._manifests(checkouts)
            manifest = manifests.get(addon_id)
            if not manifest or context["platform"] not in manifest["platforms"]:
                raise ValueError("unknown add-on")
            installed = self._is_installed(manifest, context)
            if manifest.get("update_only") and action != "update":
                raise ValueError("only updates are supported for this add-on")
            if (manifest.get("visibility", "public") == "private"
                    and action in ("install", "update")
                    and not self._has_scoped_repository_access(manifest["repository"])):
                raise ValueError("private add-on is not available on this gate")
            if action in ("update", "uninstall") and not installed:
                raise ValueError("add-on is not installed")
            if action == "install" and installed:
                raise ValueError("add-on is already installed")
            if action in ("install", "update"):
                missing_dependencies = [
                    dependency for dependency in manifest.get("depends_on", [])
                    if dependency not in manifests
                    or not self._is_installed(manifests[dependency], context)
                ]
                if missing_dependencies:
                    raise ValueError("install required add-on(s) first: {}".format(
                        ", ".join(missing_dependencies)))
            if action == "uninstall":
                installed_dependents = [
                    candidate["name"] for candidate in manifests.values()
                    if addon_id in candidate.get("depends_on", [])
                    and self._is_installed(candidate, context)
                ]
                if installed_dependents:
                    raise ValueError("uninstall dependent add-on(s) first: {}".format(
                        ", ".join(sorted(installed_dependents))))
            if action == "install" and not manifest.get("uninstall"):
                raise ValueError("installation is blocked until a safe uninstall procedure is available")
            command = manifest.get("install" if action in ("install", "update") else "uninstall")
            if not command:
                raise ValueError("{} is not supported safely for this add-on".format(action))
            option_env = self._install_option_env(manifest, action, request_payload)
            checkout = checkouts.get(manifest["repository"].lower())
            with self.task_lock:
                if any(task.get("state") == "running" for task in self.tasks.values()):
                    raise ValueError("another add-on maintenance task is already running")
                operation_acquired = self.operation_lock.acquire(blocking=False)
                if not operation_acquired:
                    raise ValueError("another maintenance operation is already running")
                self.tasks[addon_id] = {
                    "state": "running",
                    "action": action,
                    "phase": "prepare",
                    "progress": 5,
                    "message": "Preparing {}".format(action),
                }
                task_created = True
            thread = threading.Thread(
                target=self._run_action,
                args=(addon_id, action, manifest, context, checkout, True, option_env),
                name="matelv-addon-{}-{}".format(addon_id, action),
            )
            thread.daemon = True
            thread.start()
            operation_acquired = False
            return {"success": True, "message": "{} started".format(action.capitalize()), "task": dict(self.tasks[addon_id])}
        except Exception as error:
            if operation_acquired:
                self.operation_lock.release()
            if task_created and self.tasks.get(addon_id, {}).get("state") == "running":
                self.tasks.pop(addon_id, None)
            return {"success": False, "message": str(error)}

    def _dependency_packages(self, addon_id, context):
        """Resolve installed dependents to the exact package revision we installed."""
        checkouts = self._checkout_map(context["home_root"])
        manifests = self._manifests(checkouts)
        state = self._state()
        packages = []
        for dependent in manifests.values():
            if (addon_id not in dependent.get("depends_on", [])
                    or not dependent.get("reapply_after_dependency_update", False)
                    or not self._is_installed(dependent, context)):
                continue
            revision = state.get(dependent["id"], {}).get("revision")
            if not revision or not SHA_RE.fullmatch(revision):
                raise RuntimeError(
                    "{} is installed but has no verified package revision; update it through Stellar Archive first".format(
                        dependent["name"]))
            checkout = None
            for candidate in (
                self._cached_checkout(context, dependent["id"], dependent["repository"]),
                checkouts.get(dependent["repository"].lower()),
            ):
                if (candidate and self._local_revision(candidate) == revision
                        and self._checkout_is_clean(candidate)):
                    checkout = candidate
                    break
            if not checkout:
                raise RuntimeError(
                    "the verified {} package is unavailable; refusing to update its dependency".format(
                        dependent["name"]))
            contract_path = checkout["path"] / "stargate-addon.json"
            if not contract_path.is_file():
                raise RuntimeError("{} has no cached maintenance contract".format(dependent["name"]))
            contract = self._validate_manifest(json.loads(contract_path.read_text(encoding="utf-8")))
            if (contract.get("maintenance_contract") != 1
                    or contract.get("uninstall_contract") != 2
                    or contract["id"] != dependent["id"]
                    or contract["repository"].lower() != dependent["repository"].lower()):
                raise RuntimeError("{} cached maintenance contract is invalid".format(dependent["name"]))
            merged = dict(dependent)
            merged.update(contract)
            packages.append({
                "id": dependent["id"],
                "name": dependent["name"],
                "manifest": self._validate_manifest(merged),
                "checkout": checkout,
                "revision": revision,
            })
        packages.sort(key=lambda package: package["name"].lower())
        return packages

    def _run_dependency_command(self, package, action, context):
        command_spec = package["manifest"].get(
            "install" if action == "install" else "uninstall")
        if not command_spec:
            raise RuntimeError("{} has no safe {} command".format(package["name"], action))
        argv = [self._expand(part, context) for part in command_spec["argv"]]
        if argv[0].startswith("./"):
            executable = package["checkout"]["path"] / argv[0][2:]
            if not executable.is_file():
                raise RuntimeError("{} {} command is missing".format(package["name"], action))
            executable.chmod(executable.stat().st_mode | 0o100)
            argv[0] = str(executable)
        command_env = {
            str(key): self._expand(value, context)
            for key, value in command_spec.get("env", {}).items()
        }
        command_env["STARGATE_ADDON_NO_RESTART"] = "1"
        return self._run(
            argv,
            cwd=package["checkout"]["path"],
            timeout=int(command_spec.get("timeout", 900)),
            env=command_env,
        )

    def _suspend_dependents(self, addon_id, context):
        packages = self._dependency_packages(addon_id, context)
        suspended = []
        for package in packages:
            self.tasks[addon_id] = {
                "state": "running", "action": "update", "phase": "dependencies", "progress": 60,
                "message": "Temporarily removing {}".format(package["name"]),
            }
            result = self._run_dependency_command(package, "uninstall", context)
            if result.returncode:
                rollback_failures = self._resume_dependents(addon_id, context, suspended)
                detail = (result.stderr or result.stdout).strip()[-MAX_OUTPUT_CHARS:]
                suffix = " Rollback failed for: {}.".format(", ".join(rollback_failures)) if rollback_failures else ""
                raise RuntimeError("could not safely remove {}: {}{}".format(
                    package["name"], detail or "unknown error", suffix))
            state = self._state()
            state.pop(package["id"], None)
            self._write_state(state)
            suspended.append(package)
        return suspended

    def _resume_dependents(self, addon_id, context, packages):
        failures = []
        for package in packages:
            self.tasks[addon_id] = {
                "state": "running", "action": "update", "phase": "dependencies", "progress": 90,
                "message": "Reapplying {}".format(package["name"]),
            }
            result = self._run_dependency_command(package, "install", context)
            if result.returncode:
                failures.append(package["name"])
                continue
            state = self._state()
            state[package["id"]] = {
                "repository": package["manifest"]["repository"],
                "revision": package["revision"],
            }
            self._write_state(state)
            self._refresh_archive_managed_pages(context, package["manifest"])
        return failures

    def _staged_home(self, context, manifest, checkout, origin, destination):
        # Never accept a staged tree based on a local label alone.
        if manifest["repository"] != "matelv-x/FAN113-Home":
            return None
        directory = context["home_root"] / "sg1-backups/stellar-home-download"
        # The staging directory opts this gate into LAN-only delivery of the scene.
        # Other gates keep their existing GitHub download workflow.
        if not directory.exists() and not directory.is_symlink():
            return None
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("FAN113 Home staging must be a local directory.")
        bundle = directory / "home.bundle"
        if not bundle.is_file() or bundle.is_symlink():
            raise RuntimeError("Stage a verified FAN113 Home bundle on the gate before starting maintenance.")
        repository = manifest["repository"]
        self.remote_cache.pop(repository.lower(), None)
        latest, error = self._remote_revision(repository, checkout)
        if not latest or error:
            raise RuntimeError("Cannot confirm the staged FAN113 Home revision on GitHub. Please retry.")
        refs = self._run(["git", "bundle", "list-heads", str(bundle), "refs/heads/main"], timeout=10)
        if refs.returncode or refs.stdout.split() != [latest, "refs/heads/main"]:
            raise RuntimeError("The staged FAN113 Home bundle does not match the current GitHub revision.")
        result = self._run(["git", "-c", "fetch.fsckObjects=true", "clone", "--no-checkout",
                            "--branch", "main", str(bundle), str(destination)], timeout=120)
        if result.returncode:
            raise RuntimeError("Could not verify the staged FAN113 Home package")
        head = self._run(["git", "rev-parse", "HEAD"], cwd=destination, timeout=10)
        if head.returncode or head.stdout.strip() != latest:
            raise RuntimeError("Staged revision changed during verification")
        result = self._run(["git", "checkout", "--detach", latest], cwd=destination, timeout=60)
        if result.returncode:
            raise RuntimeError("Could not prepare the staged FAN113 Home revision")
        return self._run(["git", "remote", "set-url", "origin", origin], cwd=destination, timeout=5)

    def _run_action(self, addon_id, action, manifest, context, checkout,
                    operation_acquired=False, option_env=None):
        temp = None
        acquired = operation_acquired
        try:
            if not acquired:
                acquired = self.operation_lock.acquire(timeout=1)
            if not acquired:
                raise RuntimeError("another maintenance operation is already running")
            temp = tempfile.mkdtemp(prefix="matelv-addon-{}-".format(action))
            origin, transport_env = self._repository_transport(manifest["repository"], checkout)
            clone = Path(temp) / "repository"
            latest_revision = None
            local_source = None
            if action == "uninstall":
                self.tasks[addon_id] = {
                    "state": "running", "action": action, "phase": "download", "progress": 20,
                    "message": "Checking the latest uninstall procedure",
                }
                # Catalogue results may be cached for display, but removal
                # must always resolve GitHub again at operation time.
                self.remote_cache.pop(manifest["repository"].lower(), None)
                latest_revision, remote_error = self._remote_revision(manifest["repository"], checkout)
                if latest_revision:
                    for candidate in (
                        self._cached_checkout(context, addon_id, manifest["repository"]),
                        checkout,
                    ):
                        if candidate and self._repo_from_remote(candidate["origin"]) and self._local_revision(candidate) == latest_revision:
                            local_source = candidate
                            break
            if local_source:
                self.tasks[addon_id]["message"] = "Using the current verified uninstall procedure"
                cloned = self._clone_local_checkout(local_source, clone)
            else:
                self.tasks[addon_id] = {
                    "state": "running", "action": action, "phase": "download", "progress": 20,
                    "message": (
                        "Downloading the latest uninstall procedure from GitHub"
                        if action == "uninstall" else "Downloading repository"
                    ),
                }
                cloned = None
                if addon_id == "fan113-home":
                    self.tasks[addon_id]["message"] = "Checking FAN113 Home package against GitHub"
                    cloned = self._staged_home(context, manifest, checkout, origin, clone)
                if cloned is None:
                    self.tasks[addon_id]["message"] = "Downloading repository"
                    cloned = self._run(
                        ["git", "clone", "--depth", "1", origin, str(clone)],
                        timeout=180,
                        env=transport_env,
                    )
            if cloned.returncode:
                raise RuntimeError("repository download failed: {}".format((cloned.stderr or cloned.stdout)[-600:]))
            self.tasks[addon_id] = {
                "state": "running", "action": action, "phase": "verify", "progress": 50,
                "message": "Verifying maintenance contract",
            }
            remote = self._run(["git", "-C", str(clone), "remote", "get-url", "origin"], timeout=5)
            cloned_repository = None if remote.returncode else self._repo_from_remote(remote.stdout)
            if not cloned_repository or cloned_repository.lower() != manifest["repository"].lower():
                raise RuntimeError("downloaded repository identity does not match the manifest")
            revision_result = self._run(["git", "-C", str(clone), "rev-parse", "HEAD"], timeout=5)
            verified_revision = revision_result.stdout.strip().lower()
            if not SHA_RE.fullmatch(verified_revision):
                raise RuntimeError("could not verify maintenance package revision")
            if action == "uninstall" and latest_revision and verified_revision != latest_revision:
                raise RuntimeError("the uninstall package is not the latest GitHub revision")
            remote_manifest_path = clone / "stargate-addon.json"
            if not remote_manifest_path.is_file():
                raise RuntimeError("the repository has no signed maintenance contract; use its documented manual procedure")
            remote_manifest = self._validate_manifest(json.loads(remote_manifest_path.read_text(encoding="utf-8")))
            if remote_manifest.get("maintenance_contract") != 1:
                raise RuntimeError("the repository maintenance contract is unsupported")
            update_only = action == "update" and manifest.get("update_only") and manifest["visibility"] == "private"
            if not update_only and remote_manifest.get("uninstall_contract") != 2:
                raise RuntimeError("the repository has no verified surgical uninstall contract")
            if remote_manifest["id"] != manifest["id"] or remote_manifest["repository"].lower() != manifest["repository"].lower():
                raise RuntimeError("remote add-on manifest identity mismatch")
            if update_only:
                current = self._state().get(addon_id, {}).get("revision")
                if current == verified_revision:
                    self.tasks[addon_id] = {
                        "state": "complete", "action": action, "phase": "complete",
                        "progress": 100, "message": "Add-on is already up to date.",
                    }
                    return
                remote_manifest["install"] = manifest["install"]
            for inherited_key in ("detect", "archive_integration_files"):
                if inherited_key not in remote_manifest and inherited_key in manifest:
                    remote_manifest[inherited_key] = manifest[inherited_key]
            manifest = remote_manifest
            if action == "install" and not remote_manifest.get("uninstall"):
                raise RuntimeError("installation is blocked: the current repository has no safe uninstall procedure")
            command_spec = manifest.get("install" if action in ("install", "update") else "uninstall")
            if not command_spec:
                raise RuntimeError("the current repository does not support this action")
            argv = [self._expand(part, context) for part in command_spec["argv"]]
            executable = clone / argv[0]
            if argv[0].startswith("./"):
                executable = clone / argv[0][2:]
                if not executable.is_file():
                    raise RuntimeError("manifest command is missing from the repository")
                executable.chmod(executable.stat().st_mode | 0o100)
                argv[0] = str(executable)
            self._cache_verified_checkout(
                context,
                addon_id,
                {"path": clone, "origin": remote.stdout.strip()},
            )
            self.tasks[addon_id] = {
                "state": "running", "action": action, "phase": "install", "progress": 75,
                "message": "Running verified {} procedure".format(action),
            }
            command_env = {
                str(key): self._expand(value, context)
                for key, value in command_spec.get("env", {}).items()
            }
            command_env.update(option_env or {})
            command_env["STARGATE_ADDON_NO_RESTART"] = "1"
            suspended = self._suspend_dependents(addon_id, context) if action == "update" else []
            try:
                result = self._run(
                    argv,
                    cwd=clone,
                    timeout=int(command_spec.get("timeout", 900)),
                    env=command_env,
                )
            except Exception as error:
                rollback_failures = self._resume_dependents(addon_id, context, suspended)
                suffix = " Dependency rollback failed for: {}.".format(
                    ", ".join(rollback_failures)) if rollback_failures else ""
                raise RuntimeError("{} failed: {}{}".format(action, error, suffix))
            if result.returncode:
                rollback_failures = self._resume_dependents(addon_id, context, suspended)
                detail = (result.stderr or result.stdout)[-MAX_OUTPUT_CHARS:]
                suffix = " Dependency rollback failed for: {}.".format(
                    ", ".join(rollback_failures)) if rollback_failures else ""
                raise RuntimeError("{} failed: {}{}".format(action, detail.strip(), suffix))
            reapply_failures = self._resume_dependents(addon_id, context, suspended)
            state = self._state()
            if action in ("install", "update"):
                if SHA_RE.fullmatch(verified_revision):
                    state[addon_id] = {"repository": manifest["repository"], "revision": verified_revision}
                    self._write_state(state)
            else:
                state.pop(addon_id, None)
                self._write_state(state)
            managed_pages_refreshed = self._refresh_archive_managed_pages(context, manifest)
            navigation_refreshed = self._refresh_archive_navigation(context)
            restart = " Restart Stargate software once." if manifest.get("restart_required", True) else ""
            navigation = " Archive navigation refreshed." if navigation_refreshed else ""
            snapshots = " Archive integration snapshots refreshed." if managed_pages_refreshed else ""
            dependencies = ""
            if suspended and not reapply_failures:
                dependencies = " Reapplied: {}.".format(
                    ", ".join(package["name"] for package in suspended))
            elif reapply_failures:
                dependencies = (
                    " Updated dependency is operational, but these add-ons remain safely disabled: {}."
                    .format(", ".join(reapply_failures))
                )
            self.tasks[addon_id] = {
                "state": "complete",
                "action": action,
                "phase": "complete",
                "progress": 100,
                "message": "{} completed.{}{}{}{}".format(
                    action.capitalize(), snapshots, navigation, dependencies, restart),
            }
            self.remote_cache.pop(manifest["repository"].lower(), None)
        except Exception as error:
            self.tasks[addon_id] = {
                "state": "failed", "action": action, "phase": "failed", "progress": 100,
                "message": str(error),
            }
        finally:
            if acquired:
                self.operation_lock.release()
            if temp:
                shutil.rmtree(temp, ignore_errors=True)
