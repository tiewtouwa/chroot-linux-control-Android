# Root Frameworks and Xposed / LSPosed Modules

Run commands from the skill directory via `sh scripts/android-shell.sh -c '...'`. Keep downloaded module archives, checksums, and state notes under `~/.local/state/android-chroot/` (outside the repo). Never silently reboot the device from chroot—a reboot terminates the active session.

## Root and Zygisk Inventory

Check the active root manager, Zygisk implementation, and installed modules before downloading or flashing anything:

```sh
# Root manager binaries and versions
for bin in /data/adb/ksud /data/adb/apd magisk; do
  command -v "$bin" >/dev/null 2>&1 && "$bin" -V 2>&1 || true
done

# Installed modules and metadata
for m in /data/adb/modules/*; do
  [ -f "$m/module.prop" ] || continue
  echo "--- $m ---"
  cat "$m/module.prop"
  [ -f "$m/disable" ] && echo "[DISABLED]"
done
```

Verify Android API level (`getprop ro.build.version.sdk`) and Zygisk status before choosing a framework (for example, Android 16+ requires a modern fork such as Vector/LSPosed supporting the target SDK and `libxposed` API version).

## Module Installation, Recovery Readiness, and Fallback

- Before installing any root or Zygisk/Xposed module, confirm the device has a working bootloop recovery path (such as root-manager safe mode—e.g. volume-down rescue—or custom recovery/ADB fallback to disable modules) in case chroot cannot reconnect after reboot.
- Download releases only from explicit, user-approved upstream sources. Verify archive integrity (`python3 -m zipfile -t` for `.zip`) and checksums (`.sha256` when provided) before installing.
- Regular module APKs can be installed via `pm install -r /data/local/tmp/<file>.apk` (remove the `/data/local/tmp` copy afterward).
- For root module `.zip` archives, CLI installers (such as `ksud module install` or `magisk --install-module`) may fail with `Permission denied (os error 13)` inside a chroot or mount-namespace context. Do not try to bypass access controls; instead copy the verified `.zip` to `/sdcard/Download/` and install it through the root manager app UI (or assist via UI automation, stopping before the `Reboot` button).

## Framework CLI, Scope Verification, and Logs

Modern Xposed/LSPosed frameworks may provide a native CLI (for example `/data/adb/modules/zygisk_vector/cli`). Prefer the framework CLI over manual UI tapping when available:

```sh
CLI=/data/adb/modules/zygisk_vector/cli
"$CLI" status
"$CLI" modules ls
"$CLI" modules enable '<module-package>'
"$CLI" scope ls '<module-package>'
"$CLI" scope add '<module-package>' '<target-pkg>/0'
"$CLI" log cat | tail -n 50
```

- Inspect the module APK's declared `META-INF/xposed/scope.list` and `META-INF/xposed/module.prop` before adding scopes, and cross-check every target package against `pm list packages` on the current device.
- Keep scopes minimal to what the task requires; do **not** add `system/<uid>` (`system_server`) unless the module explicitly declares it and the task requires framework-level hooking.
- Even when a module sets `staticScope=true`, read back `scope ls` after enabling it; if the scope list is empty, verify the declared list first (frameworks with `staticScope=true` reject undeclared packages) and append only the declared `<pkg>/<user_id>` entries.

## Reboot Boundary and Post-Reboot Verification

- Installing a Zygisk/Xposed framework or hooking `system` (`system_server`) requires a device reboot. Stop at the ready state (such as the manager's `Reboot` button) and let the user trigger the reboot.
- After the user reconnects post-reboot, re-verify:
  1. Bridge health (`sh scripts/android-shell.sh --check`) and persistence of any `cmd role` / `settings` changes.
  2. Framework active status and enabled module count (`status` / `log cat`).
  3. Module app UI status (active state and mounted scope count) and the actual target behavior.
