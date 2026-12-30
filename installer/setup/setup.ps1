# build\Maxedcode_setup.zip: Maxedcode_setup.exe (setup.cs with the program inside) + README.txt.
# installer\build.py runs it on Windows with the program it has gathered.
param([Parameter(Mandatory)][string]$App, [Parameter(Mandatory)][string]$Out)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Split-Path -Parent (Split-Path -Parent $here)

# the program goes into the exe as a zip whose one folder is "app" (setup.cs runs app\install.py)
$work = Join-Path $Out "setup"
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force -Path $work | Out-Null
$inside = Join-Path $work "app"
Copy-Item -Recurse $App $inside
$payload = Join-Path $work "app.zip"
Compress-Archive -Path $inside -DestinationPath $payload

# the same program inside an exe (setup.cs: unpack, bootstrap.ps1, install.py), signed with this PC's certificate
$exe = Join-Path $work "Maxedcode_setup.exe"
$csc = Join-Path ([Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()) "csc.exe"
$log = & $csc -nologo -target:exe -optimize "-out:$exe" "-win32icon:$(Join-Path $root 'desktop\maxedcode.ico')" `
    "-resource:$payload,app.zip" -r:System.IO.Compression.dll -r:System.IO.Compression.FileSystem.dll `
    (Join-Path $here "setup.cs") 2>&1
if ($LASTEXITCODE -ne 0) { Write-Warning "setup.exe did not compile: $($log -join ' ')"; exit 1 }
Remove-Item $payload
# a code-signing certificate "CN=maxedcode" of this PC (made once, like webapp\electron.py does): a signed exe
# passes Smart App Control where an unsigned one is blocked; other PCs still see an unknown publisher
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object { $_.Subject -eq "CN=maxedcode" -and $_.NotAfter -gt (Get-Date).AddDays(30) } |
    Sort-Object NotAfter -Descending | Select-Object -First 1
if (-not $cert) {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=maxedcode" -CertStoreLocation Cert:\CurrentUser\My `
        -KeyExportPolicy NonExportable -NotAfter (Get-Date).AddYears(5)
}
$sig = Set-AuthenticodeSignature -FilePath $exe -Certificate $cert -HashAlgorithm SHA256
if (-not $sig.SignerCertificate) { Write-Warning "setup.exe is not signed: $($sig.StatusMessage)" }
Copy-Item (Join-Path $here "README.txt") $work

$zip = Join-Path $Out "Maxedcode_setup.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path $exe, (Join-Path $work "README.txt") -DestinationPath $zip

Remove-Item -Recurse -Force $work

Write-Output "Done: $zip  ($([math]::Round((Get-Item $zip).Length/1KB,1)) KB): Maxedcode_setup.exe + README.txt"
