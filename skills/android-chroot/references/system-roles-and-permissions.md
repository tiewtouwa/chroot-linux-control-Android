# System Roles, Permissions, and OEM Settings

Run commands from the skill directory via `sh scripts/android-shell.sh -c '...'`. Verify the active user with `am get-current-user` first and pass that same `--user <uid>` consistently across `cmd role`, `pm`, `settings`, and `appops` (especially on multi-user or work-profile setups; `0` below is an example). Save original values to `~/.local/state/android-chroot/` before modifying system roles, settings, or permissions.

## Default Roles and Hidden Settings

Many regional OEM ROMs (ColorOS, HyperOS, OriginOS, etc.) hide AOSP default-app selectors (such as default digital assistant, browser, dialer/SMS, or Android 15+ wallet). Query actual package and component names on the current device before changing anything.

```sh
# 1. Check supported role subcommands (Android 12/13 may lack get-role-holders; fall back to dumpsys role)
cmd role help
cmd role get-role-holders --user 0 android.app.role.ASSISTANT || dumpsys role | grep -A 6 'android.app.role.ASSISTANT'
settings --user 0 get secure assistant
settings --user 0 get secure voice_interaction_service

# 2. Verify target package and exported service component on this device
pm list packages --user 0 -e | grep -F '<target-package>'
dumpsys package '<target-package>' | grep -i 'VoiceInteractionService'

# 3. Assign role first (after backing up original values) and read back
cmd role add-role-holder --user 0 android.app.role.ASSISTANT '<target-package>'
settings --user 0 get secure assistant
settings --user 0 get secure voice_interaction_service
```

- AOSP normally updates `assistant` and `voice_interaction_service` automatically when `android.app.role.ASSISTANT` changes. Only write `settings --user 0 put secure assistant '<target-package>/<service-class>'` if the role change did not populate it, and re-read both keys to ensure they stay consistent.
- Do **not** enable `assist_structure_enabled` or `assist_screenshot_enabled` by default—they grant the assistant access to app view hierarchies and screenshots. Enable them only when the user explicitly requests screen-context/screenshot reading.

Always verify service binding and live behavior rather than trusting exit code `0` alone:

```sh
dumpsys voiceinteraction | grep -E 'mEnableService|mComponent|mBound|mShown'
# Optional live trigger test for assistant overlay:
cmd voiceinteraction show
```

- Hardware or gesture triggers (long-press power button, gesture bar, bottom-corner swipe) may still be hardcoded to an OEM assistant in the system framework even after `android.app.role.ASSISTANT` succeeds. Distinguish backend role binding from OEM trigger interception before retrying commands.

## Background Execution and AppOps

Use AOSP interfaces to inspect and adjust Doze battery whitelists and `appops` permissions, then read back the result to confirm it took effect.

```sh
# Inspect
dumpsys deviceidle whitelist | grep -F '<target-package>'
appops get --user 0 '<target-package>' RUN_ANY_IN_BACKGROUND
appops get --user 0 '<target-package>' SYSTEM_ALERT_WINDOW

# Modify and verify
dumpsys deviceidle whitelist +'<target-package>'
appops set --user 0 '<target-package>' RUN_ANY_IN_BACKGROUND allow
appops set --user 0 '<target-package>' SYSTEM_ALERT_WINDOW allow
```

- Always read back `appops get` after `appops set`. If a package does not declare the permission or Android restricts changing it, the mode may remain `default` even when `appops set` exits `0`.
- AOSP Doze whitelist and `appops` do not override OEM-private policies (such as ColorOS/HyperOS/OriginOS auto-start, background popup, or process-freezer rules). Report clearly when an OEM-private toggle still needs UI confirmation or a dedicated module.

## OEM Hidden Toggle Discovery

When an expected feature or gesture does not fire on a specific ROM, do not guess brand-specific keys from memory. Filter live settings for the target user while excluding long package-whitelist values, and check whether prerequisite system packages were previously disabled:

```sh
# List short key/value entries matching a feature or OEM prefix
for ns in secure system global; do
  echo "=== $ns ==="
  settings --user 0 list "$ns" | awk -F= 'length($2) < 80' | grep -i -E '<keyword-or-oem-prefix>'
done

# Check whether related OEM helper packages are disabled
pm list packages --user 0 -d | grep -i -E '<keyword>'
```

- Record the exact namespace (`secure`, `system`, or `global`), user ID, and original value before changing any OEM setting, change one key at a time, and re-test the actual trigger.
