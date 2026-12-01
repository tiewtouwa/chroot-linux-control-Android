# APK Inspection, Component Control, and Root App Backup

Use this reference to audit installed APKs, disable or re-enable individual app components without disabling an entire package, or back up and restore app APKs and private data with preserved ownership and SELinux labels. Store all backups and state files outside the repository (default `~/.local/state/android-chroot/`).

## APK and Package Metadata Audit

Inspect package registration, APK paths, exported components, permissions, and archive contents read-only before making changes:

```sh
# Confirm active user, APK path(s) (including split APKs), and package metadata
sh scripts/android-shell.sh -c 'am get-current-user'
sh scripts/android-shell.sh -c 'pm path --user "$1" "$2"' audit 0 com.example.app
sh scripts/android-shell.sh -c 'dumpsys package "$1" | grep -E "versionName|userId=|installerPackageName|primaryCpuAbi|codePath="' audit com.example.app

# Inspect declared receivers, services, and requested permissions
sh scripts/android-shell.sh -c '
  dumpsys package "$1" | awk "
    /Receiver Resolver Table:|Service Resolver Table:|requested permissions:/ { show=1 }
    /^$/ { show=0 }
    show { print }
  " | head -n 100
' audit com.example.app
```

To inspect an APK archive without extra tools, use Python's `zipfile` in chroot against the confirmed APK path (verify the path is readable from chroot first):

```sh
python3 -c '
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as zf:
    for name in zf.namelist()[:60]:
        print(name)
' /path/to/base.apk
```

- Never guess package roles or ad/telemetry behavior from package names alone; verify actual components and permissions on the current device.

## Component-Level Disable and Restore

When disabling a whole system or OEM package risks instability (see [Package Management](package-management.md)), disable only specific verified components (such as an ad receiver or background service) instead:

```sh
# 1. Inspect current component state before changing
sh scripts/android-shell.sh -c 'dumpsys package "$1" | grep -A 30 "disabledComponents:"' comp com.example.app

# 2. Disable one verified component for the confirmed user
sh scripts/android-shell.sh -c 'pm disable-user --user "$1" "$2"' comp 0 'com.example.app/.SomeReceiver'

# 3. Restore to default state
sh scripts/android-shell.sh -c 'pm default-state --user "$1" "$2"' comp 0 'com.example.app/.SomeReceiver'
```

- Record the user ID and exact `<package>/<component>` string before disabling.
- Re-read `dumpsys package` afterward; some system-protected components reject `disable-user` or reset after app updates.

## Root App Backup and Restore

For full APK + data backup or migration, always stop the target app first and record its UID/GID before archiving. Never store app backups inside the repository.

```sh
# 1. Force-stop target app and inspect UID/GID and APK paths
sh scripts/android-shell.sh -c 'am force-stop --user "$1" "$2"' bak 0 com.example.app
sh scripts/android-shell.sh -c 'stat -c "%u:%g %a" "/data/user/$1/$2"' bak 0 com.example.app
sh scripts/android-shell.sh -c 'pm path --user "$1" "$2"' bak 0 com.example.app

# 2. Archive credential-encrypted data (exclude cache to reduce size and avoid stale locks)
sh scripts/android-shell.sh -c '
  tar -C "/data/user/$1" --exclude="$2/cache" --exclude="$2/code_cache" -czf "$3" "$2"
' bak 0 com.example.app /path/outside/repo/com.example.app-data.tar.gz
```

When restoring on the same or another device:

1. Install the base and any split APKs first (`pm install` for a single APK, or `pm install-multiple` for splits), then force-stop the app.
2. Read the **new** target directory's UID/GID (`stat -c '%u:%g' "/data/user/$USER_ID/$PKG"`)—UIDs differ across devices and reinstalls.
3. Extract the archive, re-apply the current UID/GID, and restore SELinux labels:

```sh
sh scripts/android-shell.sh -c '
  am force-stop --user "$1" "$2"
  uidgid="$(stat -c "%u:%g" "/data/user/$1/$2")"
  tar -C "/data/user/$1" -xzf "$3"
  chown -R "$uidgid" "/data/user/$1/$2"
  restorecon -R "/data/user/$1/$2"
' restore 0 com.example.app /path/outside/repo/com.example.app-data.tar.gz
```

- Check whether the app also stores data in `/data/user_de/$USER_ID/$PKG` (device-encrypted storage) or `/sdcard/Android/data/$PKG`; back those up separately if needed.
- Android Keystore keys and hardware-backed credentials do not transfer across devices or reinstalls; apps that encrypt local data with Keystore keys may require signing in again.

## Safe SharedPrefs and SQLite Inspection

- Inspect `shared_prefs/*.xml` and `databases/*.db` read-only first (Python's `sqlite3` in chroot works without extra packages; open in read-only URI mode `file:<path>?mode=ro`).
- Before editing any app preference or database: force-stop the app, copy the original file to a timestamped backup outside the repository, apply the change, verify ownership (`chown`) and SELinux label (`restorecon`), and relaunch to confirm.
