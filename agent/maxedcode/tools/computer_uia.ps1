# UI Automation for tools/computer.py: one JSON request per line in, one JSON answer per line out.
# {"do": "read", "hwnds": [N, ...], "max": N, "all": bool, "text": N} -> {"items": [{t: type, n: name, v: value, r: [l,t,r,b],
#     e: enabled, p: password, s: state, i: id, w: hwnd, h: what a nameless one has instead of a name, ro: read only, o: scrolled
#     out of view}], "more": bool}      popups of a window go before it: they lie over it; all: also what is out of view;
#     text: characters of a value
# {"do": "reveal", "id": ID}  scrolls it into view -> {"done": bool}
# {"do": "seek", "hwnd": N, "name": NAME}  a row a long list has not made yet, by its whole name -> {"done": bool}
# {"do": "scroll", "hwnd": N, "id": ID, "up": bool}  a page of what ID is in ("" = of the biggest list or text), without the mouse
#     -> {"done": bool, "end": it was at its end already}
# {"do": "set", "id": ID, "value": N}  a slider -> {"done": bool}
# {"do": "press", "id": ID}  presses it without the mouse -> {"done": pattern used, "" when it has none}
# {"do": "fill", "id": ID, "value": TEXT}  the whole text of a field, without the keyboard -> {"done": bool, "v": what it holds now}
#     press, set and fill also take "back": N, the window the user works in: Windows brings the window of a pressed control to the front
# {"do": "front", "hwnd": N}  gives the front back to it
# {"do": "at", "x": N, "y": N} -> {"on": [{t, n, h: help}, ...]}: what is at a point, then what that is in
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
# Dpi: real pixels on a scaled screen, as computer.py counts them. Tree: the found elements as items (a loop of PowerShell
# took 0.25 ms for each, and a window is read again and again while it settles)
Add-Type -ReferencedAssemblies UIAutomationClient, UIAutomationTypes, WindowsBase -TypeDefinition @'
using System;
using System.Collections;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;
namespace Mx {
    public static class Dpi {
        [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr w);
        [DllImport("user32.dll")] static extern void mouse_event(uint flags, int x, int y, uint data, UIntPtr extra);
        // Windows lets a program in the background do it only when the last input was its own: a move of the mouse by nothing,
        // marked as ours (computer_input.MARK). 1 ms, and no key is pressed
        public static void Front(long w) {
            if (w == 0 || GetForegroundWindow() == new IntPtr(w)) return;
            mouse_event(1, 0, 0, 0, new UIntPtr(0x6D786364));
            SetForegroundWindow(new IntPtr(w));
        }
    }
    public class Live { public AutomationElement e; public long w; public string t; }
    public static class Tree {
        public static Dictionary<string, Live> Known = new Dictionary<string, Live>();
        static string Cut(string text, int most) { return text.Length > most ? text.Substring(0, most) : text; }
        static object Got(AutomationElement e, AutomationProperty p) { return e.GetCachedPropertyValue(p, true); }
        public static void Forget(long w) {
            var old = new List<string>();
            foreach (var x in Known) if (x.Value.w == w) old.Add(x.Key);
            foreach (var id in old) Known.Remove(id);
        }
        // false: there was no room for all of them
        public static bool Items(AutomationElementCollection all, long w, HashSet<string> types, int most, int text, ArrayList items) {
            foreach (AutomationElement e in all) {
                if (items.Count >= most) return false;
                var c = e.Cached;
                var b = c.BoundingRectangle;
                bool off = c.IsOffscreen;
                if (!off && (b.IsEmpty || b.Width < 2 || b.Height < 2)) continue;
                string type = c.ControlType.ProgrammaticName.Replace("ControlType.", "");
                if (!types.Contains(type)) type = "Other";
                string value = "", state = "";
                bool only = false;
                if (type != "Text") {
                    if (!c.IsPassword) {
                        value = Cut((Got(e, ValuePattern.ValueProperty) as string) ?? "", type == "Edit" || type == "Document" ? text : 400);
                        if (type == "Edit") only = Got(e, ValuePattern.IsReadOnlyProperty) as bool? == true;
                        else if (type == "Slider") {
                            var level = Got(e, RangeValuePattern.ValueProperty) as double?;
                            if (level != null) value = Math.Round(level.Value, 2).ToString(System.Globalization.CultureInfo.InvariantCulture);
                        }
                        else if (type == "Document" && value == "") {      // Word and the like: a text without a value
                            try {
                                object p;
                                if (e.TryGetCurrentPattern(TextPattern.Pattern, out p)) value = ((TextPattern)p).DocumentRange.GetText(text);
                            } catch (Exception) { }
                        }
                    }
                    var on = Got(e, TogglePattern.ToggleStateProperty) as ToggleState?;
                    if (on != null) state = on == ToggleState.On ? "on" : type == "Button" ? "" : "off";
                    else if (Got(e, SelectionItemPattern.IsSelectedProperty) as bool? == true) state = "selected";
                    if (Got(e, ExpandCollapsePattern.ExpandCollapseStateProperty) as ExpandCollapseState? == ExpandCollapseState.Expanded) state += " expanded";
                    if (c.HasKeyboardFocus && (type == "Edit" || type == "ComboBox" || type == "Document")) state += " focused";
                }
                var run = Got(e, AutomationElement.RuntimeIdProperty) as int[];
                string id = w + "/" + (run == null ? "" : string.Join(".", run));
                if (type != "Text") Known[id] = new Live { e = e, w = w, t = type };
                var item = new Hashtable { { "t", type }, { "n", Cut(c.Name ?? "", 400) }, { "v", value }, { "e", c.IsEnabled }, { "p", c.IsPassword },
                    { "s", state.Trim() }, { "i", id }, { "w", w },
                    { "r", b.IsEmpty ? new int[4] : new int[] { (int)b.Left, (int)b.Top, (int)b.Right, (int)b.Bottom } } };
                if (off) item["o"] = true;
                if (only) item["ro"] = true;
                if (string.IsNullOrEmpty(c.Name)) item["h"] = string.IsNullOrEmpty(c.HelpText) ? c.AutomationId ?? "" : c.HelpText;
                items.Add(item);
            }
            return true;
        }
    }
}
'@
$A = [Windows.Automation.AutomationElement]
$V = [Windows.Automation.ValuePattern]
$Toggle = [Windows.Automation.TogglePattern]
$Select = [Windows.Automation.SelectionItemPattern]
$Expand = [Windows.Automation.ExpandCollapsePattern]
$Invoke = [Windows.Automation.InvokePattern]
$Range = [Windows.Automation.RangeValuePattern]
$Words = [Windows.Automation.TextPattern]

