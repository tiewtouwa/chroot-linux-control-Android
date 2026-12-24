# chroot-linux-control-Android

Operate a rooted Android phone from a chroot Linux environment using AI coding agents (such as Codex, Claude Code, or Antigravity), turning the device into a network diagnostics, USB tethering, and SSH terminal. Centered on the `android-chroot` skill; proot is mentioned only as a note.

## Setup & Usage

Requires an existing rooted chroot environment and working Android interfaces. The skill does not grant permissions, auto-install tools, or start services.

The prerequisite is [sabamdarif/chroot-distro](https://github.com/sabamdarif/chroot-distro). The app bridge was tested with version `3.1.3` installed via pip in Termux. From the repository root inside Debian, run:

```sh
./android --check
./android am get-current-user
./android wm size
./app com.android.chrome list
./app com.android.chrome menu
```

Use `./app PACKAGE` to open any app with a launcher entry. See [package-based navigation](skills/android-chroot/references/ui-operations.md#package-based-navigation) for verified clicks.

The skill auto-loads within this repository via `.agents/skills/android-chroot`, a symlink pointing to `skills/android-chroot` that stays in sync with the source tree.

If the symlink is missing, recreate it from the repository root:

```sh
mkdir -p .agents/skills
ln -s ../../skills/android-chroot .agents/skills/android-chroot
```

Inspect any existing path first; do not force-overwrite. Releases are tracked with Git tags, and the skill name remains `android-chroot`.

Describe your task directly in your coding agent, or invoke the skill explicitly:

```text
$android-chroot Check USB tethering and confirm whether the peer obtained an IP address
$android-chroot List the network interfaces and networking tools available on this phone
$android-chroot Connect to the specified computer using my existing SSH configuration
$android-chroot Check supported IR carrier frequencies and sensors
```

If the skill does not appear on first load or after switching from a user-level install to a repo-level install, restart your coding agent in this repository. Load only the reference document needed for the task; do not run full hardware tests for routine queries.

## Capabilities

| Category | Capabilities | Reference |
|---|---|---|
| Health Check | Read-only diagnostics for battery, thermals, storage, memory, CPU, and process RSS | [Health Check](skills/android-chroot/references/health-check.md) |
| Logs & Profiling | Bounded `logcat`/`dmesg`, crash/ANR/exit-info triage, wakelocks, `batterystats`, per-UID sockets | [Logs & Diagnostics](skills/android-chroot/references/logs-and-diagnostics.md) |
| USB Networking | External NIC detection, driver/link checks, phone USB tethering, reverse tethering | [Networking](skills/android-chroot/references/networking.md) |
| Addressing & Routing | IP/netmask, DHCP checks, policy routing, DNS, proxy diagnostics | Same as above |
| Wireless & Forwarding | Wi-Fi client/hotspot, Bluetooth PAN, airplane mode, NAT, firewall | Same as above |
| Network Tools | Host discovery, port scanning, reachability, throughput tests, NIC status, packet capture | [Remote Access & Network Tools](skills/android-chroot/references/remote-access.md) |
| SSH & File Transfer | SSH to host, Windows OpenSSH troubleshooting, phone SSH server, SCP/SFTP/rsync, tunnels, SOCKS proxy | [Remote Access](skills/android-chroot/references/remote-access.md), [Windows SSH](skills/android-chroot/references/windows-ssh.md) |
| Package Management | Package inventory, batch disable, state restore, pre/post-reboot comparison | [Package Management](skills/android-chroot/references/package-management.md) |
| App Audit & Backup | APK/component metadata inspection, component-level disable, root APK/data backup with `restorecon` | [App Audit & Backup](skills/android-chroot/references/app-audit-and-backup.md) |
| System & Root | Default roles, Doze/`appops`, OEM settings, Magisk/KernelSU/APatch & LSPosed/Vector modules | [System Roles](skills/android-chroot/references/system-roles-and-permissions.md) · [Root Modules](skills/android-chroot/references/root-modules.md) |
| Chroot Ops & Mounts | Persistent daemons without systemd, Android VPN coexistence, charging limits, USB OTG mount namespaces | [Chroot Ops](skills/android-chroot/references/chroot-ops.md) |
| UI & Screen | Foreground app, text/ID targeting, verified taps, swipes, keys, screenshots, screen recording | [UI Operations](skills/android-chroot/references/ui-operations.md) · [Device Interfaces](skills/android-chroot/references/device-interfaces.md) |
| Media & Hardware | Volume, playback, TTS/STT, camera, audio recording, flashlight, vibration | [Device Interfaces](skills/android-chroot/references/device-interfaces.md) |
| Sensors & Comms | IR, NFC, sensors, location, clipboard, notifications, SMS, calls, contacts | Same as above |
| Appearance & Power | Brightness, rotation, display mode, wallpaper, dark mode, battery, power saver, wake, reboot | Same as above |
| Files & Automation | File picker/sharing, SAF, downloads, media scan, USB peripherals, scheduled jobs, alarms, biometrics, Keystore | Same as above |

Actual support depends on the phone kernel, ROM, permissions, and peer device. Tool presence, queryable interfaces, and actual operation success are verified separately; documentation coverage does not imply every action was hardware-tested on every device. Devices without an IR receiver cannot learn remote codes, and enabling a USB NIC gadget does not by itself establish tethering.

## Dependencies & Execution

- Native Android: Reuses `/system/bin/sh` and native tools (`cmd`, `dumpsys`, `pm`, `input`, etc.). The wrapper script clears Linux dynamic-linker variables in the child process.
- chroot: Bundled scripts require only the Python 3 standard library. Network tasks use tools such as `ip`, OpenSSH, `nmap`, `tcpdump`, and `iperf3` as needed—check availability first. On Debian chroots, prefer installing and invoking general tools via Debian `apt`, and verify binary paths to avoid mixing with Termux binaries.
- Termux:API: Requires a compatible app, CLI binaries, permissions, and a working invocation bridge. Never use camera, recording, location, or SMS for self-checks.
- Prefer native commands for Android firewall rules; chroot `nft` backends or extension libraries may be incompatible. See [Bridge Troubleshooting](skills/android-chroot/references/android-bridge.md) for connectivity issues.

Run from the skill directory:

```sh
python3 scripts/phone.py doctor
python3 scripts/phone.py foreground
python3 scripts/ui-controls.py --text 'Settings' --exact --json
```

`phone.py` covers environment checks, package state, restore, snapshot comparison, screenshots, and foreground queries. Other capabilities invoke local tools directly per their reference docs rather than adding wrapper scripts for every action.

## Local Data

Package state records and script screenshots are written to `~/.local/state/android-chroot/` by default, outside the repository. Media files created by Termux apps require another app-writable path outside the repository. Never commit real device identifiers, network configs, contacts, packet captures, photos, or credentials.

Original state is saved before disabling packages; restore verifies the device and Android user and skips already-completed items. UI taps check for a unique target, current state, and coordinate overlap, and do not auto-retry on verification failure. Network changes record prior values first and roll back only the current change.

## Vibration Notifications

- `sh scripts/vibrate.sh 500`: Vibrates for 500 ms; preserves errors and exit code on failure.
- `scripts/codex_notify_filter.py`: Filters sub-task completion notifications.
- `scripts/agy_vibrate_on_stop.sh`: Antigravity (`agy`) Stop hook that calls its sibling Python script, vibrating only when `fullyIdle=true`, `terminationReason=model_stop`, and no errors occurred; outputs empty JSON.

Notification scripts require native `cmd vibrator_manager` and matching permissions; script exit success does not replace verifying physical vibration.

## Verification & Versioning

Run mocked unit tests from the repository root without touching a real phone:

```sh
python3 -m unittest discover -s skills/android-chroot/tests -v
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

For real-device checks, use read-only entry points matching the task; test actual package disabling, camera, audio recording, network switching, and peer connections only under explicit requests. Releases use Git tags: bump the minor version for new features and the patch version for bug fixes, without putting version numbers in the skill name.

Read [Privacy & Commit Rules](AGENTS.md) before committing.

## License

This project uses the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE).
