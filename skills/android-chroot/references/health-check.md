# Read-Only Phone Health Check

Check the table below when the user requests a health check; for single-issue questions (heating, battery drain, etc.), inspect only relevant items. Reuse the existing root/chroot environment—do not run full `phone.py doctor`, dump UI trees, or install tools. Diagnose only; do not clean up, kill processes, disable apps, or change settings.

## Data Collection

Run from the skill directory, routing all Android commands through the existing bridge with a 10-second timeout each. Mark failed items as "unavailable" and continue with the rest—never treat missing data as normal.

```sh
android_read() { timeout 10s sh scripts/android-shell.sh -c 'exec "$@"' health "$@"; }
```

| Item | Read-Only Command | Retained Information |
|---|---|---|
| Battery | `android_read dumpsys battery` | Level and scale, charging status, power source, temperature, health, whether live updates are stopped |
| Thermal | `android_read dumpsys thermalservice` | Current thermal status, current sensor names/types/temperatures; omit history and callback logs |
| Storage | `android_read df -k /data` | Total, available, usage percentage; do not traverse private directories |
| Memory | `android_read cat /proc/meminfo` | `MemTotal`, `MemAvailable`, `SwapTotal`, `SwapFree` |
| CPU | `android_read dumpsys cpuinfo` | Sampling window, total usage, top 5 processes by usage |
| Process Memory | `android_read dumpsys meminfo` | Top 5 processes by total PSS and memory summary; omit full app list |

Services may be absent, deny access, or use different output formats. Note errors or unrecognized fields explicitly; check local help when needed, never guess values. Keep collected data scoped to the current task—do not write files or echo full `dumpsys` output by default.

## Interpretation Rules

- **Battery**: `dumpsys battery` temperature is typically in 0.1°C units; interpret `thermalservice` temperatures using each sensor's own unit—do not blindly divide by 10. `health` is a system status flag, not remaining battery capacity percentage; charge level, a single temperature, or voltage reading cannot prove wear. If `UPDATES STOPPED` appears, note that battery state is mocked, do not judge real battery health from it, and do not auto-reset.
- **Thermals**: Distinguish battery, CPU, and chassis sensors; interpret alongside system thermal status and charging state rather than applying one threshold across all sensors. Thermal status 0–6 corresponds to none, light, moderate, severe, critical, emergency, and shutdown; keep unknown values raw without guessing. Missing data does not mean the device is cool.
- **Storage**: Report `/data` free space and percentage; under 10% free is an investigation hint, not proof of failure. Shared storage typically shares space with `/data`—do not double-count them. When locating large files, inspect only user-specified directories.
- **Memory**: Focus on `MemAvailable`; do not treat low `MemFree`, high cache, or swap usage alone as lag. Do not sum app PSS values as total system memory.
- **Background and Power Drain**: Running processes, cached processes, or a single CPU ranking do not prove abnormal background activity or battery drain. `cpuinfo` may reflect an existing sampling window; note when the window is unclear and do not call it a real-time measurement. Persistent anomalies require a separate time-bounded sample; do not automatically escalate to long-term monitoring or full `batterystats`/log collection.

## Concise Report

Lead with the conclusion, followed by an `Item | Reading | Assessment` table highlighting only anomalies and unavailable items, and finish with at most 3 recommendations. Limit a normal conclusion to "No obvious anomalies observed in readable items"; never invent health scores.

Separate observed facts from unverified causes. For example, "less than 10% free storage" is a fact, while "may affect updates or writes" is an inference; CPU ranking alone cannot assert that an app caused overheating. Do not run this health check when the user only asks to write or edit the skill.