$cache = New-Object Windows.Automation.CacheRequest
foreach ($p in $A::NameProperty, $A::ControlTypeProperty, $A::BoundingRectangleProperty, $A::IsEnabledProperty, $A::IsPasswordProperty,
    $A::RuntimeIdProperty, $A::HasKeyboardFocusProperty, $V::ValueProperty, $Toggle::ToggleStateProperty, $Select::IsSelectedProperty,
    $Expand::ExpandCollapseStateProperty, $A::IsOffscreenProperty, $A::AutomationIdProperty, $A::HelpTextProperty,
    $V::IsReadOnlyProperty, $Range::ValueProperty) { $cache.Add($p) }
$cache.AutomationElementMode = [Windows.Automation.AutomationElementMode]::Full      # kept in $live: pressed later

$types = 'Button', 'Edit', 'Hyperlink', 'CheckBox', 'RadioButton', 'ComboBox', 'ListItem', 'TreeItem', 'MenuItem', 'TabItem', 'Document', 'Slider', 'SplitButton', 'DataItem', 'Text'
$kinds = foreach ($t in $types) { New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty, [Windows.Automation.ControlType]::$t) }
$shown = New-Object Windows.Automation.PropertyCondition($A::IsOffscreenProperty, $false)
# a program's own kinds of controls (Custom, Group, Image ...) count when they can be pressed
$kinds = @($kinds) + (New-Object Windows.Automation.PropertyCondition($A::IsInvokePatternAvailableProperty, $true))
$any = New-Object Windows.Automation.OrCondition([Windows.Automation.Condition[]]$kinds)
$cond = New-Object Windows.Automation.AndCondition($shown, $any)
$names = New-Object 'Collections.Generic.HashSet[string]' (, [string[]]$types)
$live = [Mx.Tree]::Known

