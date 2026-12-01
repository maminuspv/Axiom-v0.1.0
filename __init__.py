$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$StageDir = "D:\staging\axiom-v0.1.0"
New-Item -ItemType Directory -Force -Path "$StageDir\axiom" | Out-Null

$InitPy = @'
"""Axiom (Meridian & Horizon) runtime and thermodynamic IPC modules."""

__title__ = "axiom"
__version__ = "0.1.0"
__author__ = "Matthew B. Minus"
__license__ = "Apache-2.0"

__all__ = [
    "ego_gate",
    "synaptic_engine",
    "peer_conductance_bridge",
    "bridge_broker",
]
'@

[System.IO.File]::WriteAllText("$StageDir\axiom\__init__.py", ($InitPy -replace "`r`n", "`n"), $Utf8NoBom)
Write-Host "[OK] Created $StageDir\axiom\__init__.py (Unix LF)" -ForegroundColor Green