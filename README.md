# Stellar Archive universal SG1_v3 / SG1_v4 installer

Version 1.5.49 contains one entry-point installer and two isolated adapters. It
automatically detects the standard SG1_v3 application or SG1_v4 web layout and
uses only the matching adapter.

Available add-ons may declare reviewed installation choices in their
maintenance contract. Stellar Archive displays those choices before the first
install, validates them server-side, and keeps update operations noninteractive.
Alarm Clock uses this interface to offer Kristian, PolkaDot, and Custom clock
backgrounds while preserving the selected background during later updates.
Confirmed maintenance and system actions are dispatched directly from the
confirmation click and are covered by both Chromium and WebKit browser tests.

For a host that needs a different HOME destination, create
`.stellar-archive-addon/home-routes.json` in the SG1_v4 web root before running
the installer again. The file is a JSON object mapping lowercase hostnames to
same-origin receiver paths. For a matching host, the map controls the Archive
logo, HOME button and DIAL receiver; installations without a map continue to
follow the selected Original or Retro integration mode.

## Install

```bash
cd /home/pi
unzip sg1_v3_v4_stellar_archive_universal_1.5.49.zip
cd sg1-v3-v4-stellar-archive-universal-v1.5.49
./install.sh
```

Use `sudo ./install.sh` on SG1_v3 when the `pi` account cannot write to
`/home/sg1/sg1`. The installer never reboots, restarts software or sends a
hardware command.

Detection can be overridden for a nonstandard test tree:

```bash
./install.sh --platform v3 --target /home/sg1/sg1
./install.sh --platform v4 --target /home/pi/sg1_v4/web
```

Uninstall with the same universal package:

```bash
./install.sh --uninstall
```

## SG1_v4 adapter

SG1_v4 retains the established interactive choices:

- replace the Original address book;
- replace Retro when Retro is installed;
- replace both;
- install Stand-alone and add navigation links.

Non-interactive v4 examples:

```bash
./install.sh --platform v4 --replace original
./install.sh --platform v4 --replace retro
./install.sh --platform v4 --replace both
./install.sh --platform v4 --replace standalone
```

The adapter supports the standard layouts from
`jonnerd154/StargateProject-software` and
`matelv-x/SG1-v4-Pi5-64bit-First-Boot`. Existing backup, mode switching,
optional Retro, direct 9-chevron routing and exact uninstall behavior remain
unchanged from the tested v1.2.8 release.

On SG1_v4, a transient central-directory failure is retried after 2, 4, 8 and
at most 15 minutes while the configured normal refresh interval remains
unchanged. A valid retry updates the address book immediately. Until then,
stale Standard and FAN records remain fail-closed rather than appearing online.

## SG1_v3 adapter

SG1_v3 has no native web root or HTTP dialing API. The v3 adapter therefore:

1. copies Archive under `/home/sg1/sg1/stellar-archive`;
2. adds the dependency-free `stellar_archive_bridge.py` module;
3. inserts a bounded, marked bridge startup block after `StargateSG1()` is
   constructed in `main.py`;
4. starts a static/API server inside the existing SG1_v3 process on port 80;
5. submits a selected address to the same in-memory outgoing buffer used by the
   physical DHD.

Dialing requires a same-origin JSON POST. GET requests never initiate physical
activity. The bridge rejects malformed, repeated, unknown or busy-state
addresses, appends Earth origin glyph 1, and then sets the normal SG1_v3 centre
button state. It does not bypass SG1_v3 address validation.

Because v3 has no reliable live-status publication for every fan gate, Archive
shows remote status as unknown. It reports the installed gate and local address
without inventing online/offline values.

After v3 installation or removal, restart the SG1_v3 application or reboot the
Pi once. The installer deliberately does not perform that restart.

## URL

After installation (and the required v3 restart), open:

```text
http://DEVICE-IP/stellar-archive/
http://DEVICE-HOSTNAME.local/stellar-archive/
```

## Safety and rollback

- Both adapters validate their platform before changing files.
- The v3 adapter preserves the original `main.py`, any pre-existing bridge and
  any pre-existing Archive directory.
- The v4 adapter preserves Original/Retro pages, navigation and the original
  address manager for exact uninstall restoration.
- Updates refuse to overwrite managed files that were changed outside the
  installer.
- `--dry-run` performs detection and validation without writing.

The Gaia artwork, credits and licence remain documented in
`GAIA-ASSET-LICENCE.md`.

The owner-photo permission for the Ankh Nefer Chaapa'ai concept artwork is
documented in `ANKH-NEFER-CHAAPA-AI-ASSET-LICENCE.md`.

## Archive Image Builder

