# Device Hardware and System Interfaces

Covers media, camera, audio recording, IR, NFC, sensors, communications, notifications, and automation. See [UI Operations](ui-operations.md) for UI targeting and [Package Management](package-management.md) for disabling/restoring apps.

## Invocation Setup

Check required `termux-*` commands with `command -v` first, then confirm the `com.termux.api` app is installed. App installed, command present, permission granted, and successful execution are distinct states and do not substitute for one another. Reuse the existing Termux path first.

Define two helpers in the skill directory so dynamic linker cleanup affects only subprocesses:

```sh
android() { sh scripts/android-shell.sh "$@"; }
termux_api() (
    unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
    "$@"
)
```

If Termux is not in `PATH`, locate the existing installation and invoke its real command path; do not switch UIDs, install another package, or start remote services for this. To test the API path, use a time-limited battery query; never test connectivity with photos, audio recording, location, messaging, or fingerprint prompts.

Read each local script's usage or supported help flag first—do not assume every binary supports `--help`. Most `termux-*` commands are readable shell scripts. A timeout only means the call did not return; the operation may already have started, so inspect current state before retrying.

Store output files outside the repo. When the Termux app needs to read or write files, use an authorized shared-storage path visible to the app, or Termux's own writable private directory (matching its UID/permissions); verify path mapping and free space first, and do not use `/root` paths accessible only to chroot root. Avoid overwriting existing files.

## Apps, UI, and Screen

| Feature | Entry Point | Verification |
|---|---|---|
| Launch apps, open URLs/files | `am start`, `termux-open-url`, `termux-open`; resolve local package and Activity first, pass arguments via argv | `phone.py foreground` and actual screen |
| App inventory, disable, restore, reboot comparison | `phone.py packages/disable/restore/snapshot/compare` | Verify original state, device, and user per [Package Management](package-management.md) |
| Tap by text/ID | `ui-controls.py`; stop on ambiguity or hit-target conflict | Expected UI condition and business outcome |
| Swipe, key events, long press | Native `input`; read local help first; use its long-press syntax when supported, never treat a short tap as a long press | Re-read UI after action |
| Text input | Prefer IME or app's own interface; use clipboard paste only when the user asks to enter text | Verify text and focus; do not assume `input text` supports non-ASCII text |
| Screenshot, foreground app | Read the page with `ui-controls.py` first; use `phone.py screenshot` when the UI tree lacks needed info; `phone.py foreground` for foreground check | Inspect screenshots; foreground Activity does not guarantee it receives all touches |
| Screen recording | `screenrecord --help`; specify duration, size, and output file as requested | Check video duration and playability after exit; native recording omits audio by default |
| Brightness | `termux-brightness` or native `cmd display set-brightness` | Units may differ—check help first; check auto-brightness mode |
| Rotation, resolution, density, refresh rate | `cmd window help`, `cmd display help`, `settings` (`system/accelerometer_rotation`, `system/user_rotation`, `secure/show_rotation_suggestions`) | Record old values and select only supported display modes; auto-rotation and the corner rotation suggestion button are independent toggles—verify via `DisplayRotation` in `dumpsys window displays`; some apps force their own orientation |
| Notification shade, quick settings | `cmd statusbar expand-notifications/expand-settings/collapse`; identify tile components before tapping | Actual screen and corresponding toggle state |

Do not guess coordinates to handle system permission dialogs. When permissions are missing, describe what is missing and follow the normal system grant flow aligned with the user's goal.

## Audio, Speech, Camera, and Recording

