# Connection Troubleshooting

- Check raw errors first if self-check fails; confirm you are actually inside the target phone's chroot.
- File exists but cannot execute: check the Android linker and mounts such as `/apex` and `/vendor`. Do not mix Android Bionic and Linux glibc; wrapper scripts clear dynamic linker variables only in a subprocess.
- Shell works but services fail: check Binder, UID, SELinux, and target service permissions. Do not automatically alter mounts, disable SELinux, or recursively `chmod`.
- When `/sys/fs/selinux` is not mounted inside chroot, `getenforce` may falsely report `Disabled`; verify whether `/sys/fs/selinux/enforce` exists before determining actual SELinux status.
- Even with `uid=0`, chroot capability boundaries (`CapEff`/`CapBnd` in `/proc/self/status`) may lack capabilities such as `CAP_SYS_PTRACE`, causing commands that access `/proc/1/ns/*` or switch to the host mount namespace to fail with `Permission denied`; do not bypass permission boundaries—use a standard entry point with the required privileges (such as the corresponding local app UI).
- `/usr/bin/su` inside chroot is not necessarily Android's Magisk/KernelSU `su`; verify the implementation first.
- Termux:API requires a compatible app install, CLI package, and Android permissions. Check the commands and app first, then test the existing path with a time-limited battery query; running `termux-*` directly as root may fail due to UID, broadcast, or socket restrictions, but do not assume it is unavailable beforehand. Clear Linux dynamic linker variables in a subprocess before calling Android/Termux binaries without modifying the session environment.
- Termux file paths must also be accessible to the API app; `/root` writable by chroot is not necessarily visible to the app. On timeout or empty output, preserve the raw error and verify whether the action already took effect instead of retrying blindly.
- Available network commands do not imply connectivity: for USB, distinguish enumeration, interface carrier, DHCP, peer, and upstream; see [Networking](networking.md) for the exact order. Android policy routing cannot be judged from the `main` table alone.
- Chroot's `nft` backend may be incompatible with the kernel, and `legacy` may lack Android extensions; start with read-only checks via native Android `iptables`, and never flush rules or globally switch backends. For SSH, scanning, and packet capture dependencies, see [Remote Access and Network Tools](remote-access.md).
- Use an existing ADB connection only when the current path is unavailable or the user specifies it. With multiple devices, pass `adb -s SERIAL`; `unauthorized` requires authorization on the device.

API reference: [Termux:API](https://github.com/termux/termux-api).
