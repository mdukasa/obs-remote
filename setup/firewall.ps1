# Adds (or with -Remove, deletes) the inbound firewall rules OBS Remote needs.
# Runs elevated; setup\core.py (install, the setup window) and uninstall.ps1 call it.
# - The phone page: only the local network, plus Tailscale's 100.64.0.0/10 with -Tailscale (only devices in your
#   tailnet can reach those addresses).
# - OBS's websocket port: closed to the network (docs/AUTH-DESIGN.md 6a), since phones reach OBS through OBS Remote,
#   signed in. A Block rule, because Windows' own "OBS Studio" rules let obs64.exe accept connections on any port,
#   and Block beats Allow. -BlockFrom is every address but the exceptions (-ObsFrom), as comma-separated ranges: a
#   rule can't say "all but". Programs on this PC are never affected: Windows Firewall doesn't filter connections
#   to 127.0.0.1.
# Keep this file ASCII-only (Windows PowerShell 5.1).
param([int]$Port = 8765, [int]$ObsPort = 4455, [switch]$Remove, [switch]$Tailscale,
      [string]$BlockFrom = '', [string]$ObsFrom = '')
$ErrorActionPreference = 'Stop'
$page, $ws, $block = 'OBS Remote - phone page', 'OBS Remote - OBS websocket', 'OBS Remote - OBS websocket closed'
$from = @('LocalSubnet') + $(if ($Tailscale) { '100.64.0.0/10' } else { @() })
# (-File passes each argument as one string, so lists arrive comma-separated)
$blocked = @($BlockFrom -split ',' | Where-Object { $_ })
$exceptions = @($ObsFrom -split ',' | Where-Object { $_ })

foreach ($name in $page, $ws, $block) {
    Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
}
if ($Remove) { exit 0 }
if (-not $blocked.Count) { $blocked = @('0.0.0.0-255.255.255.255', '::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff') }

New-NetFirewallRule -DisplayName $page -Direction Inbound -Action Allow -Protocol TCP `
    -LocalPort $Port -RemoteAddress $from -Profile Any | Out-Null
New-NetFirewallRule -DisplayName $block -Direction Inbound -Action Block -Protocol TCP `
    -LocalPort $ObsPort -RemoteAddress $blocked -Profile Any `
    -Description 'Phones reach OBS through OBS Remote, signed in. Remove with Uninstall.bat.' | Out-Null
if ($exceptions.Count) {  # other machines allowed to drive OBS directly (a Stream Deck PC, Companion...)
    New-NetFirewallRule -DisplayName $ws -Direction Inbound -Action Allow -Protocol TCP `
        -LocalPort $ObsPort -RemoteAddress $exceptions -Profile Any | Out-Null
}
exit 0
