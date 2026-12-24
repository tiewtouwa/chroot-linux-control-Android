---
name: android-chroot
description: >-
  Operate a phone from a rooted chroot-distro Debian environment: USB NICs and tethering, IP/routing/DNS, nmap scanning, SSH/file transfer/tunnels, Windows OpenSSH and Remote Desktop troubleshooting, packet capture, firewall, health checks, logs/crash/battery profiling, APK audit/backup, chroot services/VPN/mounts, UI automation, camera/audio, IR/NFC, sensors, and system automation. Not for proot setup or flashing.
---

# Android chroot

Reply concisely in the user's language, reuse the existing chroot, and invoke local interfaces based on the user's goal. Paths under `scripts/` below are relative to the skill directory.

On first connection or after switching devices, run `./android --check` from the repository root to verify the bridge, then read the model, user, network, or hardware details needed for the task. Use `python3 scripts/phone.py doctor` for a full environment check; routine queries do not require dumping the UI every time. Always obtain package names, interface names, coordinates, IPs, drivers, and file paths from the current device instead of reusing values from other models.

From the repository root, run native commands directly, for example `./android wm size`. Launch apps with `./app PACKAGE` and find their flows with `./app PACKAGE list`. For a known target, use `./app PACKAGE click --id TARGET_ID --expect-id NEXT_ID`. See [package-based navigation](references/ui-operations.md#package-based-navigation).

For tabs and checkable controls, use `./app PACKAGE select --text LABEL` with the label shown on the current screen. It checks the selection state and skips the tap when the target is already active.

## Operation Index

Read only the section matching the goal; do not traverse every document. For unfamiliar app controls, use `python3 scripts/ui-controls.py --json` to inspect current UI controls, locate elements by text or ID, and re-read after acting; fall back to screenshots only when the control tree cannot determine the page state. Use `python3 scripts/phone.py foreground` to check the foreground app, and pass `--help` to scripts for flag details.

| User Goal | Entry Point & Reference |
|---|---|
| Health check, overheating, battery drain, lag, low storage, background processes | [Read-Only Health Check](references/health-check.md) |
| Logcat, dmesg, app crashes/ANRs/kill reasons, wakelocks, `batterystats`, per-UID sockets | [Logs & Diagnostics](references/logs-and-diagnostics.md) |
| USB NICs, IP changes, routing/DNS, switching from HID to USB tethering, reverse tethering, Wi-Fi/Bluetooth sharing, NAT | [Networking](references/networking.md) |
| nmap, SSH to PC/phone, SCP/SFTP/rsync, port forwarding/SOCKS, throughput tests, packet capture | [Remote Access & Network Tools](references/remote-access.md) |
| Windows OpenSSH installation, sshd startup errors, SSH login vs. Remote Desktop | [Windows SSH](references/windows-ssh.md) |
| Launch apps, text input, swipes/keys, screen recording, brightness/rotation, notification shade | [Apps, UI, and Screen](references/device-interfaces.md#apps-ui-and-screen) |
| Volume, playback, TTS/STT, latest photo, camera focus and capture, audio recording | [Media](references/device-interfaces.md#audio-speech-camera-and-recording) |
| Flashlight, vibration, IR, NFC tags | [Hardware](references/device-interfaces.md#flashlight-vibration-ir-and-nfc) |
| Sensors, location, clipboard | [Sensors & Clipboard](references/device-interfaces.md#sensors-location-and-clipboard) |
| Notifications, Do Not Disturb, SMS/calls, contacts | [Notifications & Comms](references/device-interfaces.md#notifications-dialogs-and-communications) |
| Wallpaper, dark mode, battery, power saver, screen on/off, reboot | [Appearance & Power](references/device-interfaces.md#wallpaper-appearance-battery-and-power) |
| File picker/sharing, downloads, SAF, USB peripherals | [Files & Peripherals](references/device-interfaces.md#file-access-downloads-sharing-and-usb-devices) |
| Scheduled jobs, alarms, biometric auth, Keystore | [Automation & Auth](references/device-interfaces.md#scheduled-jobs-alarms-biometrics-and-keystore) |
| Package inventory, batch disable, state restore, pre/post-reboot comparison | [Package Management](references/package-management.md): `phone.py packages/disable/restore/snapshot/compare` |
| APK metadata audit, component disable/restore, root APK/data backup & restore, SharedPrefs/SQLite | [App Audit & Backup](references/app-audit-and-backup.md) |
| Default roles (assistant/browser/Android 15+ wallet), Doze whitelist, `appops`, OEM hidden settings | [System Roles & Permissions](references/system-roles-and-permissions.md) |
| Magisk/KernelSU/APatch modules, Zygisk, Vector/LSPosed CLI, scopes, post-reboot checks | [Root & Xposed Modules](references/root-modules.md) |
| Chroot daemons without systemd, Android VPN/proxy coexistence, charging limits, USB OTG mounts | [Chroot Ops & Mounts](references/chroot-ops.md) |
| Tap by text/ID, wait for UI, verify results, screenshots, foreground app, Chrome/web pages | [UI Operations](references/ui-operations.md) |
| Android processes, PIDs, resource usage, users, display metrics, file path checks | [Native Command Examples](references/phone-operations.md) |
| Dynamic libraries, Binder, Termux API, permissions, and mount issues | [Bridge Troubleshooting](references/android-bridge.md) |

Before calling `termux-*`, read [Invocation Setup](references/device-interfaces.md#invocation-setup) and reuse the existing bridge.

## Execution & Verification

- Stay read-only when asked to inspect or inventory; perform changes, scan scopes, remote logins, and outbound communications strictly within current or existing authorization. Do not re-confirm already authorized actions; authoring or loading the skill does not mean starting all features immediately.
- Distinguish hardware declarations, tool presence, interface responses, and real-world effects. Report missing dependencies and install only as needed for the task rather than treating everything as default. Report missing prerequisites when a remote peer is unready, credentials are absent, or a peripheral is disconnected.
- Route Android system commands through `android-shell.sh`, run Linux networking tools in chroot, and invoke Termux:API over the existing bridge. Pass arguments via `argv` without interpolating external text into shell source; never auto-expose remote services or disable SELinux.
- Before network changes, check the current session egress and target interface and record original state; afterward verify bidirectional connectivity, and roll back only the current change. Successful USB configuration does not prove link-up, and phone internet access does not prove tethered client access.
- Before modifying apps, save original state and verify the Android user; for UI actions, inspect the control tree first and do not tap on multiple matches or overlapping bounds. Sending a command does not guarantee completion; on verification failure, inspect actual state first instead of auto-repeating side-effectful actions.
- Never use camera, audio recording, location, phone calls, SMS, or biometric prompts for connectivity self-checks. Bound sensors, packet captures, scans, and background jobs by scope, duration, or count, and record the process/job and how to stop it.
- Keep state records, screenshots, media, packet captures, network configs, and credentials out of the repository. Script records default to `~/.local/state/android-chroot/`; for Termux writes, pick another app-accessible path outside the repository. Output only task-relevant information, and inspect images before describing them.
