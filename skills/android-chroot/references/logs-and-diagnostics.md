# Logs, Crash Triage, and Deep Battery Profiling

Use this reference when a quick [Read-Only Health Check](health-check.md) is not enough and you need root causes for app crashes, background kills, kernel/hardware errors, wakelocks, or per-app network connections. Run commands from the skill directory via `sh scripts/android-shell.sh -c '...'` and keep all log reads bounded by line count, time window, or target package.

## Bounded Logcat and Kernel Diagnostics

Always pass `-d` (dump and exit) and a line or time bound (`-t`) to `logcat` so commands terminate predictably. Do not stream logs indefinitely unless the user explicitly asks for a time-bounded capture.

```sh
# Recent crash buffer entries (bounded)
sh scripts/android-shell.sh -c 'logcat -b crash -d -t 80 -v time'

# Filter main log by a currently running app PID
sh scripts/android-shell.sh -c '
  pid="$(pidof "$1" | awk "{print \$1}")"
  [ -n "$pid" ] && logcat -d --pid="$pid" -t 100 -v brief || echo "process not running"
' diag com.example.app

# Kernel messages for USB, driver, OOM/LMKD, thermal, or SELinux AVC denials
sh scripts/android-shell.sh -c 'dmesg | grep -i -E "usb|oom|lmkd|thermal|avc: denied" | tail -n 60'
```

- Check `pidof` right before filtering; never reuse stale PIDs across restarts.
- `logcat` and `dmesg` can contain URLs, tokens, or personal app data. Summarize only task-relevant error lines and never write raw dumps into the repository.

## App Crashes, ANRs, and Background Kill Reasons

On Android 11+, `dumpsys activity exit-info` reports why recent processes terminated (crash, ANR, low memory / LMKD, user request, or OEM freezer) without needing full logs:

```sh
# Recent process exit reasons for one package
sh scripts/android-shell.sh -c '
  dumpsys activity exit-info | awk -v pkg="$1" "
    /package: / { show = (\$0 ~ pkg) }
    show { print }
  " | head -n 80
' diag com.example.app

# Recent system crash/ANR summaries in DropBox
sh scripts/android-shell.sh -c 'dumpsys dropbox | head -n 40'

# Inspect ANR traces and native tombstones (list first; read only specific files)
sh scripts/android-shell.sh -c 'ls -lt /data/anr /data/tombstones 2>/dev/null | head -n 20'
```

- Older Android versions may omit `exit-info`; fall back to `logcat -b crash -d -t 80` and `dumpsys dropbox`.
- Distinguish a real crash (`REASON_CRASH` / `REASON_CRASH_NATIVE`) from memory reclamation (`REASON_LOW_MEMORY`) or OEM background restriction (`REASON_EXCESSIVE_RESOURCE_USAGE` / `REASON_FREEZER`).

## Deep Wakelock and Battery Drain Profiling

Inspect active wakelocks, scheduled alarms/jobs, and kernel wakeup sources before recommending app changes:

```sh
# Active Android wake locks
sh scripts/android-shell.sh -c 'dumpsys power | grep -A 20 "Wake Locks:"'

# Top wakeup sources: prefer sysfs (modern GKI kernels), fall back to debugfs
sh scripts/android-shell.sh -c '
  if [ -d /sys/class/wakeup ]; then
    for w in /sys/class/wakeup/wakeup*; do
      [ -r "$w/name" ] || continue
      printf "%s\t%s\t%s\n" "$(cat "$w/total_time_ms" 2>/dev/null || echo 0)" "$(cat "$w/active_count" 2>/dev/null || echo 0)" "$(cat "$w/name" 2>/dev/null)"
    done | sort -rn | head -n 15
  elif [ -r /sys/kernel/debug/wakeup_sources ]; then
    head -n 20 /sys/kernel/debug/wakeup_sources
  else
    echo "wakeup sources unavailable"
  fi
'

# Bounded battery stats summary since last full charge
sh scripts/android-shell.sh -c 'dumpsys batterystats --charged | grep -A 25 "Estimated power use" | head -n 30'

# Scheduled wakeups (alarms and jobs) for a specific package
sh scripts/android-shell.sh -c 'dumpsys alarm | grep -F "$1" | head -n 30' diag com.example.app
sh scripts/android-shell.sh -c 'dumpsys jobscheduler | grep -F "$1" | head -n 30' diag com.example.app
```

- `Estimated power use` is a model estimate, not a hardware ammeter reading. Correlate it with wakelock time, screen-on time, and radio/charging state.
- Do not run `dumpsys batterystats --reset` unless the user explicitly asks to clear history.

## Per-UID Network Connection Tracing

To verify which installed package owns active sockets without running a full packet capture, combine `ss` (run in chroot or Android) with `pm list packages -U`:

```sh
# Map a package to its Android UID
sh scripts/android-shell.sh -c 'pm list packages -U | grep -F "$1"' diag com.example.app

# List active TCP/UDP sockets with UIDs (from chroot)
ss -tunpe 2>/dev/null | head -n 40
```

- On multi-user or work-profile devices, the Linux UID combines user ID and app ID (`uid = userId * 100000 + appId`); pass `--user <uid>` to `pm list packages -U` when inspecting non-primary users.
- If `ss` is absent in chroot, install `iproute2` only when needed or inspect `/proc/net/tcp`, `/proc/net/tcp6`, and `/proc/net/udp` directly.
