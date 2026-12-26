from pathlib import Path
import subprocess
here=Path(__file__).resolve().parent
script=r"""
$ErrorActionPreference='Stop'
$listener=Get-NetTCPConnection -LocalPort 18736 -LocalAddress 127.0.0.1 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    $server=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    $path=(Resolve-Path web.py).Path
    if ($server.Name -ne 'pythonw.exe' -or !$server.CommandLine.TrimEnd('"').EndsWith($path)) {throw 'Unexpected server'}
    Stop-Process -Id $server.ProcessId
}
"""
subprocess.run(['powershell.exe','-NoProfile','-Command',script],cwd=here,check=True)
