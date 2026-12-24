# Network Interfaces, Addressing, and Tethering

Covers USB network adapters, static IPs, routing, DNS, USB/Wi-Fi/Bluetooth tethering, and NAT. See [Remote Access and Network Tools](remote-access.md) for scanning, SSH, file transfer, and packet capture.

To invoke Android commands from the skill directory, define in the current shell:

```sh
android() { sh scripts/android-shell.sh "$@"; }
```

All variables below (`$IFACE`, `$CIDR`, `$GATEWAY`, etc.) must come from live device detection and user goals—never apply example values directly to the phone. When Linux tools like `ip` share the host network namespace, operations directly affect phone connectivity.

## 1. Interface and Permission Probing

- Inspect `ip -j address show`, `ip -j link show`, `ip -j rule show`, `ip -j route show table all`; summarize interfaces, addresses, states, and relevant routes without printing full hardware identifiers.
- Compare interface lists before and after USB attachment. Never assume names like `eth0`, `usb0`, `rndis0`, or `ncm0`.
- Check `/sys/class/net/$IFACE/{operstate,carrier}` and `statistics/{rx_packets,tx_packets,rx_bytes,tx_bytes}`; an existing interface or `UP` state does not guarantee link carrier.
- Check the bound driver with `ethtool -i "$IFACE"` and link status with `ethtool "$IFACE"`. Having RTL8152/8153, ASIX, or CDC drivers present does not guarantee a connected adapter works.
- Distinguish USB roles: the phone is host when attaching a USB NIC, and peripheral when sharing itself as a USB NIC to a computer. Verify OTG, cable, power, and peer drivers separately.
- Beyond UID 0, verify the current process holds `CAP_NET_ADMIN`/`CAP_NET_RAW` and actual command permissions. Never test permissions by creating virtual interfaces or modifying rules.

## 2. IP, Netmask, and DHCP

Save the target interface's addresses, routes, rules, and current session path outside the repo first. Modify only user-specified interfaces and addresses.

```sh
ip address show dev "$IFACE"
ip address add "$CIDR" dev "$IFACE"
ip address del "$CIDR" dev "$IFACE"
```

- `add`/`del` are templates, not commands to run back-to-back; when changing addresses, typically add the new address, verify peer and return path, then delete the old one if requested. Never run `ip addr flush`.
- For Android-managed Wi-Fi/Ethernet, prefer the local Settings UI for static IP or DHCP; `ip` typically changes runtime state only and may be overwritten on reconnect or by system network services.
- Do not start an extra `dhclient`/DHCP client on interfaces already managed by Android DHCP. Confirm the current manager and tool availability before manual DHCP.
- Verify the new address, connectivity, and return path rather than relying on exit codes; rollback must only undo entries added and restore entries removed in this task.

## 3. Routing, DNS, and Proxies

```sh
ip route get "$TARGET_IP"
ip rule show
ip route show table all
```

- Android uses multiple routing tables, UID/fwmark rules, and potentially VPNs. No default route in the `main` table does not prove the phone is offline; chroot traffic may also follow a different path from Android apps or tethered clients.
- Before making changes, determine the routing table, source address, target subnet, and egress interface. Use targeted `ip route add/del ... table "$TABLE"`; never overwrite all default routes or flush rules.
- Chroot's `/etc/resolv.conf` and Android's DNS configuration are separate. Distinguish routing from name resolution using IP reachability and `getent ahosts "$HOSTNAME"`; configure Android DNS via local Wi-Fi/Private DNS settings rather than editing Linux `resolv.conf`.
- `curl --connect-timeout 5 --max-time 15 --head "$URL"` can verify a specific HTTP(S) target. Configure proxies only for explicitly specified commands/apps; do not assume a system proxy covers all protocols.

## 4. USB Tethering: Phone Providing Internet to a Computer or Tablet

When switching from a USB keyboard gadget, warn about loss of wired input, ADB and file transfer, and possible mobile data use. Keep local control. Finish typing, exit HID through its owning tool and verify the original binding was restored. Android's USB status can be misleading while a custom gadget owns the controller. Resolve any pending restoration or mounted USB storage before changing functions.

For a requested switch, resolve `android cmd package resolve-activity --brief --user current -a android.settings.TETHER_SETTINGS`. If available, open it with `android am start -W --user current -a android.settings.TETHER_SETTINGS`. Follow [UI Operations](ui-operations.md) on the actual foreground page. Dismiss a covering USB mode chooser only after identifying it, then re-read the controls. Select **USB tethering** once if enabled and off. Leave Wi-Fi hotspot settings alone.

Verify in order to avoid mistaking a toggle state for working internet:

1. Run `android svc usb getFunctions`; confirm USB enumeration with current `connected`, `configured`, and `functions` fields from `android dumpsys usb`. Some commands write normal output to stderr—interpret exit code and text together.
2. Check `android dumpsys tethering` to confirm the downstream interface is in `TetheredState` with `lastError=0`, and identify the actual upstream.
3. Inspect downstream address, carrier, RX/TX counters, `ip -4 neigh show dev "$IFACE"`, and DHCP client records. Omit MAC addresses, client identifiers, and unrelated historical logs from output.
4. Run a bounded `ping -I "$IFACE" -c 3 -W 2 "$PEER_IP"` against the identified peer address. No ICMP reply does not prove no connectivity—correlate with neighbors, DHCP, and traffic counters.
5. Have the peer access a specified target, then check its DNS, return path, and tethering traffic; without peer-side results, clearly state which layer was verified.

