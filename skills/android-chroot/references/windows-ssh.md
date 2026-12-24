# Windows SSH over USB

Use this when the phone is the SSH client and Windows is the server. First [verify the current USB peer](networking.md#missing-or-intermittent-usb-peer). Windows can accept a local SSH connection without internet. Installing a missing component from Windows Update requires access to its source.

## Which server is installed?

Run these checks on the PC in elevated Windows PowerShell. If needed, open it locally with `Start-Process powershell -Verb RunAs` and leave UAC approval to the user. With keyboard emulation, verify focus and send each line separately.

```powershell
Get-CimInstance Win32_Service -Filter "Name='sshd'" | Select-Object State,StartMode,PathName,ProcessId
Get-WindowsCapability -Online -Name 'OpenSSH.Server*'
```

Use the service's `PathName` to identify the executable. The [Windows optional feature](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse) normally uses `System32\OpenSSH`. A [standalone MSI](https://github.com/PowerShell/Win32-OpenSSH/wiki/Install-Win32-OpenSSH-Using-MSI) can register a service in `Program Files\OpenSSH` even when the capability shows `NotPresent`. `ssh -V` reports the client found on PATH.

If installation is requested and both checks show no server, verify the source first. For the online Windows feature use `Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0` and inspect the result including `RestartNeeded`. Recheck the service before installing another copy. For an authorized start, run `Start-Service sshd -PassThru`. Change startup mode only when requested.

## Service fails to start

- For access denied, verify elevation. For error 1053, check `Get-WinEvent -LogName OpenSSH/Operational -MaxEvents 5` and the Windows Application log at the failure time. A loader failure can precede OpenSSH logging.
- Set `$server` to the verified absolute path of `sshd.exe` alone. Run `& $server -t` with the service's config file if nondefault (`-f`), then read `$LASTEXITCODE` immediately. Follow any specific configuration, host key or permission error. Exit `-1073741511` ([0xC0000139](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-erref/596a1078-e883-4972-9bbc-49e60bebca55)) means a required entry point was missing.
- Inspect file versions and package origins in the service directory with `Get-ChildItem -LiteralPath (Split-Path -Parent $server) -File | Select-Object Name,@{n='Version';e={$_.VersionInfo.FileVersion}}`. Check whether `sshd.exe`, `ssh.exe`, `ssh-keygen.exe` and the crypto library came from a compatible release. Libraries can have their own version numbers.
- For a confirmed mismatch, [Microsoft's repair guidance](https://learn.microsoft.com/en-us/troubleshoot/windows-server/system-management-components/openssh-server-service-wont-start-error-1053) depends on the source. For the Windows feature, reapply the latest applicable cumulative update after installing the server. For standalone builds, install the matching client and server together. Avoid copying individual DLLs, broadly resetting permissions or rebooting without authorization.

## Service runs but login fails

1. With the service running, set `$servicePid = (Get-CimInstance Win32_Service -Filter "Name='sshd'").ProcessId`. For a nonzero PID, run `Get-NetTCPConnection -State Listen -OwningProcess $servicePid`. Check the listening address and port (default 22), current adapter profile and effective inbound rule. A rule scoped to an old USB address or interface can miss the new connection. Keep any authorized rule limited to the intended peer and interface.
2. For first use, compare the presented fingerprint with the corresponding public key on the trusted console. For the default Ed25519 key use `ssh-keygen.exe -lf "$env:ProgramData\ssh\ssh_host_ed25519_key.pub"`. Then [verify an authenticated command from the phone](remote-access.md#ssh-from-phone-to-computer). Password authentication uses the account password, distinct from a Windows Hello PIN.

## Remote Desktop from another PC

- Check the [host edition and Remote Desktop setting](https://learn.microsoft.com/en-us/windows-server/remote/remote-desktop-services/remotepc/remote-desktop-allow-access). Windows 10 Pro, Enterprise and Education can host RDP. Home can act as a client only. Check `Get-Service TermService` and the configured listener independently of SSH.
- From the actual Windows client, run `Test-NetConnection -ComputerName $lanAddress -Port 3389` using the host's LAN address and actual port if customized. A phone-side USB test covers a different path. On failure check the route, listener and inbound rule.
- If TCP succeeds, verify the account and password. Windows [restricts blank local passwords](https://learn.microsoft.com/en-us/windows/client-management/mdm/policy-csp-localpoliciessecurityoptions#accounts_limitlocalaccountuseofblankpasswordstoconsolelogononly) by default. Use a strong account password and retain network-level authentication and firewall protections.
- Administrators normally already have access. For other users, inspect the host's Remote Desktop Users group with `Get-LocalGroupMember -SID 'S-1-5-32-555'`. The [built-in SID](https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/understand-security-identifiers) works across display languages. Use [64-bit PowerShell](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.localaccounts/get-localgroupmember?view=powershell-5.1) on 64-bit Windows. Check effective logon rights before changing group membership.
