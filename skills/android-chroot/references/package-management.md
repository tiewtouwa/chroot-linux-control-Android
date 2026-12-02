# Package State and Restoration

Run all commands from the skill directory. Check `sh scripts/android-shell.sh -c 'am get-current-user'` first; `--user 0` below is an example—replace it with the confirmed user ID. By default, `phone.py` writes records outside the repo to `~/.local/state/android-chroot/` with mode `600`; the output displays the actual path.

## Inventory and Disabling

```sh
python3 scripts/phone.py packages --user 0
python3 scripts/phone.py packages --user 0 com.example.app
python3 scripts/phone.py disable --user 0 com.example.app com.example.other
```

Inventory reports raw `enabled` values, actual `disabled` state, `stopped`, `hidden`, and `suspended`. The script does not guess adware or safety from package names; build the disable list from package metadata and user needs. Pay special attention to the active launcher, IME, and apps providing the current connection to avoid breaking access.

- An APK on a system partition does not mean the package is installed/registered; some carrier or region-specific packages may remain unregistered in `pm` depending on SIM or region—base inventory and disabling on actual `pm`/`dumpsys package` registration.
- Beyond the launcher, IME, and connection apps, ROM-specific security center/device manager cores, permission controllers, cloud anti-theft/find-device services, and primary system account cores are often tightly coupled to `system_server`; do not disable whole packages by default even when no account is signed in (to prevent bootloops).
- Running `disable-user` on `uid=1000` or `persistent` system packages may leave existing processes alive or restarted by the system, and paired native `init` services (`init.svc.*`) do not stop automatically when the package is disabled; verify effectiveness by checking both process and service state rather than `enabled=3` alone.

`disable` validates all targets and saves their original `enabled` states first, then runs `pm disable-user` one by one and reads back results; it stops immediately on failure while retaining completed items and the error in the restore record. It does not uninstall APKs or wipe data. If the terminal or session disconnects mid-batch, run `compare` first to check `boot_id` (distinguishing an actual device reboot from a session drop) and inspect the `attempted` field in the restore record, then run only the unattempted items.

## Restoration

```sh
python3 scripts/phone.py restore --user 0 /absolute/path/to/disable-record.json
```

Use only trusted local records created by this tool. Restoration resolves the record's real path first and reads/updates that path; restoring via a symlink does not replace the link, and the `restored` marker is written to the target file. Broken symlinks error out before any app changes. Restoration verifies the device identity digest and user, then restores `default-state`, `enable`, `disable`, `disable-user`, or `disable-until-used` respectively. Packages originally in `disabled-user` are not re-enabled; unattempted packages or those already marked `restored` are skipped. For remaining items, if the current state matches neither the disabled state from this run nor the original state, restoration stops to avoid overwriting subsequent changes. After a partial restore, re-running the same record continues only unfinished items without affecting later disables of already-restored packages. This restoration reverts package-level `enabled` state only—not processes, component toggles, data, or other system settings.

## Pre/Post-Reboot Comparison

```sh
python3 scripts/phone.py snapshot --user 0
# Save the path returned above. Reboot via the existing path only if requested by the user.
# After reconnecting:
python3 scripts/phone.py compare --user 0 /absolute/path/to/snapshot.json
```

Snapshots contain the device identity digest, OS version, `boot_id`, user, and package states. Comparison reports whether a reboot occurred, whether the OS version changed, added/removed packages, and state diffs. Comparing without rebooting works and reports `rebooted: false`.

- `enabled`: `0` default, `1` explicitly enabled, `2` disabled, `3` disabled by user, `4` disabled until used. `0` does not always mean usable—also check `disabled` in the inventory.
- `disabled` is queried separately from the package manager; `stopped` is the package stopped flag, which equals neither `disabled` nor a complete process-liveness check.
- Changes in `boot_id` or `stopped` alone do not prove a package was re-enabled. Judge from before/after `enabled` and `disabled` values; inspect app updates, component states, and ROM management policies separately.
- Comparison reports differences only; it never automatically re-disables packages.
