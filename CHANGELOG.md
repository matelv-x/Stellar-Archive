# Changelog

## 1.5.51

- Offer White LED Watcher and First Boot Hardware Configurator to gates with dedicated read-only access to their repositories.
- Support LED-only chevrons 8 and 9 and the optional physical drives across the three First Boot hardware profiles.

## 1.5.50

- Install an official Stellar Archive update from a locally staged universal ZIP and its published SHA-256. The normal HTTPS update continues to follow the system network configuration.
- Reject mismatched checksums and downgrades before the local installer starts.
- Recognize the gate-status hook on clean SG1 v4 RC4 when LAN Discovery is absent.

## 1.5.49

- Use a GitHub-verified local FAN113 Home bundle on gates configured for local staging. Reject an outdated or missing bundle before starting a large network transfer.
- End the whole Git process group on timeout so a cancelled clone cannot leave its SSH transfer running.
- Read update notes for authorized private add-ons without changing repository access rules.

## 1.5.48

- Keeps Extended Incoming Wormhole update support across Archive upgrades.
- Checks the private repo using the gate's repository-specific read-only SSH
  key and displays notes for the exact available revision.
- The Archive updater applies updates to existing installations. Installation
  and removal of this private add-on remain manual.

## 1.5.47

- Uses the packaged release version in both SG1 installers. This fixes the
  recurring 1.5.46 update notice after a successful install.
- Verifies the recorded version before reporting the update complete.

## 1.5.46

- Shows the published incoming DHD glyph changes in Maintenance on gates
  with the private Extended Incoming Wormhole add-on installed. Installation
  is handled by that add-on's installer.
- Add-on updates for SG1 Iris Lights include notes on clearing the four
  red LEDs after an incomplete incoming dial.

## 1.5.45

- Show release notes next to available Stellar Archive and add-on updates.
- Link directly to the release or to the GitHub comparison for the detected revisions.

## 1.5.44

- Bundles the stationary ring, individual chevron lights, and animated
  Retro wormhole in the Restart and Reboot monitor.
- Displays the artwork on a standard Stellar Archive installation without
  requiring FAN113 Home or artwork from another gate.

## 1.5.43

- Shows live progress for Restart Software and Reboot in the Admin menu.
- Verifies a new Stargate process for a software restart and a new Linux
  boot for a reboot. Reports when the result cannot be confirmed.
- Uses locally installed FAN113 ring art and the Retro wormhole when
  available. The chevrons light individually, with the top chevron and
  wormhole appearing when the restart is confirmed.

## 1.5.42

- Selects the installed gate's own Archive record as the default destination
  when Stellar Archive is opened.
- Matches the local record by confirmed gate address, preferring the local gate
  name when an address has more than one Archive record.
- Preserves every manual destination choice for the current visit; after DIAL
  returns to HOME, opening Stellar Archive again restores the local default.

## 1.5.41

- Reloads Stellar Archive automatically with a cache-busting URL after a
  successful software update and confirmed Stargate service restart.
- Includes the installed software version in catalogue asset URLs so a browser
  cannot reuse an older `worlds.js` after a software update.
- Uses the same cache-busting reload when a newer signed catalogue revision is
  detected in the background.

## 1.5.40

- Keeps a cached automatic-update result visible after `VIEW UPDATES` opens
  the About maintenance screen.
- Highlights the Stellar Archive row and changes its action to `UPDATE` when
  the main-page notice reports a newer Archive release.
- Documents the required single top-level release directory so older universal
  updaters can locate exactly one `install.sh`.

## 1.5.39

- Moves automatic catalogue delivery from editable `main` content to the
  generated `catalogue-release` branch.
- Requires every catalogue manifest to carry a valid Ed25519 signature from
  the pinned Stellar Archive catalogue key before any file is downloaded.
- Adds reproducible catalogue builders, mandatory GitHub Actions validation,
  and a manually approved signed publication workflow.
- Keeps the existing SHA-256, size, schema, staging, rollback, and offline
  last-good protections after signature verification succeeds.

## 1.5.38

