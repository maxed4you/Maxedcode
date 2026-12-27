# The app window where Electron (desktop/electron) cannot be had: Windows' Smart App Control refuses it on this PC, or
# it could not be downloaded. Windows PowerShell compiles maxedcode.cs in memory and the window draws the page with WebView2:
# all of them are signed by Microsoft. maxedcode/webapp/window.py starts it (`maxed app`); without it: a window of Edge.
#
#   powershell -STA -File maxedcode.ps1 -Python <python.exe> -Agent <local_agent.py> -Data <~\.maxedcode-app> [-Port 3077]
#   powershell -STA -File maxedcode.ps1 -Check          only compile (a test)
param([int]$Port = 3077, [string]$Python = 'python', [string]$Agent = '', [string]$Data = '', [switch]$Check)
$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing, System.Web.Extensions
    $dlls = @('Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.WinForms.dll') | ForEach-Object { Join-Path $Here "lib\$_" }
    Add-Type -Path $dlls
    # The compiler scans the LIB environment variable; a bad entry there fails the compile on some PCs
    $savedLib = $env:LIB; $env:LIB = ''
    try {
        Add-Type -TypeDefinition ([IO.File]::ReadAllText((Join-Path $Here 'maxedcode.cs'))) `
            -ReferencedAssemblies (@('System.Windows.Forms', 'System.Drawing', 'System.Web.Extensions') + $dlls)
    }
    finally { $env:LIB = $savedLib }
    if ($Check) { 'compiled'; exit 0 }
    [MaxedcodeApp]::Start($Here, $Port, $Python, $Agent, $Data)
}
catch {
    [Console]::Error.WriteLine("the WebView2 window did not start: $_")
    exit 1                  # window.py opens the page in a window of Edge then
}
