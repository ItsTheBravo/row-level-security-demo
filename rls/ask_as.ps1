<#
Ask the engine inside Power BI Desktop some questions as other people, with a role switched on.

The engine's ActAs sign-in needs no Windows account or password, so invented people can use it. A later Desktop may not
accept it. A question from nobody ("") is asked as you, with no role. Text that starts with { is a command, such as a refresh.

In  (stdin):  {"role": "Field team", "asks": [{"person": "rep01@example.com", "text": "EVALUATE Stores"}]}
Out (stdout): [{"rows": ["S001<tab>Store 001<tab>Rep 04"], "error": ""}]
#>
param([int] $DesktopPid)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json

# Other reports may be open. Windows knows which file each Desktop was opened with, so use only the one with this folder's file.
$file = [IO.Path]::GetFullPath("$PSScriptRoot\..\powerbi\FieldSalesDemo.pbip")
$desktop = @(Get-CimInstance Win32_Process -Filter "Name = 'PBIDesktop.exe'" | Where-Object {
    "$($_.CommandLine)".IndexOf($file, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and $DesktopPid -in 0, $_.ProcessId })
if ($desktop.Count -ne 1) {
    [Console]::Error.WriteLine("Open $file from File Explorer, in one Power BI Desktop window, then run this again. It won't touch any other report.")
    exit 1
}
$engine = Get-CimInstance Win32_Process -Filter "Name = 'msmdsrv.exe' AND ParentProcessId = $($desktop[0].ProcessId)"
$port = (Get-NetTCPConnection -OwningProcess $engine.ProcessId -State Listen | Select-Object -First 1).LocalPort
$client = Join-Path (Split-Path $desktop[0].ExecutablePath) 'Microsoft.PowerBI.AdomdClient.dll'
[void][Reflection.Assembly]::Load([IO.File]::ReadAllBytes($client))

function Connect([string] $person) {
    $where = "Data Source=localhost:$port"
    if ($person) {
        $name = [Security.SecurityElement]::Escape($person)
        $where += ";Roles=$($request.role);Authentication Scheme=ActAs;Ext Auth Info=""<Properties><UserName>$name</UserName>" +
            '<BypassAuthorization>true</BypassAuthorization></Properties>"'
    }
    $connection = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection $where
    for ($try = 1; ; $try++) {
        try { $connection.Open(); break }
        catch { if ($try -eq 6) { throw } else { Start-Sleep -Seconds 5 } }  # on a busy PC, Desktop can turn one away for a moment
    }
    $connection
}

$connections = @{}
$answers = New-Object Collections.ArrayList
foreach ($ask in $request.asks) {
    if (-not $connections[$ask.person]) { $connections[$ask.person] = Connect $ask.person }
    $command = $connections[$ask.person].CreateCommand()
    $command.CommandText = $ask.text
    $rows = New-Object Collections.Generic.List[string]
    $problem = ''
    try {
        if ($ask.text.StartsWith('{')) { [void]$command.ExecuteNonQuery() }
        else {
            $reader = $command.ExecuteReader()
            while ($reader.Read()) {
                $values = for ($i = 0; $i -lt $reader.FieldCount; $i++) {
                    $value = $reader.GetValue($i)
                    if ($value -is [DateTime]) { $value.ToString('yyyy-MM-dd') } else { "$value" }
                }
                $rows.Add($values -join "`t")
            }
            $reader.Close()
        }
    }
    catch { $problem = $_.Exception.GetBaseException().Message }
    [void]$answers.Add(@{ rows = $rows.ToArray(); error = $problem })
}
foreach ($connection in $connections.Values) { $connection.Dispose() }
ConvertTo-Json -InputObject $answers.ToArray() -Depth 3 -Compress