- Treats a temporary HTTP 502, 503, or 504 response after a confirmed restart,
  reboot, or shutdown as an expected connection interruption instead of a
  failed system action.
- Keeps genuine validation and HTTP errors visible while avoiding the false
  `ACTION FAILED` message observed when the Stargate service or Raspberry Pi
  successfully stops before the browser receives its response.

## 1.5.37

- Adds the owner-approved Ankh Nefer Chaapa'ai destination as `FAN · 096`
  with the confirmed six-symbol Subspace sequence `[5, 8, 15, 34, 29, 17]`.
- Includes the owner-landscape concept artwork and records the contributor's
  permission for its public distribution with Stellar Archive.
- Rebuilds the catalogue thumbnail sprite for 132 destinations.
- Separates reviewed catalogue content from software releases. Installed gates
  now check the public content manifest in the background, verify every file by
  SHA-256, validate the complete record set, keep the previous changed files
  for rollback, and reload the browser only after a safe local replacement.
- Allows future reviewed records, images, styles and thumbnail sprites to be
  published by updating the catalogue revision and manifest without increasing
  the Stellar Archive software version.

## 1.5.36

- Restores the Alarm Clock background choice during first installation through
  Stellar Archive: Kristian, PolkaDot, or Custom.
- Adds a generic, manifest-declared install-options interface so future add-ons
  can expose reviewed choices without add-on-specific Archive code.
- Validates every submitted option and maps only declared values to declared
  installer environment variables; updates keep the existing installation
  mode and do not prompt again.
- Sends confirmed update, uninstall, restart, reboot, and shutdown requests
  directly from the confirmation click before closing the dialog, avoiding a
  Safari/WebKit continuation loss that could accept the dialog without sending
  any POST request.
- Recognizes both the legacy integrated and current runtime-file layouts of
  Dynamic Wormhole by checking its active configuration, endpoint, and runtime
  integration markers. This prevents an installed legacy copy from appearing
  in the available-to-install list.

## 1.5.35

- Marks FAN113 Home as a private catalogue entry and hides it before any
  GitHub request on gates without its repository-scoped read-only identity.
- Keeps the private add-on visible on authorized gates and rejects direct
  install or update requests when that scoped identity is absent.
- Keeps public add-ons on their existing anonymous HTTPS transport.

## 1.5.34

- Safely removes a complete owned Original-navigation link even when another
  integration has normalized only its indentation, matching the `config.htm`
  layout observed on gate 200.
- Keeps fail-closed behaviour for incomplete, duplicated, or otherwise changed
  navigation markers.

## 1.5.33

- Acquires the shared maintenance lock before reporting that a Stellar Archive
  update, uninstall, or add-on operation has started.
- Rejects a new operation immediately when another Archive or add-on task is
  active, leaving its task state idle instead of showing a false failed update.

## 1.5.32

- Keeps Archive update progress polling local while an update is running or
  has reached a terminal state, avoiding repeated GitHub DNS lookups.
- Retries temporary local status-read failures instead of falsely declaring a
  successfully running background update failed after the first error.
- Retries transient GitHub DNS failures, reduces simultaneous repository
  checks, and expires failed revision results after five seconds instead of
  displaying them from cache for five minutes.
- Carries forward the previously validated repository-scoped, read-only SSH
  transport for private add-ons while leaving public repositories on anonymous
  HTTPS and never embedding credentials in Archive.

## 1.5.31

- Adds SG1 Iris Lights to the managed add-on catalogue as an optional companion
  which requires SG1 Iris.
- Prevents installing or updating an add-on while a declared dependency is
  missing, and prevents removing a dependency while an installed add-on still
  requires it.
- During a compatible dependency update, temporarily removes opted-in
  dependents and reapplies the exact clean, cached revision that Stellar
  Archive originally verified. If reapplication is incompatible, the updated
  dependency remains operational and the dependent stays safely disabled with
  a visible status message.

## 1.5.30

- Replaces the CSP-blocked inline-width maintenance indicator with a native
  progress element, so download, verification, installation, and completion
  percentages are visibly rendered in browsers.
- Extends browser validation to require visible progress beyond the initial 5%
  and a final value of 100% without inline styles.

## 1.5.29

