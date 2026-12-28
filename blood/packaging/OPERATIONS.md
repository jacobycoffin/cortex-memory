# Cortex Blood local trial

The package runs without Python, an account, a model download or cloud credentials. Use a trusted local build on the same operating system and architecture as the target. This is an opt-in trial with a **synthetic database only**. It leaves the existing Cortex installer, provider, client profiles, service managers and repositories alone. No automatic migration, plugin deployment, judgment, vault apply or Sleep apply.

## Build and first run

From the repository root, prepare SQLite as described in [START-HERE](../START-HERE.md). The macOS build uses the pinned static library and targets macOS 15 or newer. Linux needs the SQLite and crypto runtime libraries used when linking. Build with Blood 0.0.19. The examples assume a private checkout on a quiet local filesystem. On a shared build machine use the serialized release gate below instead of simultaneous builds.

```sh
cd blood
blood build --release -o cortex-bin
(cd packaging/operations && blood build --release -o ../../.native-lib/cortex-ops)
umask 077
scratch=$(cd "$(mktemp -d)" && pwd -P)
mkdir "$scratch/build" "$scratch/trial"
printf 'synthetic disposable root\n' > "$scratch/build/.cortex-test-root"
manager=$PWD/packaging/runtime.sh
pin=$("$manager" pack "$scratch/build")
bundle=$scratch/build/bundle
root=$scratch/trial
packaging/trial.sh headless "$root" "$bundle" "$pin"
```

Choose `hermes` instead of `headless` for the Hermes MCP configuration fragment. The final command writes status to stderr and just JSON to stdout. It refuses a nonempty directory, including a previous trial. Keep the pin from the trusted build separately. The SHA-256 manifest detects drift. It does not authenticate an untrusted publisher. Pass the candidate directory to a trusted manager as shown here, so the candidate cannot run before its pin is checked. No generated packages, trial homes, keys or databases belong in Git.

The installed executable is `$root/current/cortex-bin`. Both `current/hermes.json` and `current/headless.json` point to the same `$root/cortex.db` via stdio, with a clean environment. They expose read-only `context_brief`, `memory_search` and `stats`. The native Mac shell integration point is `blood/clients/macos`. It can invoke the same manager with an argument array and parse JSON stdout, without a terminal or menu bar dependency. The shell and Hermes plugin loader are separate deliverables. No client registration or automatic turn capture is implied. To support learning, the owning adapter still needs the [five-event lifecycle](../../docs/INTEGRATION.md) including staged admissions, outcome evidence and episodes. Treat retrieved memories as fallible data.

## Unattended operations

For explicit setup, create a canonical mode 0700 directory with a mode 0600 regular `.cortex-test-root` containing exactly `synthetic disposable root` and one newline. Paths accept ASCII letters, digits, dot, slash, underscore and dash. Use physical paths, especially on macOS. Symlinks, traversal and spaces in the trial root are refused. Run with no concurrent edits. The manager serializes cooperating callers using a private `.runtime-lock` directory. A crash may leave it behind. Inspect and move that directory aside only after confirming the trial has stopped.

| Command after `"$manager"` | Behavior |
| --- | --- |
| `preflight "$root" "$bundlePin" "$bundle"` | Check target, platform, permissions, exact payload and manifest. Probe a fresh scratch database. |
| `install "$root" "$bundlePin" "$bundle"` | Stage the package and both sets of templates. Repeat with identical input is safe. |
| `init "$root"` | Explicitly create an empty database. Refuse an existing store or journal sidecar. |
| `verify "$root"` | Check installed file set, modes and hashes. Test fresh SQLite schema, readable status, audit, MCP initialize, tool list and stats. This verifies the runtime independently of user data. |
| `upgrade "$root" "$newPin" "$newBundle"` | Check the old release, stage and smoke the new one, switch the relative current symlink atomically, then test initialization through that path. Restore the prior selection on post-switch failure. |
| `rollback "$root" "$releaseId"` | Validate and smoke a retained release, then switch back. Also restores an uninstalled package. |
| `uninstall "$root"` | Remove managed dashboard enablement, staged startup and the current link. Retain all releases, the token and the database. |

Record the `current=` and `previous=` release IDs printed by install and upgrade. A release ID hashes the **rendered** manifest, distinct from the bundle pin. Rollback changes code only. Stop foreground children before switching versions. No in-place DB upgrades, destructive cleanup, crash durability guarantee, schema downgrade or backup of external databases. An incompatible future manifest layout needs an explicit converter. The trusted roots must be owned and controlled by the caller. No protection against a malicious same-user process racing path checks.

## Optional private dashboard

These commands use the same native viewer on a Mac or a headless host.

```sh
"$manager" dashboard-enable "$root"
"$manager" dashboard-status "$root"
"$manager" dashboard-startup "$root"
"$manager" dashboard-run "$root"
# Stop the foreground process with Ctrl-C.
"$manager" dashboard-manual "$root"
"$manager" dashboard-disable "$root"
```

