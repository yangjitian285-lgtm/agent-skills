#requires -Version 5.1
<#
PC State Check 3.0 / Windows PowerShell 5.1
Collects local information and writes reports. No downloads, uploads, cleanup,
configuration changes, administrator elevation, or external executable probes.
#>
[CmdletBinding()]
param(
    [string]$OutputDirectory = '',
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding

function Invoke-PCSection {
    param([string]$Title, [scriptblock]$Body, [int]$TimeoutSeconds = 20)
    Write-Host ("  調査中: {0}" -f $Title) -ForegroundColor Cyan
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $worker = $null
    $result = [ordered]@{
        Title = $Title; Status = '未確認'; CollectedAt = ''
        DurationSeconds = 0; Data = $null; Note = ''; ErrorType = ''
    }
    try {
        $worker = Start-Job -InitializationScript {
            $ErrorActionPreference = 'Stop'
            $ProgressPreference = 'SilentlyContinue'
        } -ScriptBlock $Body
        $finished = Wait-Job -Job $worker -Timeout $TimeoutSeconds
        if ($null -eq $finished) {
            $result.Status = '時間切れ'
            $result.Note = '応答時間の上限に達しました。この項目の状態は未確認です。'
        } elseif ($worker.State -ne 'Completed') {
            $result.Note = '権限・機種・Windowsの状態などにより取得できませんでした。'
        } else {
            $payload = @(Receive-Job -Job $worker -ErrorAction Stop)
            if ($payload.Count -eq 1 -and $null -ne $payload[0]) {
                $result.Data = $payload[0] | Select-Object * -ExcludeProperty PSComputerName, RunspaceId, PSShowComputerName
                $result.Status = '取得済み'
            } else {
                $result.Note = '有効な結果が返りませんでした。この項目の状態は未確認です。'
            }
        }
    } catch {
        # Deliberately omit exception messages, which can contain user paths.
        $result.Note = 'この項目を取得できませんでした。ほかの項目の調査を続けます。'
        $result.ErrorType = $_.Exception.GetType().Name
    } finally {
        if ($null -ne $worker) {
            if ($worker.State -eq 'Running' -or $worker.State -eq 'NotStarted') {
                Stop-Job -Job $worker -ErrorAction SilentlyContinue
            }
            Remove-Job -Job $worker -Force -ErrorAction SilentlyContinue
        }
        $watch.Stop()
        $result.DurationSeconds = [math]::Round($watch.Elapsed.TotalSeconds, 1)
        $result.CollectedAt = [DateTimeOffset]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz')
    }
    Write-Host ("    {0}" -f $result.Status)
    [pscustomobject]$result
}

function Add-ReportFinding {
    param($List, [string]$Level, [string]$Title, [string]$Detail)
    [void]$List.Add([pscustomobject]@{ Level = $Level; Title = $Title; Detail = $Detail })
}

function Get-ReportFindings {
    param($Sections)
    $items = New-Object 'System.Collections.Generic.List[object]'
    foreach ($key in $Sections.Keys) {
        $s = $Sections[$key]
        if ($s.Status -ne '取得済み') {
            Add-ReportFinding $items '未確認' ($s.Title + 'を確認できません') $s.Note
        }
    }
    $system = $Sections.System.Data
    $perf = $Sections.Performance.Data
    if ($null -ne $perf -and $null -eq $perf.CpuPercent) {
        Add-ReportFinding $items '未確認' 'CPU全体の使用率は未確認です' 'WindowsからCPU全体の有効な負荷値が返りませんでした。プロセス別の測定結果とは別です。'
    }
    if ($null -ne $system -and $null -ne $system.MemoryUsedPercent) {
        if ($system.MemoryUsedPercent -ge 85) {
            Add-ReportFinding $items '確認推奨' 'メモリ使用率が高めです' '調査時点で85%以上です。使用中アプリを確認し、普段の作業中にも再測定してください。'
        }
    }
    if ($null -ne $perf -and $null -ne $perf.CpuPercent -and $perf.CpuPercent -ge 85) {
        Add-ReportFinding $items '確認推奨' 'CPU使用率が高めです' '短時間の測定値が85%以上です。更新や調査処理の影響もあるため、継続するかタスクマネージャーで確認してください。'
    }
    foreach ($drive in @($Sections.Volumes.Data.Items)) {
        if ($null -eq $drive) { continue }
        if ($null -ne $drive.FreePercent -and ($drive.FreePercent -lt 10 -or $drive.FreeGiB -lt 10)) {
            Add-ReportFinding $items '確認推奨' ($drive.Drive + ' の空き容量が少なめです') ('空き {0} GiB / {1}%。必要なファイルを確認してから整理してください。' -f $drive.FreeGiB, $drive.FreePercent)
        }
    }
    foreach ($disk in @($Sections.Disks.Data.Items)) {
        if ($null -eq $disk) { continue }
        if ($disk.Health -eq 'Warning' -or $disk.Health -eq 'Unhealthy') {
            Add-ReportFinding $items '確認推奨' 'ストレージが注意・異常を報告しています' '必要なデータをバックアップし、メーカーの診断ツールで確認してください。'
        } elseif ($disk.Health -ne 'Healthy') {
            Add-ReportFinding $items '未確認' 'ストレージの健全性は未確認です' 'Windowsから明確な状態が返っていません。未確認は正常という意味ではありません。'
        }
    }
    $battery = $Sections.Battery.Data
    if ($null -ne $battery -and $battery.Detected) {
        if (@($battery.Capacities).Count -eq 0) {
            Add-ReportFinding $items '未確認' 'バッテリーの容量維持率を取得できません' '充電残量と容量維持率は別の値です。容量情報を提供しないPCもあります。'
        }
        foreach ($b in @($battery.Capacities)) {
            if ($null -eq $b) { continue }
            if ($null -eq $b.HealthPercent) {
                Add-ReportFinding $items '未確認' 'バッテリーの容量維持率は未確認です' '設計容量・満充電容量・容量単位の情報が不足しています。'
            } elseif ($b.HealthPercent -gt 110) {
                Add-ReportFinding $items '未確認' 'バッテリー容量の報告値を要確認' '容量維持率が110%を超えています。ファームウェアの報告値の精度を確認してください。'
            } elseif ($b.HealthPercent -lt 80) {
                Add-ReportFinding $items '確認推奨' 'バッテリーの容量維持率が低めです' '満充電容量÷設計容量が80%未満です。寿命の断定ではありません。実際の駆動時間とメーカーの診断も確認してください。'
            }
        }
    }
    $security = $Sections.Security.Data
    if ($null -ne $security) {
        if ($security.Defender.Status -ne '取得済み') {
            Add-ReportFinding $items '未確認' 'Microsoft Defenderの状態は未確認です' '取得不可から保護の有無は判断できません。Windows セキュリティで確認できます。'
        } elseif ($security.Defender.Mode -eq 'Normal' -and $security.Defender.RealtimeEnabled -eq $false) {
            Add-ReportFinding $items '確認推奨' 'Defenderのリアルタイム保護が無効です' 'Windows セキュリティで保護状態を確認してください。他社対策ソフト使用時はDefenderが主担当ではない場合があります。'
        }
        if ($null -ne $security.Defender.SignatureAgeDays -and $security.Defender.SignatureAgeDays -gt 7 -and $security.Defender.Mode -eq 'Normal') {
            Add-ReportFinding $items '確認推奨' 'Defender定義の更新日を確認してください' '報告された定義の経過日数が7日を超えています。Windows セキュリティで更新状態を確認してください。'
        }
        if ($security.FirewallStatus -ne '取得済み') {
            Add-ReportFinding $items '未確認' 'ファイアウォール設定は未確認です' 'Windows セキュリティで確認してください。'
        }
        foreach ($fw in @($security.Firewall)) {
            if ($null -ne $fw -and $fw.Active -eq $true -and $fw.Enabled -eq $false) {
                Add-ReportFinding $items '確認推奨' '接続中のプロファイルでWindowsファイアウォールが無効です' 'ほかのファイアウォール製品や組織の管理設定も含めて確認してください。'
            }
        }
    }
    if ($null -ne $Sections.Events.Data -and $Sections.Events.Data.MatchedCount -gt 0) {
        $updateCount = 0
        foreach ($group in @($Sections.Events.Data.Groups)) {
            if ($group.Provider -eq 'Microsoft-Windows-WindowsUpdateClient' -and $group.EventId -eq 20) { $updateCount += [int]$group.Count }
        }
        if ($updateCount -gt 0) {
            Add-ReportFinding $items '確認推奨' 'Windows更新の履歴を確認してください' ('取得した範囲に更新失敗の記録が{0}件あります。現在も未解決かどうかは、更新の履歴で確認してください。' -f $updateCount)
        }
        Add-ReportFinding $items '参考' '過去7日のシステムエラーログがあります' 'ログ件数だけで故障は判断できません。同じ発生元・イベントIDが繰り返されるか確認してください。'
    }
    if (@($items | Where-Object { $_.Level -eq '確認推奨' }).Count -eq 0) {
        Add-ReportFinding $items '参考' '取得できた値では設定した注意基準への該当なし' '未確認の項目は別途確認してください。この結果は故障・感染がないことの保証ではありません。'
    }
    $items.ToArray()
}

function Invoke-PCCheck {
    $started = [DateTimeOffset]::Now
    if ($env:OS -ne 'Windows_NT') { throw 'このファイルはWindows用です。' }
    Write-Host ''
    Write-Host 'PC状態チェック 3.0' -ForegroundColor Green
    Write-Host '管理者権限・Python・追加インストール不要。通常30～90秒程度です。'
    Write-Host '遅い項目は時間制限で省略します。完了までこの画面を閉じないでください。'
    Write-Host ''
    $sections = [ordered]@{}

    $sections.System = Invoke-PCSection '本体・Windows・CPU・メモリ' {
        $os = Get-CimInstance Win32_OperatingSystem -OperationTimeoutSec 7
        $cs = Get-CimInstance Win32_ComputerSystem -OperationTimeoutSec 7
        $cpus = @(Get-CimInstance Win32_Processor -OperationTimeoutSec 7)
        $version = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        $usable = [double]$os.TotalVisibleMemorySize * 1KB
        $free = [double]$os.FreePhysicalMemory * 1KB
        $usedPercent = $null
        if ($usable -gt 0) { $usedPercent = [math]::Round(100 * (1 - $free / $usable), 1) }
        [pscustomobject]@{
            Manufacturer = [string]$cs.Manufacturer; Model = [string]$cs.Model
            Windows = [string]$os.Caption; Architecture = [string]$os.OSArchitecture
            DisplayVersion = [string]$version.DisplayVersion
            Build = ('{0}.{1}' -f $os.BuildNumber, $version.UBR)
            UptimeHours = [math]::Round(((Get-Date) - $os.LastBootUpTime).TotalHours, 1)
            InstalledMemoryGiB = [math]::Round([double]$cs.TotalPhysicalMemory / 1GB, 2)
            UsableMemoryGiB = [math]::Round($usable / 1GB, 2)
            FreeMemoryGiB = [math]::Round($free / 1GB, 2); MemoryUsedPercent = $usedPercent
            Cpus = @($cpus | ForEach-Object { [pscustomobject]@{
                Name = [string]$_.Name; Cores = $_.NumberOfCores; Threads = $_.NumberOfLogicalProcessors
            } })
        }
    } -TimeoutSeconds 28

    $sections.Performance = Invoke-PCSection '現在の負荷・重いプロセス' {
        $logical = (Get-CimInstance Win32_ComputerSystem -OperationTimeoutSec 5).NumberOfLogicalProcessors
        if ($null -eq $logical -or $logical -lt 1) { throw 'Logical processor count unavailable' }
        $timer = [Diagnostics.Stopwatch]::StartNew()
        $before = @{}
        foreach ($proc in @(Get-Process)) {
            try {
                $before[$proc.Id] = @{
                    Start = $proc.StartTime.ToUniversalTime().Ticks
                    Cpu = $proc.TotalProcessorTime.TotalSeconds; At = $timer.Elapsed.TotalSeconds
                }
            } catch { }
        }
        Start-Sleep -Seconds 3
        $rows = @(foreach ($proc in @(Get-Process)) {
            try {
                $proc.Refresh()
                $memory = [math]::Round($proc.WorkingSet64 / 1MB, 1)
                $cpu = $null
                try {
                    $baseline = $before[$proc.Id]
                    if ($null -ne $baseline -and $baseline.Start -eq $proc.StartTime.ToUniversalTime().Ticks) {
                        $elapsed = $timer.Elapsed.TotalSeconds - $baseline.At
                        $delta = $proc.TotalProcessorTime.TotalSeconds - $baseline.Cpu
                        if ($elapsed -gt 0 -and $delta -ge 0) {
                            $cpu = [math]::Round([math]::Min(100, 100 * $delta / $elapsed / $logical), 3)
                        }
                    }
                } catch { }
                [pscustomobject]@{ Name = [string]$proc.ProcessName; CpuPercent = $cpu; MemoryMiB = $memory }
            } catch { }
        })
        $totalCpu = $null
        try {
            $loads = @(Get-CimInstance Win32_Processor -OperationTimeoutSec 5 | Where-Object { $null -ne $_.LoadPercentage })
            if ($loads.Count -gt 0) {
                $weighted = 0.0; $threads = 0
                foreach ($load in $loads) {
                    $n = [int]$load.NumberOfLogicalProcessors
                    $weighted += [double]$load.LoadPercentage * $n; $threads += $n
                }
                if ($threads -gt 0) { $totalCpu = [math]::Round($weighted / $threads, 1) }
            }
        } catch { }
        [pscustomobject]@{
            CpuPercent = $totalCpu
            TopCpu = @($rows | Where-Object { $null -ne $_.CpuPercent } | Sort-Object CpuPercent -Descending | Select-Object -First 10)
            TopMemory = @($rows | Sort-Object MemoryMiB -Descending | Select-Object -First 10)
        }
    } -TimeoutSeconds 24

    $sections.Volumes = Invoke-PCSection '固定ドライブの容量' {
        $items = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' -OperationTimeoutSec 8 | ForEach-Object {
            $size = [double]$_.Size
            $free = $null; $freePercent = $null; $sizeGiB = $null
            if ($size -gt 0) { $sizeGiB = [math]::Round($size / 1GB, 2) }
            if ($size -gt 0 -and $null -ne $_.FreeSpace) {
                $free = [math]::Round([double]$_.FreeSpace / 1GB, 2)
                $freePercent = [math]::Round(100 * [double]$_.FreeSpace / $size, 1)
            }
            [pscustomobject]@{
                Drive = [string]$_.DeviceID; FileSystem = [string]$_.FileSystem
                SizeGiB = $sizeGiB; FreeGiB = $free; FreePercent = $freePercent
                SystemDrive = $(if ($_.DeviceID -eq $env:SystemDrive) { 'Windowsが入っているドライブ' } else { 'その他のドライブ' })
            }
        })
        if ($items.Count -eq 0) { throw 'No fixed volume data' }
        [pscustomobject]@{ Items = $items }
    }

    $sections.Disks = Invoke-PCSection '物理ストレージの報告状態' {
        $items = @(Get-PhysicalDisk | ForEach-Object {
            $health = [string]$_.HealthStatus
            if ($health -notin @('Healthy', 'Warning', 'Unhealthy', 'Unknown')) { $health = 'Unknown' }
            [pscustomobject]@{
                Model = [string]$_.Model; Type = [string]$_.MediaType
                SizeGiB = [math]::Round([double]$_.Size / 1GB, 2)
                Health = $health; OperationalStatus = (@($_.OperationalStatus) -join ', ')
            }
        })
        if ($items.Count -eq 0) { throw 'No physical disk data' }
        [pscustomobject]@{ Items = $items }
    }

    $sections.Gpu = Invoke-PCSection 'GPU・ドライバー' {
        $items = @(Get-CimInstance Win32_VideoController -OperationTimeoutSec 8 | ForEach-Object {
            $resolution = $null
            if ($_.CurrentHorizontalResolution -gt 0 -and $_.CurrentVerticalResolution -gt 0) {
                $resolution = '{0} x {1}' -f $_.CurrentHorizontalResolution, $_.CurrentVerticalResolution
            }
            [pscustomobject]@{ Name = [string]$_.Name; DriverVersion = [string]$_.DriverVersion; Resolution = $resolution }
        })
        if ($items.Count -eq 0) { throw 'No GPU data' }
        [pscustomobject]@{ Items = $items }
    }

    $sections.Battery = Invoke-PCSection 'バッテリー残量・容量維持率' {
        $batteries = @(Get-CimInstance Win32_Battery -OperationTimeoutSec 7)
        $charge = @(); $capacities = @()
        $statusMap = @{
            1 = '放電中'; 2 = '外部電源あり（充電とは限りません）'; 3 = '満充電'; 4 = '残量低下'
            5 = '残量危険'; 6 = '充電中'; 7 = '充電中・高残量'; 8 = '充電中・低残量'
            9 = '充電中・危険残量'; 10 = '未定義'; 11 = '一部充電済み'
        }
        $i = 0
        foreach ($b in $batteries) {
            $i++
            $percent = $null
            if ($null -ne $b.EstimatedChargeRemaining -and $b.EstimatedChargeRemaining -le 100) { $percent = $b.EstimatedChargeRemaining }
            $charge += [pscustomobject]@{ Battery = ('Battery {0}' -f $i); ChargePercent = $percent; Status = $statusMap[[int]$b.BatteryStatus] }
        }
        if ($batteries.Count -gt 0) {
            try {
                $statics = @(Get-CimInstance -Namespace root/wmi -ClassName BatteryStaticData -OperationTimeoutSec 5)
                $fulls = @(Get-CimInstance -Namespace root/wmi -ClassName BatteryFullChargedCapacity -OperationTimeoutSec 5)
                $i = 0
                foreach ($static in $statics) {
                    $i++
                    $matching = @($fulls | Where-Object { $_.InstanceName -eq $static.InstanceName })
                    $design = $static.DesignedCapacity; $full = $null; $ratio = $null
                    $unit = '未確認'
                    # BATTERY_CAPACITY_RELATIVE = 0x40000000; relative units must not be labeled mWh.
                    if ($null -ne $static.Capabilities) {
                        if (([uint32]$static.Capabilities -band 0x40000000) -ne 0) { $unit = '相対単位' } else { $unit = 'mWh' }
                    }
                    if ($matching.Count -eq 1) { $full = $matching[0].FullChargedCapacity }
                    if ($null -ne $design -and ($design -eq 0 -or $design -eq [uint32]::MaxValue)) { $design = $null }
                    if ($null -ne $full -and ($full -eq 0 -or $full -eq [uint32]::MaxValue)) { $full = $null }
                    if ($null -ne $design -and $design -gt 0 -and $design -ne [uint32]::MaxValue -and $null -ne $full -and $full -gt 0 -and $full -ne [uint32]::MaxValue -and $unit -ne '未確認') {
                        $ratio = [math]::Round(100 * [double]$full / [double]$design, 1)
                    }
                    $capacities += [pscustomobject]@{ Battery = ('Battery capacity {0}' -f $i); DesignCapacity = $design; FullCapacity = $full; Unit = $unit; HealthPercent = $ratio }
                }
            } catch { }
        }
        [pscustomobject]@{ Detected = ($batteries.Count -gt 0); Charge = $charge; Capacities = $capacities }
    } -TimeoutSeconds 25

    $sections.Security = Invoke-PCSection 'セキュリティ設定の報告状態' {
        $defender = [pscustomobject]@{ Status = '未確認'; Mode = $null; AntivirusEnabled = $null; RealtimeEnabled = $null; SignatureUpdated = $null; SignatureAgeDays = $null }
        try {
            $mp = Get-MpComputerStatus
            if ($null -eq $mp) { throw 'Defender returned no status' }
            $signature = $null
            if ($null -ne $mp.AntivirusSignatureLastUpdated -and $mp.AntivirusSignatureLastUpdated.Year -ge 2000) {
                $signature = $mp.AntivirusSignatureLastUpdated.ToUniversalTime().ToString('yyyy-MM-dd HH:mm:ss')
            }
            $age = $null
            if ($null -ne $mp.AntivirusSignatureAge -and $mp.AntivirusSignatureAge -ne [uint32]::MaxValue) { $age = $mp.AntivirusSignatureAge }
            $defender = [pscustomobject]@{
                Status = '取得済み'; Mode = [string]$mp.AMRunningMode
                AntivirusEnabled = $mp.AntivirusEnabled; RealtimeEnabled = $mp.RealTimeProtectionEnabled
                SignatureUpdated = $signature; SignatureAgeDays = $age
            }
        } catch { }
        $activeNames = @(); $activeKnown = $false
        try {
            $profiles = @(Get-NetConnectionProfile)
            $activeNames = @($profiles | ForEach-Object {
                if ([string]$_.NetworkCategory -eq 'DomainAuthenticated') { 'Domain' } else { [string]$_.NetworkCategory }
            } | Select-Object -Unique)
            $activeKnown = $true
        } catch { }
        $firewall = @(); $firewallStatus = '未確認'
        try {
            $firewall = @(Get-NetFirewallProfile -PolicyStore ActiveStore | ForEach-Object {
                $active = $null
                if ($activeKnown) { $active = ([string]$_.Name -in $activeNames) }
                $enabled = $null
                if ($null -ne $_.Enabled) {
                    $flag = [string]$_.Enabled
                    if ($flag -eq 'True' -or $flag -eq '1') { $enabled = $true }
                    elseif ($flag -eq 'False' -or $flag -eq '0') { $enabled = $false }
                }
                [pscustomobject]@{ Profile = [string]$_.Name; Active = $active; Enabled = $enabled }
            })
            if ($firewall.Count -gt 0) { $firewallStatus = '取得済み' }
        } catch { }
        $products = @()
        try { $products = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -OperationTimeoutSec 5 | ForEach-Object { [string]$_.displayName } | Select-Object -Unique) } catch { }
        [pscustomobject]@{ Defender = $defender; Firewall = $firewall; FirewallStatus = $firewallStatus; AntivirusProducts = $products }
    } -TimeoutSeconds 28

    $sections.Python = Invoke-PCSection 'Pythonのコマンド候補（実行しません）' {
        $items = @()
        $commands = @(Get-Command python.exe, python3.exe, py.exe -CommandType Application -All -ErrorAction SilentlyContinue)
        foreach ($cmd in $commands) {
            $kind = 'PATH上の実行ファイル'; $version = $null; $arch = $null
            if ($cmd.Source -like '*\Microsoft\WindowsApps\*') {
                $kind = 'WindowsApps内の候補（エイリアス等・要実行確認）'
            } else {
                try { $version = [Diagnostics.FileVersionInfo]::GetVersionInfo($cmd.Source).ProductVersion } catch { }
                $stream = $null; $reader = $null
                try {
                    $stream = [IO.File]::Open($cmd.Source, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
                    $reader = New-Object IO.BinaryReader($stream)
                    if ($reader.ReadUInt16() -eq 0x5A4D) {
                        $stream.Position = 0x3C; $offset = $reader.ReadInt32()
                        if ($offset -ge 64 -and $offset -lt ($stream.Length - 6)) {
                            $stream.Position = $offset
                            if ($reader.ReadUInt32() -eq 0x00004550) {
                                $machine = $reader.ReadUInt16()
                                switch ($machine) { 0x8664 { $arch = 'x64' }; 0x014c { $arch = 'x86' }; 0xaa64 { $arch = 'ARM64' }; default { $arch = 'その他' } }
                            }
                        }
                    }
                } catch { } finally {
                    if ($null -ne $reader) { $reader.Dispose() } elseif ($null -ne $stream) { $stream.Dispose() }
                }
            }
            $items += [pscustomobject]@{ Command = [string]$cmd.Name; Kind = $kind; Version = $version; Architecture = $arch }
        }
        [pscustomobject]@{ Items = @($items | Sort-Object Command, Kind, Version, Architecture -Unique) }
    }

    $sections.Events = Invoke-PCSection '過去7日のシステムエラー（要約）' {
        $events = @()
        try {
            $events = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Level = @(1, 2); StartTime = (Get-Date).AddDays(-7) } -MaxEvents 500)
        } catch {
            if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
        }
        $groups = @($events | Group-Object ProviderName, Id | ForEach-Object {
            $latest = $_.Group | Sort-Object TimeCreated -Descending | Select-Object -First 1
            [pscustomobject]@{ Provider = [string]$latest.ProviderName; EventId = $latest.Id; Count = $_.Count; Latest = $latest.TimeCreated.ToUniversalTime().ToString('yyyy-MM-dd HH:mm:ss') }
        } | Sort-Object Count -Descending)
        [pscustomobject]@{ MatchedCount = $events.Count; LimitReached = ($events.Count -ge 500); Groups = $groups }
    }

    $report = [pscustomobject][ordered]@{
        Tool = 'PC State Check'; Version = '3.0'; SchemaVersion = 3
        StartedAt = $started.ToString('yyyy-MM-dd HH:mm:ss zzz')
        FinishedAt = [DateTimeOffset]::Now.ToString('yyyy-MM-dd HH:mm:ss zzz')
        Sections = $sections; Findings = @(Get-ReportFindings $sections)
        NotMeasured = @('CPU/GPU温度', 'GPU負荷・VRAM実容量', 'SSD寿命・SMART詳細', 'ウイルス感染の有無', 'Windows更新の最新性', 'インターネット速度', 'Pythonやパッケージの実動作')
    }

    $baseDirectory = $OutputDirectory
    if ([string]::IsNullOrWhiteSpace($baseDirectory)) { $baseDirectory = Join-Path $PSScriptRoot 'reports' }
    $folderName = 'PC_Report_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0, 6)
    try {
        $reportDirectory = Join-Path $baseDirectory $folderName
        [void](New-Item -ItemType Directory -Path $reportDirectory -Force)
    } catch {
        if (-not [string]::IsNullOrWhiteSpace($OutputDirectory)) { throw }
        $baseDirectory = Join-Path $env:LOCALAPPDATA 'PC_State_Reports'
        $reportDirectory = Join-Path $baseDirectory $folderName
        [void](New-Item -ItemType Directory -Path $reportDirectory -Force)
    }
    $jsonPath = Join-Path $reportDirectory 'PC_Report.json'
    $encoding = New-Object System.Text.UTF8Encoding($true)
    [IO.File]::WriteAllText($jsonPath, ($report | ConvertTo-Json -Depth 12), $encoding)
    Write-Host ''
    Write-Host '調査が完了しました。' -ForegroundColor Green
    Write-Host $jsonPath

}

try {
    Invoke-PCCheck
} catch {
    Write-Host ''
    Write-Host 'レポート作成を完了できませんでした。' -ForegroundColor Red
    Write-Host ('エラーの種類: ' + $_.Exception.GetType().Name)
    Write-Host 'ZIPをすべて展開し、書き込みできるフォルダでSTART.batを実行してください。'
    exit 1
}
