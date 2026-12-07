# Instala Marketplace Vigía: entorno de Python, dependencias, navegador y accesos directos.
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "No encuentro Python. Instálalo desde https://www.python.org/downloads/ (marca 'Add to PATH')." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path "$root\.venv\Scripts\python.exe")) {
    Write-Host "Creando entorno de Python..."
    python -m venv .venv
}
$py = "$root\.venv\Scripts\python.exe"
$pyw = "$root\.venv\Scripts\pythonw.exe"

Write-Host "Instalando dependencias..."
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt
Write-Host "Descargando navegador (solo la primera vez, ~200 MB)..."
& $py -m playwright install chromium

if (-not (Test-Path "$root\assets\icon.ico")) { & $py tools\make_icon.py | Out-Null }

$shell = New-Object -ComObject WScript.Shell
$targets = @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path ([Environment]::GetFolderPath("StartMenu")) "Programs")
)
foreach ($dir in $targets) {
    $lnk = $shell.CreateShortcut((Join-Path $dir "Marketplace Vigía.lnk"))
    $lnk.TargetPath = $pyw
    $lnk.Arguments = "`"$root\run.pyw`""
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$root\assets\icon.ico"
    $lnk.Save()
}

Write-Host "Listo. Abriendo Marketplace Vigía..." -ForegroundColor Green
Start-Process $pyw -ArgumentList "`"$root\run.pyw`"" -WorkingDirectory $root