The Archive compares its packaged records with the read-only live address book.
An unfamiliar name/address pair, changed address, or new alias produces an
`ARCHIVE IMAGE BUILDER` notice. The browser can export only the destination
name, category and stored glyph sequence; live IP addresses and credentials are
never included. Detection does not add a record or modify the running gate.

Move the downloaded JSON to a trusted Mac checkout and prepare a review:

```bash
python3 archive_image_builder.py detect \
  --address-book ~/Downloads/stellar-archive-pending-YYYY-MM-DD.json \
  --output work/archive-image-builder/pending.json
python3 archive_image_builder.py research \
  --pending work/archive-image-builder/pending.json \
  --output work/archive-image-builder/review.json
open work/archive-image-builder/review.html
```

Research failures do not block the review: the candidate is marked as an
independent fictional concept. Source matches and generated descriptions are
always candidates, never automatically accepted facts.

Image creation is locked until a person approves the generation stage. The
optional OpenAI provider reads `OPENAI_API_KEY` only from the Mac environment;
the key is never stored in the repository, browser or Raspberry Pi:

```bash
python3 archive_image_builder.py approve \
  --review work/archive-image-builder/review.json --id DESTINATION \
  --stage generation --yes
OPENAI_API_KEY=... python3 archive_image_builder.py generate \
  --review work/archive-image-builder/review.json --id DESTINATION
```

An image made by another reviewed tool can be imported instead:

```bash
python3 archive_image_builder.py import-image \
  --review work/archive-image-builder/review.json --id DESTINATION \
  --image /path/to/candidate.png
```

After inspecting the refreshed HTML approval page, a separate Archive approval
is required. Applying it updates only local release sources, preserves the
stored glyph sequence, appends Earth point-of-origin glyph 1 only to the full
display address, copies a new versioned PNG, and rebuilds the thumbnail sprite:

```bash
python3 archive_image_builder.py approve \
  --review work/archive-image-builder/review.json --id DESTINATION \
  --stage archive --yes
python3 archive_image_builder.py apply \
  --review work/archive-image-builder/review.json --id DESTINATION
```

The builder never commits, pushes, publishes a release, deploys to a gate,
restarts a service, dials an address, or sends a hardware command.

After preparing a catalogue-only change, set a new `catalogueRevision` in
`payload/stellar-archive/data/worlds.json`, rebuild the browser data and sprite,
then generate the reproducible content manifest:

```bash
python3 build_catalogue_data.py
python3 build_catalogue_sprite.py
python3 build_catalogue_manifest.py
```

Catalogue changes are reviewed through a pull request. The required validation
workflow rejects invalid JSON, stale generated data, stale manifest hashes,
missing assets, unsafe paths, and installer regressions. Publishing is a
separate manually approved workflow: it signs the manifest with the protected
Ed25519 production key and writes only validated catalogue files to the
generated `catalogue-release` branch.

Stellar Archive 1.5.39 and later checks the signed manifest on
`catalogue-release` every six hours. The pinned public key must validate the
manifest before any catalogue file is downloaded. SHA-256, size, full payload,
staging, rollback, and offline last-good checks then apply as before. A rejected
signature or failed validation leaves the installed catalogue untouched.
Catalogue-only publications do not require another Stellar Archive software
version or release ZIP.

## License

Original Stellar Archive software is released under the MIT License. See
`LICENSE`. Gaia-derived artwork and other third-party material remain governed
by their separately documented licenses and are not relicensed by the MIT
License.

## About maintenance controls

The About dialog contains `CHECK FOR UPDATES` and `UNINSTALL`. Both controls
use a same-origin local API; they cannot be triggered by an ordinary cross-site
browser request.

Update checks read the latest public release from
`matelv-x/Stellar-Archive`. Installation starts only when both of these release
assets are present and the downloaded checksum matches:

```text
sg1_v3_v4_stellar_archive_universal_X.Y.Z.zip
sg1_v3_v4_stellar_archive_universal_X.Y.Z.zip.sha256
```

The ZIP must contain exactly one top-level directory named
`sg1-v3-v4-stellar-archive-universal-vX.Y.Z`; `install.sh` belongs directly
inside that directory. Build and validate both release assets with:

```bash
./build-release.sh /path/to/output
```

Do not create the public ZIP directly from an unprefixed `git archive`.

The updater selects the already detected platform and preserves the active v4
replacement mode. After an update or web-triggered uninstall, restart the
Stargate software once so the running Python process loads or removes the
maintenance endpoint.

## Installed matelv-x add-ons

When a public add-on update is available, Archive reads the optional
`update_notes` array from `stargate-addon.json` at the exact detected GitHub
revision. Use up to six plain-text entries of up to 240 characters each.
Updates also link to the GitHub comparison. Repositories without a summary
still offer the comparison link. Archive updates show the corresponding
GitHub release notes.