- Accelerates large GitHub release downloads with four independently validated
  HTTP byte ranges, while retaining the final SHA-256 verification.
- Falls back automatically to the original single-connection downloader when
  a release server does not support safe ranged downloads.

## 1.5.28

- Shows Archive self-update in the full in-page maintenance progress window,
  including real download percentage, verification, installation, completion,
  and the target-specific service restart action.
- Expands the About dialog on large displays to a capped two-column layout
  while preserving the bounded single-column mobile presentation.

## 1.5.27

- Adds `UPDATE ALL (N)` to the add-on maintenance panel. It lists and
  highlights the exact eligible add-ons, updates them sequentially after one
  confirmation, and offers one final service restart when required.
- Restores a missing Subspace WireGuard address and route before a FAN status
  probe when a network or VPN reset leaves the interface handshaking without
  layer-3 routing.
- Treats stale central-directory FAN and Standard status as unknown instead of
  falsely displaying every destination as offline.
- Cache-busts the packaged 131-record world catalogue so different clients do
  not retain an older 129-record dataset.

## 1.5.26

- Makes catalogue filters mutually exclusive: ONLINE and OFFLINE contain FAN
  gates only, STANDARD remains its own directory category, and LAN contains
  only currently discovered home-network gates.
- Keeps LAN gates online without also counting or displaying them under ONLINE.

## 1.5.25

- Replaces native browser confirmation for Archive update and uninstall with
  the existing in-page confirmation dialog, preventing embedded WebViews from
  silently treating an intended update as cancelled.

## 1.5.24

- Replaces the static FAN catalogue choice with live ONLINE and OFFLINE filters.
- Keeps STANDARD as the packaged directory category and limits LAN results to
  Archive records currently discovered by the Stargate's home-network address
  book, so historical LAN labels cannot create stale local results.
- Updates filter counts and visible results whenever live gate status changes.

## 1.5.23

- Detects live address-book destinations that are new, renamed aliases or use a
  changed glyph sequence, and exposes a privacy-bounded JSON export without
  modifying the packaged Archive.
- Adds the Mac-only Archive Image Builder workflow for source research, prompt
  preparation, explicit generation approval, optional image generation or PNG
  import, visual review, separate Archive approval and transactional local
  source updates. The tool never publishes, deploys, restarts or dials.

## 1.5.22

- Checks GitHub automatically for a newer Stellar Archive release and newer
  revisions of installed managed add-ons after the Archive opens, then repeats
  the check every six hours while the page remains open.
- Shows a non-blocking update notification and marks the ABOUT button only when
  one or more updates are available. VIEW UPDATES opens the existing safe
  maintenance controls; no update is installed without user confirmation.
- Reuses the automatic add-on result inside the About dialog and caches a
  no-change result for six hours, preventing duplicate GitHub checks during
  ordinary navigation and repeated dialog opens.
- Retains the preloaded thumbnail sprite and the 35% reduced catalogue status
  glow introduced in the final v1.5.21 package.

## 1.5.21

- Reconciles the artwork branch with the complete 1.5.20 maintenance history
  after an accidental release rollback, restoring a monotonic release line
  without discarding the new planet artwork or status illumination.
- Corrects the interrupted-upgrade installer regression test to use the actual
  package version instead of the stale 1.5.24 development marker.
- Replaces 131 independently deferred catalogue thumbnails with one preloaded,
  content-addressed WebP sprite, so rapid full-screen scrolling never exposes
  the fallback colour spheres and still avoids downloading full-size artwork.

- Displays the complete approved concept artwork without hue shifts or circular
  masking in the destination profile; the catalogue uses the same artwork in
  clean circular thumbnails.
- Restores the six original full-resolution source-guided images for Abydos,
  Chulak, Edora, the Stargate destroyer, Destiny and Seed Ship #1 under new
  cache-safe asset names while retaining the older files for rollback.
- Replaces the mechanical status corona with a concentric glow ring and soft
  radial rays: blue for Standard, orange for LAN, and live green/red for FAN.
- Keeps the complete 131-record catalogue synchronized with dynamic Standard,
  FAN and LAN totals and preserves the two current shared-address aliases.
