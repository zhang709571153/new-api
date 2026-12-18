param([Parameter(Mandatory = $true)][string]$PythonExe)
$ErrorActionPreference = 'Stop'
$realyuRoot = Split-Path -Parent $PSScriptRoot
$realyuBuild = Join-Path $realyuRoot '.lab\windows-client-build'
$realyuDownloads = Join-Path $realyuRoot 'web\public\downloads\realyu'
New-Item -ItemType Directory -Force -Path $realyuBuild | Out-Null
& $PythonExe -m PyInstaller --noconfirm --clean --onefile --console --name realyu-client --paths $realyuDownloads --add-data "$realyuDownloads\models.json;." --icon "$realyuRoot\web\public\brand\app.ico" --workpath "$realyuBuild\work" --specpath $realyuBuild --distpath "$realyuBuild\dist" "$PSScriptRoot\client_windows.py"
if ($LASTEXITCODE -ne 0) { throw 'Windows client build failed.' }
$realyuExecutable = Join-Path $realyuBuild 'dist\realyu-client.exe'
& $realyuExecutable --version
if ($LASTEXITCODE -ne 0) { throw 'Windows client did not start.' }
Copy-Item -LiteralPath $realyuExecutable -Destination (Join-Path $realyuDownloads 'realyu-client.exe') -Force
$realyuManifest = [ordered]@{
    version = '1.3.2'
    platform = 'windows-x64'
    file = 'realyu-client.exe'
    sha256 = (Get-FileHash -LiteralPath $realyuExecutable -Algorithm SHA256).Hash.ToLowerInvariant()
    bytes = (Get-Item -LiteralPath $realyuExecutable).Length
    packager = 'PyInstaller 6.22.3'
}
$realyuManifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $realyuDownloads 'windows-client.json') -Encoding utf8
$realyuManifest | ConvertTo-Json