The same About dialog scans the current Raspberry Pi for supported add-ons from
the `matelv-x` GitHub organization. Detection uses each add-on's installed files
and, when present, its local Git checkout. It is not tied to ***, a Pi
model, a host name or an IP address.

The About dialog contains two expandable sections. `INSTALLATIONS` shows Stellar
Archive and every detected managed add-on with update and surgical uninstall
controls. `MATELV-X ADD-ONS` shows compatible public add-ons which are not yet
installed. Its `INSTALL` button remains locked until the adjacent information
button opens the repository, allowing the user to review the add-on first.

The public catalogue currently includes Alarm Clock, Aquila Symbol Patch,
Connection History, DHD LED Test, Dynamic Wormhole, LAN Discovery,
Lamp Mode, Retro Visuals, Retro Wormhole Animation, SG1 Iris, Silence Mode,
SG1 Iris Lights, Stargate Ring Symbols, Switch To Retro and Visual Volume Meter. Alarm Clock now has a bounded
uninstall which removes only its owned files and exact integration blocks; it
does not restore the complete SG1 tree.

Add-ons may declare dependencies. Stellar Archive blocks installation until
the required add-on is present and blocks removal while an installed dependent
still needs it. SG1 Iris Lights depends on SG1 Iris. When SG1 Iris is updated,
Archive temporarily removes Iris Lights and reapplies the exact clean package
revision it previously verified. If that revision is no longer compatible,
SG1 Iris remains updated and Iris Lights stays safely disabled instead of
partially patching the gate.

FAN113 Home is a private catalogue entry. It is omitted before any repository
request unless the gate has its dedicated repository-scoped read-only identity.
No personal token or global Git credential is used.

Before running downloaded code the manager verifies all of the following:

- the repository belongs to `matelv-x`;
- the remote repository contains `stargate-addon.json` with maintenance
  contract version 1 and surgical uninstall contract version 2;
- the manifest identity matches the selected add-on;
- the requested command is declared in that verified manifest;
- a new installation declares both install and uninstall procedures;
- no Archive or other add-on maintenance operation is already active.

Before every add-on removal the manager silently resolves the current GitHub
HEAD revision with a fresh operation-time query; catalogue display cache is
never trusted for removal. If that exact verified uninstaller is already cached on the Pi
or present in its managed checkout, it is used locally and nothing is
downloaded. A newer revision is downloaded, identity-checked and cached before
its declared surgical removal command can run. If the lightweight revision
check cannot confirm the result, the manager does not use a possibly stale
local copy: it always downloads the current default branch from GitHub and
verifies that fresh checkout before removal.

Managed procedures run with `STARGATE_ADDON_NO_RESTART=1`. They can update web
files but do not restart Stargate software or reboot the Pi. The progress window
shows Download, Verify, Install and Complete stages. When a verified add-on
declares that a restart is required, the user can choose `LATER` or explicitly
authorize `RESTART SERVICE`. That action targets only the exact systemd service
detected for the installed application root; if no unique service is found, the
web restart remains unavailable. Private repositories
are supported only when the Pi already has Git credentials for them and their
installed checkout contains the same manifest. The installer never embeds or
stores a GitHub token.
An optional repository-scoped read-only SSH identity may instead be placed at
`~/.config/stellar-archive/git-ssh/REPOSITORY/`; it applies only to that exact
repository. Public repositories remain anonymous HTTPS, and incomplete or
unsafe key/host files fail closed.

On phones, tapping `INFO` may open the GitHub mobile app. The browser session
remembers that explicit review action, so returning to Stellar Archive unlocks
`INSTALL` without requiring GitHub to remain inside the browser tab. The mobile
Archive uses a native stacked layout instead of shrinking the desktop canvas.

Older private or hardware-control repositories that restore an entire SG1 tree,
change system services, or lack this contract are intentionally not exposed in
the About dialog. They must first be converted to a bounded, reversible
installer so removing one add-on cannot remove another.


### Update from a local release

Stellar Archive uses the operating system’s HTTPS route for downloads. A VPN is optional and existing network policy remains in effect.

For an offline update, download the official universal ZIP and its matching .sha256 file from GitHub Releases on a connected computer. Copy both files into the root-owned directory /var/lib/stellar-archive/local-releases on the gate. Keep the directory and both files writable only by root. From **About** open the maintenance panel and choose **Use Local ZIP**. The updater chooses the newest staged version, checks the published SHA-256 and runs the normal installer. It refuses downgrades. Stage only releases and checksums obtained from the official repository.
