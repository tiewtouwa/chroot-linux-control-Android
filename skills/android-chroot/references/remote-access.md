# Scanning, SSH, File Transfer, and Network Diagnostics

Uses Linux tools inside chroot; see [Networking](networking.md) for USB tethering, IP, routing, and firewalls. Variables below must come from user-specified targets and live network inspection. Run the example operations only when authorized for the task.

## Tool Discovery and Dependencies

```sh
command -v ip ss nmap ssh scp sftp sshd rsync curl wget tcpdump ethtool ping traceroute mtr iperf3 socat nc tailscale wg
```

Do not assume tools installed on one phone exist on another. Report missing tools such as `nmap` or `iperf3` first; install required dependencies via the current distro's package manager only when the user asks to use that feature. Do not install software or start services when only inventorying or authoring skills.

## Host Discovery and Port Scanning

Confirm a single address or authorized subnet from USB DHCP/neighbors or user input; never auto-expand to Wi-Fi, VPN, all private ranges, or the public internet.

```sh
ip -4 neigh show dev "$IFACE"
nmap -sn -e "$IFACE" "$AUTHORIZED_CIDR"
nmap -sT -Pn -p "$PORTS" "$TARGET_IP"
```

- `-sn` performs host discovery; `-sT` performs TCP connect scans. Use `-Pn` only for already-confirmed targets, and do not infer an unresponsive host is online from it.
- Default to limited targets and ports; use `-sV` only when service identification is requested. Never auto-add `-A`, full-port scans, vulnerability scripts, credential attempts, or high-concurrency scans.
- To find SSH, check ports `22`/`8022` or user-specified ports on the target first; repeated scanning cannot create an SSH service where no port is open.
- Report distinctions between `open`, `closed`, `filtered`, and no response; discovering an IP does not verify device identity.

## SSH from Phone to Computer

`SSH_TARGET` is a confirmed `user@host` or existing SSH alias. For a USB peer, [check its current address and route](networking.md#missing-or-intermittent-usb-peer) after switching modes. Inspect the effective host, user, port and identity files locally with `ssh -G "$SSH_TARGET"`. Use the requested port or the effective port as `PORT` for login, tunnels and transfers.

When asked to log in, use the authorized credentials and run a harmless command on the confirmed host. `whoami` works with Windows cmd, PowerShell and common Unix shells. Check the exit status and expected account before continuing the requested diagnosis. Bound the whole check, including interactive prompts. For unattended key checks add `-o BatchMode=yes` and report any missing prerequisite promptly.

```sh
ssh -o ConnectTimeout=5 -o NumberOfPasswordPrompts=1 -p "$PORT" "$SSH_TARGET" whoami
```

Reuse existing config, agent, keys and `known_hosts`. Verify first-use fingerprints through a trusted channel. Investigate changed keys without deleting entries or disabling host verification. Use a secure prompt for passwords. Keep credentials out of command arguments, chat, logs and files in the repo.

Report the last confirmed step. A timeout calls for a link, route and filtering check. A refusal calls for checking the listener and port. An SSH banner identifies a responding service. If authentication fails, check the intended account and allowed method. Never guess credentials. For a Windows peer see [Windows SSH](windows-ssh.md).

Remote commands pass through the remote shell; never interpolate filenames or user input into command strings. For complex remote scripts, use an explicit script file or fixed code with properly encoded arguments to avoid multi-layer quoting bugs.

## Running an SSH Server on the Phone

Check `ss -ltnp`, existing `sshd` processes, and configs first—do not launch duplicate servers. When the user requests exposing SSH, confirm listen address, port, and authentication method, reusing existing host keys.

```sh
SSHD_BIN=$(command -v sshd) &&
SSHD_BIN=$(realpath "$SSHD_BIN") &&
"$SSHD_BIN" -t -f "$CONFIG" &&
"$SSHD_BIN" -D -e -f "$CONFIG"
```

`sshd` must be started with an absolute path; locate and canonicalize the binary path first, and start the instance only after config validation succeeds.

Store configs outside the repo; bind to the target USB/LAN address and use the user's existing public-key auth. Do not default to root password login on all interfaces or auto-enable boot persistence. For long-running operation, use whatever service manager actually exists locally and document how to stop it; do not assume `systemctl` works without systemd.

Verify config, listen address, process, and peer connection. On teardown, stop only the instance started for this task—never kill all `sshd` processes or close the sole management channel.

## File Transfer and Directory Sync

- `sftp -P "$PORT" "$SSH_TARGET"`: interactive upload and download, suitable for paths containing special characters.
- `scp -P "$PORT" ...`: copy explicit source and destination; verify remote path handling and client version, never interpolate shell code.
- `rsync -an ...`: preview sync changes first and drop `n` only after confirming direction. Use `--delete` only when mirror deletion is explicitly requested.
- Verify file sizes after copying, and check hashes when needed. Never copy phone data, recordings, photos, or keys into a code repository.

## SSH Tunnels and SOCKS Proxies

```sh
ssh -N -p "$PORT" -o ExitOnForwardFailure=yes -L "127.0.0.1:$LOCAL_PORT:$DEST_HOST:$DEST_PORT" "$SSH_TARGET"
ssh -N -p "$PORT" -o ExitOnForwardFailure=yes -R "127.0.0.1:$REMOTE_PORT:$DEST_HOST:$DEST_PORT" "$SSH_TARGET"
ssh -N -p "$PORT" -o ExitOnForwardFailure=yes -D "127.0.0.1:$LOCAL_PORT" "$SSH_TARGET"
```

Check port availability on both ends first. `-L` targets are reached from the remote side; `-R` targets are reached from the phone side; `-D` opens a local SOCKS proxy. A listening port does not guarantee destination reachability—test an actual request. Bind only required addresses; never auto-enable `-g`, `0.0.0.0`, or modify remote `GatewayPorts`. Record the process so it can be stopped cleanly.

`socat`/`nc` can also be used for explicit TCP/UDP tests or forwarding; confirm installation first and never open arbitrary listeners by default. Tailscale/WireGuard are separate VPN deployments requiring their own clients, configs, and user intent—do not alter existing VPNs just because SSH failed.

## Connectivity, DNS, Throughput, and Link Status

```sh
ping -c 3 -W 2 "$TARGET_IP"
ip route get "$TARGET_IP"
getent ahosts "$HOSTNAME"
curl --connect-timeout 5 --max-time 15 --head "$URL"
traceroute "$TARGET_IP"
mtr --report --report-cycles 5 "$TARGET_IP"
ethtool "$IFACE"
```

- When ICMP is filtered, correlate with TCP/HTTP checks instead of declaring the network down. Negotiated link speed does not equal actual throughput.
- `iperf3 -c "$PEER_IP" -t 10` requires an `iperf3` server already running on the specified peer; add `-R` for reverse testing as needed. Never run speed tests against arbitrary public hosts or start servers unasked.
- Report egress interface, target, direction, and measurement window; phone-side reachability does not prove tethered clients have the same access.

## Packet Capture

Confirm target interface, protocol/host filter, and stop conditions first:

```sh
# FILTER is a single argument (e.g., protocol for a confirmed peer); never expand with eval.
tcpdump -i "$IFACE" -nn -c 50 "$FILTER"
```

Prefer outputting only required headers and counts; when saving captures, use a unique file outside the repo and bound duration, packet count, and file size to avoid unbounded runs. Check dependencies before using `tshark` for parsing. Do not default to capturing all interfaces, application payloads, or decrypted traffic; capture files may contain credentials and must be handled as phone data. Record PIDs for background captures and verify they stop afterward.
