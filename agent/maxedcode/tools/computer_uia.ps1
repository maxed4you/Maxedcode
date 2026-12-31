# UI Automation for tools/computer.py: one JSON request per line in, one JSON answer per line out.
# {"do": "read", "hwnds": [N, ...], "max": N} -> {"items": [{t: type, n: name, v: value, r: [l,t,r,b], e: enabled, p: password,
#     s: state, i: id, w: hwnd}], "more": bool}      popups of a window go before it: they lie over it
# {"do": "press", "id": ID}  presses it without the mouse -> {"done": pattern used, "" when it has none}
# {"do": "value", "id": ID}  ("" = the focused one) -> {"v": text, "p": password, "known": bool, "t": type}
# {"do": "apps"} -> {"apps": [[name, AppsFolder id], ...]}: all the Start menu shows
# {"do": "ocr", "path": PNG} -> {"seen": [[{n: text, r: [l,t,r,b]}, ...], ...]}: Windows' own recognizers, each installed language
$ErrorActionPreference = 'Stop'
$out = New-Object IO.StreamWriter([Console]::OpenStandardOutput(), (New-Object Text.UTF8Encoding($false)))
$out.AutoFlush = $true
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, UIAutomationClientsideProviders
# inside powershell.exe .NET does not load these itself: buttons and fields of classic programs were nameless panes
# (the by-name way fails on its first call there: the table of providers goes in directly)
try { [Windows.Automation.ClientSettings]::RegisterClientSideProviders([UIAutomationClientsideProviders.UIAutomationClientSideProviders]::ClientSideProviderDescriptionTable) }
catch { try { [Windows.Automation.ClientSettings]::RegisterClientSideProviders([UIAutomationClientsideProviders.UIAutomationClientSideProviders]::ClientSideProviderDescriptionTable) } catch { } }
# real pixels on a scaled screen, as computer.py counts them
Add-Type -Namespace Mx -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);'
$A = [Windows.Automation.AutomationElement]
$V = [Windows.Automation.ValuePattern]
$Toggle = [Windows.Automation.TogglePattern]
$Select = [Windows.Automation.SelectionItemPattern]
$Expand = [Windows.Automation.ExpandCollapsePattern]
$Invoke = [Windows.Automation.InvokePattern]

$cache = New-Object Windows.Automation.CacheRequest
foreach ($p in $A::NameProperty, $A::ControlTypeProperty, $A::BoundingRectangleProperty, $A::IsEnabledProperty, $A::IsPasswordProperty,
    $A::RuntimeIdProperty, $A::HasKeyboardFocusProperty, $V::ValueProperty, $Toggle::ToggleStateProperty, $Select::IsSelectedProperty,
    $Expand::ExpandCollapseStateProperty) { $cache.Add($p) }
$cache.AutomationElementMode = [Windows.Automation.AutomationElementMode]::Full      # kept in $live: pressed later

$types = 'Button', 'Edit', 'Hyperlink', 'CheckBox', 'RadioButton', 'ComboBox', 'ListItem', 'TreeItem', 'MenuItem', 'TabItem', 'Document', 'Slider', 'SplitButton', 'DataItem', 'Text'
$kinds = foreach ($t in $types) { New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty, [Windows.Automation.ControlType]::$t) }
$shown = New-Object Windows.Automation.PropertyCondition($A::IsOffscreenProperty, $false)
$cond = New-Object Windows.Automation.AndCondition($shown, (New-Object Windows.Automation.OrCondition([Windows.Automation.Condition[]]$kinds)))
$live = @{}

function Cut-Text($text, $max) { if ($text.Length -gt $max) { $text.Substring(0, $max) } else { $text } }

function Read-Windows($ask) {
    $items = New-Object Collections.ArrayList
    $more = $false
    foreach ($hwnd in $ask.hwnds) {
        try {
            $root = $A::FromHandle([IntPtr][int64]$hwnd)
            $scope = $cache.Activate()
            try { $all = $root.FindAll([Windows.Automation.TreeScope]::Descendants, $cond) } finally { $scope.Dispose() }
        }
        catch { if ($hwnd -eq $ask.hwnds[-1]) { throw } else { continue } }      # a popup that has just closed
        foreach ($id in @($live.Keys)) { if ($live[$id].w -eq $hwnd) { $live.Remove($id) } }
        foreach ($e in $all) {
            if ($items.Count -ge $ask.max) { $more = $true; break }
            $c = $e.Cached
            $b = $c.BoundingRectangle
            if ($b.IsEmpty -or $b.Width -lt 2 -or $b.Height -lt 2) { continue }
            $type = $c.ControlType.ProgrammaticName.Replace('ControlType.', '')
            $value = ''
            $state = ''
            if ($type -ne 'Text') {
                if (-not $c.IsPassword) {
                    $got = $e.GetCachedPropertyValue($V::ValueProperty, $true)
                    if ($got -is [string]) { $value = Cut-Text $got 400 }
                }
                $on = $e.GetCachedPropertyValue($Toggle::ToggleStateProperty, $true)
                if ($on -is [Windows.Automation.ToggleState]) { $state = if ($on -eq 'On') { 'on' } elseif ($type -eq 'Button') { '' } else { 'off' } }
                elseif ($e.GetCachedPropertyValue($Select::IsSelectedProperty, $true) -eq $true) { $state = 'selected' }
                $open = $e.GetCachedPropertyValue($Expand::ExpandCollapseStateProperty, $true)
                if ($open -is [Windows.Automation.ExpandCollapseState] -and $open -eq 'Expanded') { $state = "$state expanded".Trim() }
                if ($c.HasKeyboardFocus -and $type -in 'Edit', 'ComboBox', 'Document') { $state = "$state focused".Trim() }
            }
            $id = "$hwnd/" + ($e.GetCachedPropertyValue($A::RuntimeIdProperty) -join '.')
            if ($type -ne 'Text') { $live[$id] = @{ e = $e; w = $hwnd; t = $type } }
            [void]$items.Add(@{ t = $type; n = (Cut-Text ([string]$c.Name) 400); v = $value; e = $c.IsEnabled; p = $c.IsPassword; s = $state
                    i = $id; w = $hwnd; r = @([int]$b.Left, [int]$b.Top, [int]$b.Right, [int]$b.Bottom) })
        }
    }
    @{ items = $items; more = $more }
}

