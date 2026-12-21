param(
    [string]$Version = "0.2.0",
    [string]$Python,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $Python) { $Python = Join-Path $RepoRoot ".venv\Scripts\python.exe" }
$AppName = "OpticraftStudio"

if (-not (Test-Path $Python)) {
    throw "Virtual environment Python not found at $Python"
}

$OldPath = $env:PATH
Push-Location $RepoRoot
try {
    $hasPyInstaller = (& $Python -c "import importlib.util; print('1' if importlib.util.find_spec('PyInstaller') else '0')").Trim()
    if ($hasPyInstaller -ne "1") {
        Write-Host "[OpticraftStudio] Installing PyInstaller into .venv..."
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            & uv pip install --python $Python pyinstaller
        } else {
            & $Python -m pip install pyinstaller
        }
        if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller" }
    }

    Write-Host "[OpticraftStudio] Generating application icon..."
    & $Python (Join-Path $PSScriptRoot "generate_icon.py")
    if ($LASTEXITCODE -ne 0) { throw "Icon generation failed" }

    Write-Host "[OpticraftStudio] Building PyInstaller onedir bundle (VTK/OCP may take 1-3 min)..."
    $Base = (& $Python -c "import sys;print(sys.base_prefix)").Trim()
    $env:PATH = "$Base;$Base\Library\bin;$env:SystemRoot\system32;$env:SystemRoot"
    & $Python -m PyInstaller (Join-Path $PSScriptRoot "$AppName.spec") --noconfirm --clean
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }
    $env:PATH = $OldPath

    & $Python (Join-Path $PSScriptRoot "resources.py") (Join-Path $RepoRoot "dist\$AppName")
    if ($LASTEXITCODE -ne 0) { throw "Example and license staging failed" }
    foreach ($exe in @("OpticraftStudio", "OpticraftDLCEditor")) {
        $job = Start-Process -FilePath (Join-Path $RepoRoot "dist\$AppName\$exe.exe") -ArgumentList "--check-bundle" -WindowStyle Hidden -Wait -PassThru
        if ($job.ExitCode -ne 0) { throw "$exe bundle check failed" }
    }
    $ReleaseDir = Join-Path $RepoRoot "release"
    New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
    $ZipPath = Join-Path $ReleaseDir "$AppName-win64-portable-$Version.zip"
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    Write-Host "[OpticraftStudio] Creating portable archive $ZipPath..."
    & $Python -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', 'dist', 'OpticraftStudio')" (Join-Path $ReleaseDir "$AppName-win64-portable-$Version")
    if ($LASTEXITCODE -ne 0) { throw "Portable archive failed" }

    if (-not $SkipInstaller) {
        $Iscc = $null
        $cmd = Get-Command iscc -ErrorAction SilentlyContinue
        if ($cmd) {
            $Iscc = $cmd.Source
        } else {
            $candidates = @(
                (Join-Path $RepoRoot "build\tools\inno\ISCC.exe"),
                "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
                "C:\Program Files\Inno Setup 6\ISCC.exe",
                (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
            )
            $Iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
        }
        if ($Iscc) {
            Write-Host "[OpticraftStudio] Compiling Inno Setup installer..."
            & $Iscc "/DAppVersion=$Version" (Join-Path $PSScriptRoot "installer.iss")
            if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }
        } else {
            throw "Inno Setup 6 (ISCC.exe) not found. Use -SkipInstaller for portable only."
        }
    }

    $Artifacts = @($ZipPath)
    if (-not $SkipInstaller) { $Artifacts += Join-Path $ReleaseDir "$AppName-Setup-$Version.exe" }
    Get-FileHash -LiteralPath $Artifacts -Algorithm SHA256 | ForEach-Object {
        "$($_.Hash)  $(Split-Path $_.Path -Leaf)"
    } | Set-Content -Encoding ascii (Join-Path $ReleaseDir "SHA256SUMS.txt")
    Write-Host "[OpticraftStudio] Done. Artifacts in: $ReleaseDir"
} finally {
    $env:PATH = $OldPath
    Pop-Location
}
