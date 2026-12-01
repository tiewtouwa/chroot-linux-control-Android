# Chroot Services, Power Limits, VPN Coexistence, and Mounts

Use this reference when running persistent Linux services inside the chroot, troubleshooting Android VPN/proxy routing alongside chroot tools, protecting battery health on plugged-in devices, or accessing newly attached USB storage across mount namespaces.

## Persistent Services Without systemd

Inside a chroot, `systemd` is typically not PID 1. Start and track long-running daemons explicitly instead of assuming `systemctl` works:

```sh
# Check whether systemd is actually PID 1 (almost always false in chroot)
ps -p 1 -o comm=

# Start a daemon detached with a tracked PID and log file outside the repository
mkdir -p ~/.local/state/android-chroot/services
setsid /usr/bin/my-service --flag >~/.local/state/android-chroot/services/my-service.log 2>&1 < /dev/null &
echo $! > ~/.local/state/android-chroot/services/my-service.pid
```

- Always record the PID file, listening address/port, log path, and exact stop command (`kill "$(cat <pidfile>)"`).
- Bind services to `127.0.0.1` by default; expose on LAN/USB interfaces only when explicitly requested.
- Android Doze and OEM background restrictions can throttle or suspend CPU when the screen turns off. If a service must stay responsive while the screen is off, check active wake locks (`dumpsys power`) or use an existing Termux wake lock (`termux-wake-lock` / `termux-wake-unlock`) rather than disabling system power management globally.
- For boot-time auto-start, check the active root manager's `service.d` directory (see [Root & Xposed Modules](root-modules.md)) only when the user explicitly requests persistence across reboots.

## Android VPN and Proxy Coexistence

When an Android VPN or transparent proxy app is active, chroot traffic may follow different routing tables or DNS settings than Android apps. Diagnose before changing any routes:

```sh
# 1. Inspect Android policy routing rules and VPN interfaces
sh scripts/android-shell.sh -c 'ip -br link; ip rule show'

# 2. Check which route and table a destination actually uses from chroot
ip route get 1.1.1.1

# 3. Check chroot DNS resolver configuration and test resolution
cat /etc/resolv.conf
getent hosts example.com
```

- Look for `tun0` (or similar VPN interfaces) and `uidrange` / `fwmark` rules in `ip rule show`. Root (`uid 0`) processes in chroot often bypass app-scoped VPN rules unless the VPN routes `uid 0` or transparent proxy rules intercept it.
- Record existing `ip rule`, `ip route`, and `/etc/resolv.conf` before making any temporary change, and avoid modifying an active VPN app's own `tun` rules unless explicitly asked.

## Battery Charging Control for Plugged-In Devices

For devices kept plugged in long-term as Linux terminals or servers, charging control sysfs nodes vary widely across SoCs and kernels. Always discover available nodes on the current device first instead of assuming vendor-specific paths:

```sh
# Discover battery power_supply nodes and writable charge-control knobs
sh scripts/android-shell.sh -c '
  for p in /sys/class/power_supply/*; do
    [ -d "$p" ] || continue
    echo "=== $p ==="
    ls -l "$p/" | grep -i -E "charg|suspend|limit|enable|status|capacity" || true
  done
'
```

- Common universal/kernel nodes include `charge_control_limit` (with `charge_control_limit_max`), `input_suspend`, `charging_enabled`, or `battery_charging_enabled`. Meaning and polarity (`0` vs `1`) differ by driver—read the current value and `status` (`Charging` / `Not charging` / `Discharging`) before and after any write.
- Record the original value before changing it. Sysfs writes normally reset on reboot and may be overwritten by OEM charging daemons; verify `dumpsys battery` after changing to confirm whether charging actually paused.
- Never modify voltage or thermal-limit sysfs nodes.

## Mount Namespaces and External USB Storage

Because a chroot often runs in its own mount namespace, newly mounted Android paths or external USB OTG drives may not appear inside chroot even when Android sees them:

```sh
# 1. Check block devices and kernel mount events via Android shell
sh scripts/android-shell.sh -c 'dmesg | grep -i -E "sd[a-z]|usb-storage|scsi|exfat|ntfs|vfat" | tail -n 30'
sh scripts/android-shell.sh -c 'blkid 2>/dev/null || ls /dev/block/sd* 2>/dev/null || true'

# 2. Check Android storage volumes and current mount table
sh scripts/android-shell.sh -c 'sm list-volumes all'
sh scripts/android-shell.sh -c 'mount | grep -E "/mnt/media_rw|/storage|/dev/block/sd" || true'

# 3. Optional: inspect host mount namespace (may return Permission denied under SELinux/chroot)
sh scripts/android-shell.sh -c 'nsenter -t 1 -m -- mount | grep -E "/mnt/media_rw|/storage|/dev/block/sd" || true'
```

- Inspect read-only first (`blkid`, `mount`, `df -h`). Before mounting an external partition manually, create a dedicated mount point outside the repository and pass explicit filesystem type and read-only (`-o ro`) when only reading.
- Always `sync` and `umount` before unplugging a manually mounted USB drive.