# On a thread of its own: Invoke of a button that opens a modal dialog returns only when the dialog is closed.
$pressing = { param($pattern, $how) $pattern.$how() }

function Press-Element($id) {
    $it = $live[$id]
    if ($null -eq $it) { return @{ error = 'gone' } }
    try { if (-not $it.e.Current.IsEnabled) { return @{ error = 'disabled' } } } catch { return @{ error = 'gone' } }
    $ways = switch ($it.t) {
        'CheckBox' { , @($Toggle::Pattern, 'Toggle'); , @($Invoke::Pattern, 'Invoke') }
        { $_ -in 'RadioButton', 'TabItem' } { , @($Select::Pattern, 'Select'); , @($Invoke::Pattern, 'Invoke') }
        default { , @($Invoke::Pattern, 'Invoke'); , @($Toggle::Pattern, 'Toggle'); , @($Expand::Pattern, 'Expand') }
    }
    foreach ($way in $ways) {
        $pattern = $null
        if (-not $it.e.TryGetCurrentPattern($way[0], [ref]$pattern)) { continue }
        $how = $way[1]
        if ($how -eq 'Expand' -and $pattern.Current.ExpandCollapseState -eq 'Expanded') { $how = 'Collapse' }
        $ps = [PowerShell]::Create().AddScript($pressing).AddArgument($pattern).AddArgument($how)
        $run = $ps.BeginInvoke()
        if ($run.AsyncWaitHandle.WaitOne(500)) {
            try { [void]$ps.EndInvoke($run) } catch { }
            $failed = $ps.HadErrors
            $ps.Dispose()
            if ($failed) { return @{ done = '' } }
        }
        return @{ done = $how }
    }
    @{ done = '' }
}

function Get-Value($id) {
    $e = if ($id) { if ($live[$id]) { $live[$id].e } } else { $A::FocusedElement }
    if ($null -eq $e) { return @{ v = ''; p = $false; known = $false } }
    if ($e.Current.IsPassword) { return @{ v = ''; p = $true; known = $false } }
    $pattern = $null
    $type = $e.Current.ControlType.ProgrammaticName.Replace('ControlType.', '')
    if ($e.TryGetCurrentPattern($V::Pattern, [ref]$pattern)) { return @{ v = (Cut-Text ([string]$pattern.Current.Value) 20000); p = $false; known = $true; t = $type } }
    if ($e.TryGetCurrentPattern([Windows.Automation.TextPattern]::Pattern, [ref]$pattern)) { return @{ v = $pattern.DocumentRange.GetText(20000); p = $false; known = $true; t = $type } }
    @{ v = ''; p = $false; known = $false }
}

function Get-Apps {
    $folder = (New-Object -ComObject Shell.Application).NameSpace('shell:AppsFolder')
    $apps = New-Object Collections.ArrayList
    foreach ($x in $folder.Items()) { [void]$apps.Add(@([string]$x.Name, [string]$x.Path)) }
    @{ apps = $apps }
}

function Wait-Async($task, $type) {
    $as = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
    $net = $as.MakeGenericMethod($type).Invoke($null, @($task))
    [void]$net.Wait(8000)
    $net.Result
}

function Read-Picture($path) {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    [void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
    [void][Windows.Media.Ocr.OcrEngine, Windows.Foundation.UniversalApiContract, ContentType = WindowsRuntime]
    [void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation.UniversalApiContract, ContentType = WindowsRuntime]
    $seen = New-Object Collections.ArrayList
    $file = Wait-Async ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $stream = Wait-Async ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    try {
        $decoder = Wait-Async ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $picture = Wait-Async ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        foreach ($language in @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) | Select-Object -First 4) {
            $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
            $found = Wait-Async ($engine.RecognizeAsync($picture)) ([Windows.Media.Ocr.OcrResult])
            $lines = New-Object Collections.ArrayList
            foreach ($l in $found.Lines) {
                $left = $top = [double]::MaxValue
                $right = $bottom = 0
                foreach ($x in $l.Words) {
                    $b = $x.BoundingRect
                    $left = [Math]::Min($left, $b.X); $top = [Math]::Min($top, $b.Y)
                    $right = [Math]::Max($right, $b.X + $b.Width); $bottom = [Math]::Max($bottom, $b.Y + $b.Height)
                }
                [void]$lines.Add(@{ n = [string]$l.Text; r = @([int]$left, [int]$top, [int]$right, [int]$bottom) })
            }
            [void]$seen.Add($lines)
        }
    }
    finally { $stream.Dispose() }
    @{ seen = $seen }
}

while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        [void][Mx.Dpi]::SetThreadDpiAwarenessContext([IntPtr](-4))
        $ask = ConvertFrom-Json $line
        $answer = switch ($ask.do) {
            'read' { Read-Windows $ask }
            'press' { Press-Element $ask.id }
            'value' { Get-Value $ask.id }
            'apps' { Get-Apps }
            'ocr' { Read-Picture $ask.path }
        }
    }
    catch { $answer = @{ error = [string]$_.Exception.Message } }
    $out.WriteLine((ConvertTo-Json $answer -Depth 5 -Compress))
}