- **Volume / audio routing**: `termux-volume` with no arguments queries streams and ranges; `termux-volume music "$LEVEL"` adjusts a specific stream; `termux-audio-info` checks audio capabilities. Handle ring, alarm, media, and call streams separately and record original values.
- **Media playback**: `termux-media-player info` queries state; use `play "$FILE"`, `pause`, `stop` as requested. To control other apps, check `cmd media_session help` and active sessions first, then send supported media keys. An active session does not mean playback is running.
- **Text-to-speech**: `termux-tts-engines` lists engines; `termux-tts-speak -l en "$TEXT"` speaks text. Language availability depends on the active engine and installed voice packs; do not claim audio was heard merely because the request succeeded.
- **Speech recognition**: `termux-speech-to-text` starts voice input and may output multiple partial results. Launch only when dictation is requested, distinguish partial from final text, and confirm it stops afterward.
- For [an existing photo or a computer screen](#reading-a-computer-screen-with-the-phone), check the requested image source first. For new Termux captures, query actual camera IDs with `termux-camera-info`, then run `termux-camera-photo -c "$CAMERA_ID" "$OUTPUT"` as requested. Verify the file was newly generated and inspect it.
- **Audio recording**: Check state with `termux-microphone-record -i`; use the validated fixed-duration call below, and `-q` to stop. Do not stop someone else's active recording. Check completion status, output file, and actual duration.

Before running, set `RECORD_DURATION_SECONDS` per user request and an app-writable `OUTPUT`; do not use Bash's built-in `SECONDS` variable. Duration must be a positive integer without leading zeros; the upper bound prevents signed 32-bit integer overflow when converted to milliseconds. `0` means unlimited recording and is explicitly rejected below.

```bash
(
    if ! [[ ${RECORD_DURATION_SECONDS-} =~ ^[1-9][0-9]{0,6}$ ]] ||
       (( RECORD_DURATION_SECONDS > 2147483 )); then
        printf '%s\n' 'RECORD_DURATION_SECONDS must be an integer between 1 and 2147483 seconds' >&2
        exit 2
    fi
    termux_api termux-microphone-record -f "$OUTPUT" -l "$RECORD_DURATION_SECONDS"
)
```

Recording, speech recognition, and camera calls may be subject to Android background permission restrictions. Never bypass them by disabling system privacy protections, disabling SELinux, or spoofing foreground state.

### Reading a computer screen with the phone

- For "look at the latest photo", inspect the newest completed image by modification time in the current user's camera directory. On a repeat request, compare path and timestamp with the last image. Say if it is unchanged. Leave the camera closed.
- For an authorized new photo, finish any phone-based keyboard input first. Record the foreground app and newest image. A successful `termux-camera-info` query does not guarantee capture permission. If capture is unavailable, resolve `android cmd package resolve-activity --brief --user current -a android.media.action.STILL_IMAGE_CAMERA` and use `android am start -W --user current -a android.media.action.STILL_IMAGE_CAMERA` if available.
- Inspect the [current controls](ui-operations.md) and verify rear camera, photo mode and a unique enabled shutter. If text is blurry, tap to focus only on a clearly visible text area in the current preview, clear of all controls. Allow focus to settle, then press the shutter once. Wait briefly for a new, readable image before considering a retry.
- If asked to return, check the foreground before using Back and verify the original app resumed. Stop if the user took over. Keep images outside the repo, omit secrets and report unreadable text as such.

## Flashlight, Vibration, IR, and NFC

- **Flashlight**: `termux-torch on`/`off`. Toggle on request, check camera contention first, and do not treat command exit as visual proof the light turned on.
- **Vibration**: `termux-vibrate -d "$MILLISECONDS"` or native `cmd vibrator_manager`; read help first. Do Not Disturb (DND) and system intensity settings may affect output; do not force-bypass DND by default.
- **IR blaster**: Check `pm list features` and `termux-infrared-frequencies` first. Transmit with `termux-infrared-transmit -f "$HZ" "$PATTERN"`; frequency and pulse pattern must come from the target device protocol or user-provided data—check units and local ranges. An available transmitter does not mean you have remote codes, nor does having an IR emitter imply IR receive/learning capability.
- **NFC tags**: Check hardware, toggle state, and local `termux-nfc` usage; read NDEF on request, confirm target tag and content before writing, and read back after writing. Do not generalize NFC support into cloning access cards, payment cards, or arbitrary protected tags.

## Sensors, Location, and Clipboard

```sh
termux_api termux-sensor -l
termux_api termux-sensor -s "$SENSOR_NAME" -n 1
```

- Pick sensor names from the local list; do not assume fixed sensor counts or vendor names. Sensors may include accelerometer, gyroscope, magnetic field, light, proximity, step counter, etc.; magnetic field readings are not directly calibrated compass headings.
- Read only needed sensors with a sample limit; for continuous sampling, specify rate and stop conditions. Clean up only sampling started by the current task to avoid disrupting other jobs.
- `termux-location -p gps -r once` gets a fresh fix; `last` returns cached data and is not guaranteed current; `passive` does not actively request updates. Choose per user need and verify timestamp, accuracy, and provider; never query location during self-checks.
- `termux-clipboard-get` reads the clipboard; pipe text via stdin to `termux-clipboard-set` to avoid shell interpolation. The clipboard may contain passwords—do not read or echo it in full during unrelated tasks. Android foreground restrictions may block reads.

## Notifications, Dialogs, and Communications

- **Notifications / toasts / dialogs**: `termux-notification`, `termux-toast`, `termux-dialog`. Assign a dedicated notification ID to avoid overwriting others; remove only that ID. Notification action/button parameters execute commands—never pass unvalidated external text directly.
- **Reading / snoozing notifications**: `termux-notification-list` or locally supported native `cmd notification` subcommands. Do not auto-grant notification listener/assistant permissions to read notifications; avoid echoing unrelated message contents.
- **Do Not Disturb**: Native `cmd notification set_dnd`. Record the previous setting and verify mode parameters first; do not disable DND by default for notification tests.
- **SMS**: Query with installed `termux-sms-list`/`termux-sms-inbox`; send with `termux-sms-send -n "$NUMBER" -s "$SLOT"` supplying body via stdin. Send only to user-specified recipients with user-specified text; verify SIM slot and send result separately—exit 0 does not guarantee delivery.
- **Phone calls**: `termux-telephony-call "$NUMBER"` places a call; invoke only on explicit request to call. When only displaying a number, open the dialer without starting a call.
- **Contacts / call log / cellular state**: `termux-contact-list`, `termux-call-log`, `termux-telephony-cellinfo`, `termux-telephony-deviceinfo`. Read only task-required fields; never write phone numbers, device identifiers, location, or contacts into the project.

## Wallpaper, Appearance, Battery, and Power

- **Wallpaper**: `termux-wallpaper -f "$FILE"`; use `-l` for lock screen if supported locally. Confirm image and target screen, then verify with `dumpsys wallpaper` or visual inspection; without the original image, do not promise full restoration of the old wallpaper.
- **Dark / night mode**: Check `night` options in `cmd uimode help`, query and record the original mode before changing. Wallpaper dimming, screen brightness, and system dark mode are distinct features.
- **Battery / charging**: `dumpsys battery` or `termux-battery-status`; read real state only—never treat mocked values from `cmd battery set` as measurements.
- **Power saving, performance, game mode**: Check local `cmd power help`, `cmd game help`, and modes supported by the target app; modify and verify on request, and do not force performance mode or disable thermal controls by default while troubleshooting.
- **Wake / sleep, screensaver**: Native `cmd power wakeup/sleep`, `cmd dreams`, or explicit `input keyevent`. Waking the screen does not unlock the device; never bypass lock-screen authentication.
- **Wake locks**: `termux-wake-lock`/`termux-wake-unlock`; track wake locks acquired by the current task and use only for sustained tasks.
- **Reboot**: Run only when requested by the user; run `sync` beforehand and keep necessary records and reconnection details. Triggering a reboot from the phone's own chroot immediately drops the session; do not rely on potentially missing background commands or swallow errors. Use `phone.py snapshot --user "$USER_ID"` and `compare` to verify boot ID and state—do not treat a network drop alone as proof of a reboot.

## File Access, Downloads, Sharing, and USB Devices

- **Pick / share files**: `termux-storage-get`, `termux-share`, `termux-open` with user-selected files and target apps. Opening the share sheet does not mean the file was sent.
- **SAF storage**: `termux-saf-*` uses existing or user-granted directory URIs; check each subcommand's usage first. Create, read, write, rename, or delete only when supported by the tool and requested by the user; root path access does not mean Termux has SAF authorization.
- **Downloads / media scan**: Download specified URLs with `termux-download`/`curl` and verify results; pass confirmed files to `termux-media-scan` without recursively scanning unrelated private directories.
- **USB peripherals**: List with `termux-usb -l`; handle authorization and file descriptors per local help. Obtaining a USB FD does not provide a peripheral protocol driver. See [Networking](networking.md) for USB network adapters.
- For large file transfers and sync, see [Remote Access and Network Tools](remote-access.md); do not transfer binaries via the clipboard.

## Scheduled Jobs, Alarms, Biometrics, and Keystore

- **Scheduled scripts**: List existing jobs with `termux-job-scheduler --pending`; specify an explicit script path, unique job ID, network condition, and reboot persistence per request. Scripts must be accessible from the Termux runtime—do not assume chroot `/root` paths are directly executable.
- `--period-ms` is approximate; the installed version enforces a 15-minute minimum for periodic jobs—follow local help and OS constraints and do not promise second-level precision. Cancel only the current job ID; never use `--cancel-all` to clear other jobs.
- **Alarms / timers**: Resolve local apps handling `android.intent.action.SET_ALARM`/`SET_TIMER`, then set them via UI or Intent using the user's requested time and timezone. Verify the created item in the app; do not treat JobScheduler as an exact-time alarm.
- **Biometrics**: `termux-fingerprint` triggers system authentication and checks success, failure, or cancellation; it is not a tool to read fingerprint templates or unlock arbitrary devices.
- **Android Keystore**: Read local `termux-keystore` help first. Generate, sign, verify, or delete under the user-specified alias and verify results; never overwrite or delete existing keys for testing, and never export or output secret material.