function Cut-Text($text, $max) { if ($text.Length -gt $max) { $text.Substring(0, $max) } else { $text } }

function Get-Live($id) { $it = $null; if ($id -and $live.TryGetValue($id, [ref]$it)) { $it } }

function Read-Windows($ask) {
    $items = New-Object Collections.ArrayList
    $more = $false
    foreach ($hwnd in $ask.hwnds) {
        try {
            $root = $A::FromHandle([IntPtr][int64]$hwnd)
            $scope = $cache.Activate()
            $which = if ($ask.all) { $any } else { $cond }
            try { $all = $root.FindAll([Windows.Automation.TreeScope]::Descendants, $which) } finally { $scope.Dispose() }
        }
        catch { if ($hwnd -eq $ask.hwnds[-1]) { throw } else { continue } }      # a popup that has just closed
        [Mx.Tree]::Forget($hwnd)
        if (-not [Mx.Tree]::Items($all, $hwnd, $names, $ask.max, $ask.text, $items)) { $more = $true }
    }
    @{ items = $items; more = $more }
}

# On a thread of its own: Invoke of a button that opens a modal dialog returns only when the dialog is closed.
$pressing = { param($pattern, $how) $pattern.$how() }

function Press-Element($id, $back) {
    $it = Get-Live $id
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
        $until = [Environment]::TickCount + 500
        while (-not $run.AsyncWaitHandle.WaitOne(15) -and [Environment]::TickCount -lt $until) { if ($back) { [Mx.Dpi]::Front($back) } }
        if ($run.IsCompleted) {
            try { [void]$ps.EndInvoke($run) } catch { }
            $failed = $ps.HadErrors
            $ps.Dispose()
            if ($failed) { return @{ done = '' } }
        }
        return @{ done = $how }
    }
    @{ done = '' }
}

function Show-Element($id) {
    $pattern = $null
    if ($null -eq ($it = Get-Live $id) -or -not $it.e.TryGetCurrentPattern([Windows.Automation.ScrollItemPattern]::Pattern, [ref]$pattern)) { return @{ done = $false } }
    $pattern.ScrollIntoView()
    @{ done = $true }
}

function Find-Row($hwnd, $name) {
    $lists = New-Object Windows.Automation.PropertyCondition($A::IsItemContainerPatternAvailableProperty, $true)
    $inside = New-Object Windows.Automation.AndCondition($lists, $shown)
    foreach ($list in $A::FromHandle([IntPtr][int64]$hwnd).FindAll([Windows.Automation.TreeScope]::Descendants, $inside)) {
        $pattern = $null
        try {
            if (-not $list.TryGetCurrentPattern([Windows.Automation.ItemContainerPattern]::Pattern, [ref]$pattern)) { continue }
            $row = $pattern.FindItemByProperty($null, $A::NameProperty, $name)
            if ($null -eq $row) { continue }
            if ($row.TryGetCurrentPattern([Windows.Automation.VirtualizedItemPattern]::Pattern, [ref]$pattern)) { $pattern.Realize() }
            if ($row.TryGetCurrentPattern([Windows.Automation.ScrollItemPattern]::Pattern, [ref]$pattern)) { $pattern.ScrollIntoView() }
            return @{ done = $true }
        }
        catch { continue }           # a list that says it can and cannot
    }
    @{ done = $false }
}

$Scroll = [Windows.Automation.ScrollPattern]
function Get-Scroll($e) {
    $pattern = $null
    if ($e.TryGetCurrentPattern($Scroll::Pattern, [ref]$pattern) -and $pattern.Current.VerticallyScrollable) { $pattern }
}

