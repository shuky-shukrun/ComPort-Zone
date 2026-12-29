# Optional, per-user portable runtime. Use -Archive for offline installation.
[CmdletBinding()]
param(
    [string]$Archive,
    [string]$Destination = (Join-Path $env:LOCALAPPDATA 'ComPortZone\runtimes\teraterm-5.7.2-x64')
)
$ErrorActionPreference = 'Stop'
$release = 'teraterm-5.7.2-x64'
$digest = '606b55a30bff0bb9fc8092ade1dbbeadbfc309e338e5b7839d7a10070b88a3d6'
$download = $null
$zip = $null
try {
    if (-not $Archive) {
        $download = [IO.Path]::GetTempFileName()
        $Archive = $download
        $url = "https://github.com/TeraTermProject/teraterm/releases/download/v5.7.2/$release.zip"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $Archive
    }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Archive).Hash -ne $digest) {
        throw "Invalid SHA-256 for $release.zip. Nothing installed."
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $Archive).Path)
    $folder = New-Item -ItemType Directory -Path $Destination -Force
    # The English help contains the bundled libraries' copyright notices.
    foreach ($file in 'ttpmacro.exe', 'ttpcmn.dll', 'portable.ini', 'license.txt', 'teraterm.chm') {
        $entry = $zip.GetEntry("$release/$file")
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $folder.FullName $file), $true)
    }
    Write-Output "Installed the Tera Term 5.7.2 macro runtime and license in $Destination"
}
finally {
    if ($zip) { $zip.Dispose() }
    if ($download) { Remove-Item -LiteralPath $download -Force }
}