- Preserves lazy image loading, managed add-on maintenance integration and the
  existing address, DHD, navigation, routing and live-status behaviour.

## 1.5.20

- Added Visual Volume Meter to the managed catalogue and preserved the normal
  percentage volume display when its colour overlay is removed.
- Added in-page install and update confirmation with visible progress, matching
  the existing embedded-WebView-safe uninstall flow.
- Preserved catalogue-owned detection and Archive integration declarations when
  an add-on repository supplies a smaller maintenance manifest.
- Refreshes only the three owned maintenance blocks when upgrading an older
  universal installation, so new catalogue endpoints are added without
  replacing unrelated backend integrations.
- Updated Dynamic Wormhole and FAN113 Home detection to their verified owned
  runtime/state markers, preventing false Installed or Available results.
- Declared LAN Discovery's shared status manager so verified LAN changes update
  the managed Archive snapshot instead of blocking a later Archive upgrade.
- Verified all 15 catalogue add-ons through sequential install/uninstall tests
  on the fully virtual FAN113 gate, including navigation cleanup, preserved
  settings/history, current gate status, Retro rendering and Seed Ship dialing.
- Preserved host-specific Archive HOME and DIAL routing after every managed
  add-on change.
- Added viewport-driven catalogue image loading and stopped live status refresh
  from rebuilding the complete world list, eliminating duplicate image traffic.

## 1.5.19

- Short desktop windows now scroll the complete left catalogue panel, matching
  the destination panel on the right. Search and filter controls can move out
  of the way without extending the application beyond its window; tall desktop
  and mobile layouts are unchanged.
- Added a fail-safe Subspace reachability probe for existing FAN gates. When
  Imunify360 blocks the central JSON directory, SG1_v4 now refreshes the shared
  Original Address Book and Stellar Archive ONLINE/OFFLINE flags directly from
  the private `172.30.0.0/16` network instead of presenting stale API values.
- Added a catalogue display-order selector. The existing registration order
  remains the default, with an alphabetical A–Z option available at any time.
- Narrowed Lamp Mode installation detection to its unique owned markers so
  unrelated text cannot keep the add-on in the Installed list after removal.
- Routed the Archive RESTART control through the delayed maintenance endpoint,
  allowing the HTTP response to finish before the Stargate service stops and
  preventing a successful restart from being reported as HTTP 502.
- Refreshes the generated Archive navigation without browser cache after every
  add-on operation and on page load, so uninstall immediately removes the
  add-on button and installation adds it back without a stale menu.
- Uses a unique one-operation add-on overlay during SG1_v4 updates. A stale
  overlay left by an older interrupted or dry-run installer can no longer
  restore backend hooks belonging to an add-on that was already uninstalled.
- Normal SG1_v4 updates preserve the current shared backend, address manager,
  routing and navigation files instead of restoring their historical
  pre-Archive snapshots, which may contain add-ons removed at a later date.
- Added FAN113 Home to the catalogue. Its Configuration integration provides
  ORIGINAL, RETRO and FAN113 HOME choices, keeps HOME selection independent of
  the visible interface, and requires one Stargate service restart to reload
  the extended Configuration schema. It never reboots the host, restarts Seed
  Ship, or sends a hardware command.
- Expanded Alarm Clock's shared-file declaration to include Original and Retro
  navigation. Corrected Alarm Clock and Retro Visuals uninstallers now remove
  their buttons from every live, managed and full-restore navigation snapshot,
  preventing later Archive updates from reviving dead menu entries.

## 1.5.18

- Added surgical uninstall contract v2 to all 13 managed Matelv-x add-ons.
  Uninstall now checks GitHub silently for the newest procedure, verifies its
  repository identity and exact revision, and uses the verified local cache
  without a network download when that revision is already available.
- Added conflict-safe selective removal for shared integrations. LAN Discovery
  uses a reverse three-way merge and preserves LAN records; Connection History
  preserves history data; Dynamic Wormhole, Silence Mode, Retro Wormhole
  Animation, Ring Symbols and Switch To Retro remove only owned hooks or values.