If the setting stays on "Starting", recheck the active functions and tethering service. When the authorized request is still pending and the expected USB function is missing, verify which function the device supports (RNDIS or NCM). Only then set the matching function, e.g. `android svc usb setFunctions rndis` for RNDIS. This can interrupt ADB. Leave persistent defaults alone. Repeat the checks above because setting a function alone supplies no DHCP, DNS or forwarding.

### Missing or intermittent USB peer

- For an Android peer, verify its kernel and ROM support the host role and the selected RNDIS or NCM driver.
- If USB is `configured` but carrier is down or traffic counters stay flat during a test, check the peer's USB role, driver and direct cable connection. On Windows, compare `Get-PnpDevice -PresentOnly`, `Get-NetAdapter` and `Get-NetIPConfiguration` while sharing is active. A disconnected [Code 45](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/cm-prob-phantom) entry after switching modes can be historical. For [Code 10](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/cm-prob-failed-start) on the present composite device, check the USB parent, port and data cable before changing network settings.
- After each replug or mode change, identify the peer again. Match a recent DHCP ACK in `android dumpsys network_stack` (when available) to the current downstream interface and time, or confirm the address on the peer. Ignore old leases and unresolved `INCOMPLETE` or `FAILED` neighbors. Check `ip -4 route get "$PEER_IP"` for the intended interface and source, especially with a VPN.
- For local [SSH login](remote-access.md#ssh-from-phone-to-computer), upstream internet is optional. If the link flaps, resample carrier, counters and the peer address after a few seconds. Report any drop even if an earlier TCP connection succeeded.

## 5. USB Reverse Tethering: Computer Providing Internet to the Phone

Determine the path first: phone as USB host with a USB NIC, or computer as host routing for the phone over a USB network interface. The latter requires computer-side sharing/routing and cannot be achieved merely by enabling "USB tethering" on the phone.

- Gather interfaces and addresses on both ends, confirm the computer has a working upstream, and verify you have access to operate that computer.
- Configure addressing, forwarding, and NAT on the computer via its OS sharing method; verify target routes and DNS on the phone. Android apps may still require system network services to recognize the link—a passing Linux root `curl` does not mean all apps succeed.
- If peer access or a compatible USB network interface is missing, report the missing prerequisites; do not auto-install VPN or ADB bridge services.

## 6. Wi-Fi Connections and Hotspot

Read `android cmd wifi help` first. Inspect status, saved networks, and scan results as needed; redact SSIDs, BSSIDs, and credentials unrelated to the task.

- Wi-Fi toggle: use `android cmd wifi set-wifi-enabled enabled`/`disabled` when supported by local help.
- Connect to a network: use local `connect-network` parameters; never write passwords to the repo, command logs, or final replies. Prefer reusing saved networks or the system Settings UI.
- Wi-Fi hotspot: confirm name, security, band, and upstream in system tethering settings before starting/stopping and verifying clients. `start-softap` may only bring up an AP; an active AP alone does not prove internet sharing is working.
- Scanning, connecting, and toggling hotspot can disrupt active connections—verify the current session path first and never use disconnect-prone actions as self-checks.

## 7. Bluetooth Tethering and NFC/Location/Airplane Mode Toggles

Check local `cmd bluetooth_manager help`, `cmd nfc help`, `cmd location help`, `cmd connectivity help`.

- Bluetooth power and Bluetooth PAN tethering are separate; handle PAN pairing and tethering via system Settings, then verify the peer and resulting network interface.
- For NFC, location, and airplane mode, modify only user-specified items, record old values, and read back results. Turning on location does not mean a location fix was obtained.
- Do not auto-enable debugging modes or grant notification listener/accessibility permissions as shortcuts.

## 8. Firewall, NAT, and Forwarding

Start with read-only checks via native Android commands:

```sh
android iptables -S
android iptables -t nat -S
android ip6tables -S
android cat /proc/sys/net/ipv4/ip_forward
```

Chroot's `iptables` may default to an `nft` backend unsupported by the kernel, and `legacy` may lack Android extensions such as `quota2`. Try native commands first; do not change global alternatives or troubleshoot with `nft flush ruleset` or `iptables -F`.

When the user needs custom forwarding/NAT, determine source subnet, ingress/egress interfaces, protocol, port, upstream, and return path first. Add only clearly identifiable, reversible rules for the task; avoid duplicates and leave existing system tethering, VPN, and accounting chains untouched. Save original forwarding values before changing them, and confirm no other tethering service depends on them before rolling back. IPv4 NAT does not cover IPv6.

Verify rule hit counters, bidirectional client traffic, and DNS; a successful read-only query proves read access only, not write permissions or working sharing.
