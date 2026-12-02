# Other System Operations

Run from the skill directory and choose only commands required by the task:

```sh
sh scripts/android-shell.sh --check
sh scripts/android-shell.sh -c 'dumpsys battery'
sh scripts/android-shell.sh -c 'wm size; wm density'
sh scripts/android-shell.sh -c 'am get-current-user'
sh scripts/android-shell.sh -c 'test -e "$1"' phone '/sdcard/Download/example.txt'
```

- In the argument example, `phone` is `$0` and the file path is `$1`. Confirm Android-to-chroot path mappings first.
- See [Networking](networking.md) for USB NICs, addressing, tethering, and NAT; [Remote Access and Network Tools](remote-access.md) for scanning, SSH, transfers, and packet capture; [Device Interfaces](device-interfaces.md) for hardware, communications, and automation.
- See [Package Management](package-management.md) for modifying and restoring app states, and [UI Operations](ui-operations.md) for UI targeting, tapping, and screenshots.
- Use `input` for swipes and key events, and `am` for launching apps. Check local help and flags first; on some systems `input --help` fails, while running `input` with no arguments prints help. Do not assume `input text` supports non-ASCII text; for Unicode/CJK text, prefer setting the clipboard via the existing bridge (e.g. `termux-clipboard-set`) and sending `input keyevent 279` (`KEYCODE_PASTE`) into a focused field.
- Photos, audio recording, location, etc. run through existing interfaces and remain subject to Android permissions and background restrictions; never use them to test connectivity.
- For vibration, check `cmd vibrator_manager help` first; help output may return a non-zero exit code. Legacy notification scripts that swallow errors and return 0 do not prove hardware activation.
- Consider the active connection before changing network settings or rebooting; flashing is outside normal control tasks.

## Process Inspection

Query Android app processes with native `ps`, `pidof`, and `top`; query Linux programs started inside chroot with Debian's `ps`, `pgrep`, and `top`. Both may see the same PIDs, but command flags and column names differ. An installed, enabled package does not imply a running process.

```sh
sh scripts/android-shell.sh -c 'ps -A -o PID,PPID,USER,STAT,RSS,NAME'
sh scripts/android-shell.sh -c 'pidof "$1"' phone com.example.app
sh scripts/android-shell.sh -c 'top -b -n 1 -m 10'
sh scripts/android-shell.sh -c 'cat "/proc/$1/status"' phone 12345
```

Read `/proc` using PIDs just queried on the device; never reuse stale PIDs, as processes may exit or PIDs may be recycled. Watch for separate processes such as `:service` when inspecting specific apps. `top` here takes a single snapshot—note that when reporting CPU/memory, and bound sample count and interval only when trends are needed. Output only task-relevant processes and fields to avoid disclosing other apps' command-line arguments.