- Added regression coverage for the no-download cache path and for the v2
  uninstall requirement across the complete 13-add-on registry.
- Corrected the same 1.5.18 release so an inconclusive lightweight GitHub
  revision check always falls back to downloading and verifying a fresh
  uninstaller from the repository instead of stopping or trusting stale cache.
- Corrected operation-time revision resolution to bypass the five-minute
  catalogue display cache, preventing a just-superseded local uninstaller from
  being treated as current.

## 1.5.17

- Replaced the post-install and post-uninstall native restart prompt with a
  second in-page confirmation step that works in embedded FramelessWindow
  WebViews and sends exactly one restart request after explicit confirmation.
- Made Lamp Mode removal preserve shared backend integrations by publishing a
  surgical uninstaller and declaring its Archive-managed backend overlay.

## 1.5.16

- Replaced the managed add-on uninstall browser prompt with an in-page
  confirmation that remains visible in embedded WebViews and proceeds directly
  into the live Prepare, Verify, Remove and Complete progress stages.
- Changed the Stellar Archive update check to follow GitHub's public latest
  release redirect instead of consuming the anonymous GitHub API rate limit.
  Release ZIP and SHA-256 verification remain mandatory before installation.

## 1.5.15

- Added bounded SG1_v4 central-directory retries after a failed refresh: the
  first retry runs after two minutes, then backs off to 4, 8 and at most 15
  minutes until a valid response succeeds.
- Preserved the normal configured refresh interval and fail-closed status
  behavior. A successful retry immediately refreshes the address book and
  clears the retry state; stale cached data is never promoted to online.
- Added exact backup, managed-file validation and uninstall restoration for
  `stargate_address_manager.py`, plus regression coverage for failure,
  backoff, recovery and no-network handling.

## 1.5.14

- Fixed SG1_v4 Standard gate status so it follows the freshness of Kristian's
  central directory instead of appearing permanently online because a missing
  `is_gate_online` value was treated as truthy by the Original address book.
- Archive and the Original address book now fail closed after the configured
  fan-gate refresh interval plus a two-minute grace period. Local and LAN gate
  status remains independent of the central directory.
- Added cache-safe Original address-book integration and preserved exact
  pre-install restoration during uninstall.

## 1.5.13

- Removed a deployment-specific public-host redirect from the universal
  Archive payload. It could create a redirect loop when the Retro address-book
  wrapper was configured to open Stellar Archive.

## 1.5.12

- Routes DIAL through the configured host receiver when a host-specific HOME
  route exists. The receiver gets the stored address and
  `source=stellar-archive`, while installations without a host route preserve
  fallback Original/Retro behavior.

## 1.5.11

- Fixed HOME routing when the same Archive serves multiple site identities.
  A persisted `home-routes.json` map can now override the logo and HOME button
  destination per hostname without changing Original/Retro DIAL routing.
- Host overrides are validated as same-origin absolute paths and are preserved
  by later SG1_v4 installer updates.

## 1.5.10

- Preserves declared add-on overlays while Archive temporarily restores its
  clean baseline during an update. This keeps the combined Retro Visuals and
  Stellar Archive backend plus Retro navigation intact across updates.
- Safely removes only Archive's own stand-alone Retro link during uninstall,
  without removing the add-on navigation around it.

## 1.5.9

- Extends the bounded Retro Visuals migration to its declared `web_server.py`
  integration. The exception applies only to a recorded, currently detected
  add-on and only to the files declared by that add-on; unrelated backend
  changes remain blocked.

## 1.5.8

- Adds a bounded legacy migration for add-ons installed before 1.5.7. Only
  integration files explicitly declared by a detected, recorded Matelv-x
  add-on are adopted, allowing Retro Visuals users to update Archive without
  weakening validation of backend or unrelated files.

## 1.5.7

- Preserves verified add-on edits to Archive-managed navigation pages by
  refreshing the bounded integration snapshots after each successful managed
  add-on operation. This prevents a later Archive update from rejecting a
  legitimate Retro Visuals menu change.

## 1.5.6

- Rebuilds Stellar Archive navigation automatically after a managed add-on is
  installed, updated or uninstalled, so newly added pages such as Retro
  Visuals appear in Archive without reinstalling Archive.