function Step-Page($ask) {
    $it = Get-Live $ask.id
    $found = $null
    if ($it) {
        $up = [Windows.Automation.TreeWalker]::ControlViewWalker
        for ($e = $it.e; $e -and -not $found; $e = $up.GetParent($e)) { $found = Get-Scroll $e }
    }
    else {
        $can = New-Object Windows.Automation.PropertyCondition($Scroll::VerticallyScrollableProperty, $true)
        $size = 0
        foreach ($e in $A::FromHandle([IntPtr][int64]$ask.hwnd).FindAll([Windows.Automation.TreeScope]::Subtree, (New-Object Windows.Automation.AndCondition($can, $shown)))) {
            $b = $e.Current.BoundingRectangle
            if (-not $b.IsEmpty -and $b.Width * $b.Height -gt $size) { $got = Get-Scroll $e; if ($got) { $found = $got; $size = $b.Width * $b.Height } }
        }
    }
    if (-not $found) { return @{ done = $false } }
    $at = $found.Current.VerticalScrollPercent
    $end = if ($ask.up) { $at -le 0.01 } else { $at -ge 99.99 }
    if (-not $end) { $found.ScrollVertical($(if ($ask.up) { 'LargeDecrement' } else { 'LargeIncrement' })) }
    @{ done = $true; end = $end }
}

function Set-Level($id, $value) {
    $pattern = $null
    if ($null -eq ($it = Get-Live $id) -or -not $it.e.TryGetCurrentPattern($Range::Pattern, [ref]$pattern) -or $pattern.Current.IsReadOnly) { return @{ done = $false } }
    $pattern.SetValue([Math]::Max($pattern.Current.Minimum, [Math]::Min($pattern.Current.Maximum, [double]$value)))
    @{ done = $true }
}

# Only kinds of programs that notice it: a page in Chromium takes the text, and its program never learns of it.
function Set-Text($id, $text) {
    $pattern = $null
    $it = Get-Live $id
    if ($null -eq $it -or $it.e.Current.IsPassword -or $it.e.Current.FrameworkId -notin @('Win32', 'WinForm', 'WPF', 'XAML') -or
        -not $it.e.TryGetCurrentPattern($V::Pattern, [ref]$pattern) -or $pattern.Current.IsReadOnly) { return @{ done = $false } }
    $pattern.SetValue($text)
    @{ done = $true; v = (Cut-Text ([string]$pattern.Current.Value) 20000) }
}

function Get-At($x, $y) {
    $on = New-Object Collections.ArrayList
    $up = [Windows.Automation.TreeWalker]::ControlViewWalker
    $e = $A::FromPoint((New-Object Windows.Point($x, $y)))
    for ($n = 0; $e -and $n -lt 12 -and $on.Count -lt 4; $n++) {
        $c = $e.Current
        $type = $c.ControlType.ProgrammaticName.Replace('ControlType.', '')
        if ($type -eq 'Window') { break }
        if ($c.Name -or $c.HelpText) { [void]$on.Add(@{ t = $type; n = (Cut-Text ([string]$c.Name) 400); h = (Cut-Text ([string]$c.HelpText) 300) }) }
        $e = $up.GetParent($e)
    }
    @{ on = $on }
}

function Get-Value($id) {
    $e = if ($id) { (Get-Live $id).e } else { $A::FocusedElement }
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
            'press' { Press-Element $ask.id $ask.back }
            'value' { Get-Value $ask.id }
            'reveal' { Show-Element $ask.id }
            'seek' { Find-Row $ask.hwnd $ask.name }
            'scroll' { Step-Page $ask }
            'set' { Set-Level $ask.id $ask.value }
            'fill' { Set-Text $ask.id $ask.value }
            'front' { [Mx.Dpi]::Front($ask.hwnd); @{ done = $true } }
            'at' { Get-At $ask.x $ask.y }
            'apps' { Get-Apps }
            'ocr' { Read-Picture $ask.path }
        }
    }
    catch { $answer = @{ error = [string]$_.Exception.Message } }
    if ($ask.back) { [Mx.Dpi]::Front($ask.back) }
    $out.WriteLine((ConvertTo-Json $answer -Depth 5 -Compress))
}
