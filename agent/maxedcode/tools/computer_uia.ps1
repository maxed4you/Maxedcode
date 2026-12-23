# UI Automation for tools/computer.py: one JSON request per line in, one JSON answer per line out.
# {"hwnd": N, "max": N} -> {"items": [{t: type, n: name, v: value, r: [l,t,r,b], e: enabled, p: password}], "more": bool}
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

$cache = New-Object Windows.Automation.CacheRequest
foreach ($p in $A::NameProperty, $A::ControlTypeProperty, $A::BoundingRectangleProperty, $A::IsEnabledProperty, $A::IsPasswordProperty) { $cache.Add($p) }
$cache.Add($V::Pattern)
$cache.Add($V::ValueProperty)
$cache.AutomationElementMode = [Windows.Automation.AutomationElementMode]::None

$types = 'Button', 'Edit', 'Hyperlink', 'CheckBox', 'RadioButton', 'ComboBox', 'ListItem', 'TreeItem', 'MenuItem', 'TabItem', 'Document', 'Slider', 'SplitButton', 'DataItem', 'Text'
$kinds = foreach ($t in $types) { New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty, [Windows.Automation.ControlType]::$t) }
$shown = New-Object Windows.Automation.PropertyCondition($A::IsOffscreenProperty, $false)
$cond = New-Object Windows.Automation.AndCondition($shown, (New-Object Windows.Automation.OrCondition([Windows.Automation.Condition[]]$kinds)))

while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        [void][Mx.Dpi]::SetThreadDpiAwarenessContext([IntPtr](-4))
        $ask = ConvertFrom-Json $line
        $root = $A::FromHandle([IntPtr][int64]$ask.hwnd)
        $scope = $cache.Activate()
        try { $all = $root.FindAll([Windows.Automation.TreeScope]::Descendants, $cond) } finally { $scope.Dispose() }
        $items = New-Object Collections.ArrayList
        $more = $false
        foreach ($e in $all) {
            if ($items.Count -ge $ask.max) { $more = $true; break }
            $c = $e.Cached
            $b = $c.BoundingRectangle
            if ($b.IsEmpty -or $b.Width -lt 2 -or $b.Height -lt 2) { continue }
            $value = ''
            if (-not $c.IsPassword) {
                $got = $e.GetCachedPropertyValue($V::ValueProperty, $true)
                if ($got -is [string]) { $value = $got; if ($value.Length -gt 400) { $value = $value.Substring(0, 400) } }
            }
            $name = [string]$c.Name
            if ($name.Length -gt 400) { $name = $name.Substring(0, 400) }
            [void]$items.Add(@{ t = $c.ControlType.ProgrammaticName.Replace('ControlType.', ''); n = $name; v = $value
                    r = @([int]$b.Left, [int]$b.Top, [int]$b.Right, [int]$b.Bottom); e = $c.IsEnabled; p = $c.IsPassword })
        }
        $answer = @{ items = $items; more = $more }
    }
    catch { $answer = @{ error = [string]$_.Exception.Message } }
    $out.WriteLine((ConvertTo-Json $answer -Depth 5 -Compress))
}