## 1.5.5

- Fixed add-on actions behind reverse proxies and in Safari/WebViews that send
  an opaque or proxy-mismatched Origin while preserving cross-site rejection.
- INFO review state now survives a return from the GitHub mobile app within the
  browser session, so INSTALL unlocks correctly on phones.
- Added a native responsive phone layout based on the established public
  Archive presentation: stacked panels, horizontal destination catalogue,
  readable navigation, responsive address glyphs and mobile maintenance dialogs.

## 1.5.4

- The About header now displays the installed Stellar Archive version.
- The maintenance heading and both software groups now explicitly identify all
  managed entries as Matelv-x software and add-ons.

## 1.5.3

- Added a prominent add-on operation window with Download, Verify, Install and
  Complete stages, live status messages and visible failure reporting.
- Added a post-operation restart choice and automatic reconnection status.
- The restart endpoint is restricted to the exact systemd service detected for
  the installed application root, preventing SG2 maintenance from restarting a
  colocated public SG1 service.
- Add-on tasks now publish structured phase and progress information.

## 1.5.2

- Fixed add-on actions on SG1_v4 by passing the JSON body already parsed by the
  web server instead of attempting to read the request stream a second time.
- Corrected Dynamic Wormhole detection to match its installed active manager
  and pattern-manager implementation.
- Removed Visual Volume Meter from the installable catalogue because it is a
  standard component of the SG1_v4 image.

## 1.5.1

- Fixed update, uninstall and add-on maintenance POST requests in Safari and
  embedded WebViews which omit both `Origin` and `Referer` on a same-origin
  request.
- Added a dedicated `X-Stellar-Archive-Request` header and a JSON-content
  compatibility fallback. Explicit foreign origins remain rejected and the
  local server does not grant cross-origin preflight requests.

## 1.5.0

- Replaced the flat maintenance area with expandable `INSTALLATIONS` and
  `MATELV-X ADD-ONS` sections.
- Added an installable public add-on catalogue. `INSTALL` remains locked until
  the user opens that add-on's repository with the adjacent information button.
- Blocked installation unless the verified remote maintenance contract declares
  both an installer and an uninstall procedure.
- Added Aquila Symbol Patch, DHD LED Test, Dynamic Wormhole and Visual Volume
  Meter to the managed public catalogue.
- Replaced Alarm Clock's legacy full-tree rollback with a bounded surgical
  uninstall so later add-ons are not removed.

## 1.4.0

- Added a universal About-panel manager for installed `matelv-x` SG1 add-ons.
- Detects add-ons by their real files and repository identity on SG1_v3 and
  SG1_v4 instead of using a device-specific list.
- Added verified update actions and, where safe, surgical uninstall actions for
  ten public add-ons.
- Requires the repository's maintenance contract before running any downloaded
  installer and suppresses service restarts during web-managed operations.
- Supports private `matelv-x` add-ons when their installed checkout contains the
  same contract and the Pi already has GitHub access; no credentials are stored.
- Initially disabled automatic Alarm Clock uninstall because its legacy rollback
  restored the whole SG1 tree and could erase later add-ons.
- Added exact preservation and restoration of manager metadata on Archive
  uninstall.

## 1.3.1

- Fixed installation when an existing root-owned `classes/__pycache__` blocks
  bytecode output. Python sources are now compiled entirely in memory.
- Added exact recovery for a ***-style installation interrupted during
  the 1.3.0 validation step.

## 1.3.0

- Added one automatic installer for SG1_v3 and SG1_v4.
- Added a dependency-free SG1_v3 web and dialing bridge.
- Preserved all SG1_v4 Original, optional Retro, Both and Stand-alone modes.
- Added About controls for verified GitHub updates and safe uninstall.
- Required a matching SHA-256 release asset before automatic installation.
- Added same-origin protection and asynchronous maintenance tasks.
- Added exact pre-install restoration for the v3 bridge and v4 API extension.
- Retained the Gaia differential-rotation visual and responsive layout from
  the accepted v1.2.8 SG1_v4 build.