Enable prepares a private random bearer token in `$root/view.token` and preserves an existing private file. Run binds only to `127.0.0.1:8100`. Use the local browser and the private token, never a public listener, URL parameter or shared log. For remote headless access use an authenticated SSH local forward on the same port, for example `ssh -N -L 127.0.0.1:8100:127.0.0.1:8100 host`. Keep both ends loopback-only. The command requires no desktop session. Disable prevents subsequent managed launches. It does not signal existing processes. Status reports configuration and an unknown running state, without probing another process.

Startup stages the native launchd RunAtLoad link or systemd user default-target link in **`$root/launch-home` only**. Manual removes that link. No login items are installed, no agents loaded and no services registered or enabled on the host. Real login/boot, lingering headless user managers, launchd permissions, signing and animation parity remain unverified. The served visual content comes from the linked runtime, with no separate client-specific dashboard implementation.

Both systemd and launchd templates are rendered from one Blood definition. All service commands clear inherited environment variables, including judgment switches. Dashboard and serve profiles require dashboard enablement and use the same read-only viewer on ports 8100 and 8090 respectively. The serve profile does not implement the Rust HTTP API or reload signal. Status and vault preview run every 15 minutes after activation, disabled judge every five minutes, and Sleep at 03:00 in shadow with zero reflection budget. Linux uses the reference boot delay and jitter. Launchd intervals do not reproduce systemd persistence and jitter. The vault preview requires a private flat `$root/vault` with supported headed Markdown. No judge timer should be activated during trials.

## Evidence and ownership

The operations inventory consists of 22 script/template rows at pinned `d084c8c95` and base `eb94fb5`. Their bytes agree. The newer embedding backfill changes fall outside this group. Keep the original offline packaging scripts and audit ledger intact for the pinned comparisons.

* `install.sh`, `install_local.sh`, `smoke_install_upgrade.sh`, `uninstall_local.sh`, `deploy_plugin.py` map to trial setup, staged verification, retained releases and rollback. The package does not overwrite Python plugin files. Arbitrary Python overlay staging and database backup are outside its scope.
* `hermes_python.sh` is unnecessary at runtime. The existing adapter preflight compares fallback interpreter order and synthetic config. No Hermes launcher, virtual environment, model preload or real loader test.
* Five service installers and eight unit files map to the templates above. Only dashboard startup has a staging switch. Other schedules stay inert.
* `deploy_check.py` and `install_git_hooks.sh` have a developer-only bridge, `packaging/source_trial.sh history|hook-install|hook-undo ROOT`, for trusted marked synthetic roots containing `repo/.git` and `plugin`. History emits one JSON row per ordinary top-level Python module using up to 32 local file changes, the existing Blood classifier and its 64-bit digest prefix. This is a drift diagnostic, never authority to overwrite code. No recursive plugin merge. Hook selection requires an executable byte match to the existing gate and an unset local setting. Undo refuses unrelated settings. No hook execution, real frozen data or push.
* `check_repository.py` remains the developer gate for the tracked tree and XML. The Blood file and metric previews have focused comparisons. Native runtime release checks cover the complete allowlisted bundle, platform, digest, modes, rendered config and offline startup. They do not replace the public-source privacy review.

From the repository root, with the prepared SQLite library, compiler on PATH and a separate pinned checkout, run

```sh
CORTEX_SRC="$D/ref" PATH="$D/bin:$PATH" "$D/pinned/bin/python" -B blood/tests/operations/run.py
```

The driver uses an advisory Python flock on `/tmp/cortex-blood-port-build.lock` separately for each build or test. It runs the repository checker, both builds, the runtime and source trials, and focused pinned installer, unit, adapter, source, plugin drift and release comparisons. The foreground test requires free loopback port 8100. It never connects to a pre-existing listener. No whole-suite, Linux-host, live-service, cloud, paid-judge or cutover claim.

### Local evidence on 2026-12-27

Darwin arm64, Blood 0.0.19, pinned SQLite, synthetic homes only. Both builds and the two new test programs passed under the shared lock. The first vault preview refused a fixture without a required heading. The rerun uses valid headed Markdown. The lifecycle test exercises repeat install, a package-only revision, post-switch failure with automatic recovery, explicit rollback, detach and restore, byte preservation of the seeded database, drift and link refusals, and read-only client handshakes. It parses six plists, six services and four timers, compares their argument vectors and exercises status, vault preview and shadow Sleep. It starts and interrupts a foreground loopback viewer and checks staged startup, without registering a scheduler. The source trial covers two commits, four module states and reversible hook configuration. The repository checker passed with 1,284 tracked files and three XML assets. Linux execution and live client integration remain outstanding.

The focused gate ended with `PASS focused operations release gate`. The pinned comparisons passed 16 installer choices, upgrade smoke, data preservation across repeat installation and removal, 13 unit/rendering cases, six adapter settings, four interpreter priorities, two expected isolated loader failures, plugin drift and unsafe path refusals, 26 public-file cases and 20 metric comparisons. The source trial also passed separately under the same lock while the gate was running. The checked-in driver now includes it. All 22 operations inputs matched both revisions byte for byte. These are bounded checks and leave the default installer unchanged.
