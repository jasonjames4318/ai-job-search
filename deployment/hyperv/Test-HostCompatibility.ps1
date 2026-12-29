# Local capability observations only. Never returns an authorization to deploy.
[CmdletBinding()]
param(
    [switch]$Inspect,
    [switch]$AuthorizeElevatedRead,
    [string]$VolumeLetter
)
$ErrorActionPreference = 'Stop'
$VerbosePreference = 'SilentlyContinue'
$DebugPreference = 'SilentlyContinue'
$WarningPreference = 'SilentlyContinue'
$InformationPreference = 'SilentlyContinue'
if (-not $Inspect) {
    '{"mode":"dry-run","inspection":false,"deploymentAuthorized":false}'
    return
}
try {
    if ($env:OS -ne 'Windows_NT' -or $VolumeLetter -cnotmatch '\A[A-Za-z]\z') { throw 'Unsupported' }
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) -and
        -not $AuthorizeElevatedRead) { throw 'Elevated inspection requires consent' }

    $os = Get-CimInstance -ClassName Win32_OperatingSystem -Property BuildNumber,OperatingSystemSKU,ProductType,TotalVisibleMemorySize,FreePhysicalMemory,DataExecutionPrevention_Available
    $cpu = @(Get-CimInstance -ClassName Win32_Processor -Property Architecture,SecondLevelAddressTranslationExtensions,VirtualizationFirmwareEnabled,NumberOfLogicalProcessors)
    $system = Get-CimInstance -ClassName Win32_ComputerSystem -Property HypervisorPresent
    $drive = @(Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DeviceID='$($VolumeLetter):' AND DriveType=3" -Property FreeSpace)
    if ($drive.Count -ne 1 -or $cpu.Count -eq 0) { throw 'Incomplete inventory' }
    $vmHost = Get-VMHost
    $service = Get-Service -Name vmms
    # Project at the local provider. Never fall back to a general inventory.
    $tpmInitial = 'UNKNOWN'
    try {
        $chips = @(Get-CimInstance -Namespace 'root\CIMV2\Security\MicrosoftTpm' -Query 'SELECT IsEnabled_InitialValue, IsActivated_InitialValue FROM Win32_Tpm' -ErrorAction Stop)
        if ($chips.Count -eq 1 -and $chips[0].IsEnabled_InitialValue -is [bool] -and
            $chips[0].IsActivated_InitialValue -is [bool]) {
            $tpmInitial = ($chips[0].IsEnabled_InitialValue -and $chips[0].IsActivated_InitialValue)
        }
    } catch {
        $tpmInitial = 'UNKNOWN'
    }
    $encrypted = 'UNKNOWN'
    try {
        $volumes = @(Get-CimInstance -Namespace 'root\CIMV2\Security\MicrosoftVolumeEncryption' -Query "SELECT ProtectionStatus, ConversionStatus FROM Win32_EncryptableVolume WHERE DriveLetter='$($VolumeLetter):'" -ErrorAction Stop)
        if ($volumes.Count -eq 1 -and $volumes[0].ProtectionStatus -is [uint32] -and
            $volumes[0].ConversionStatus -is [uint32] -and
            $volumes[0].ProtectionStatus -in @(0,1) -and $volumes[0].ConversionStatus -in @(0,1,2,3,4,5)) {
            $encrypted = ($volumes[0].ProtectionStatus -eq 1 -and $volumes[0].ConversionStatus -eq 1)
        }
    } catch {
        $encrypted = 'UNKNOWN'
    }
    $secureBoot = Confirm-SecureBootUEFI
    $reserved = @('Career-Collector','Career-Analyzer','Career-Validator','Career-Proxy')
    $collisions = @(Get-VM | Where-Object { $_.Name -in $reserved }).Count
    $unsupported = @($cpu | Where-Object {
        $_.Architecture -ne 9 -or $_.SecondLevelAddressTranslationExtensions -ne $true -or
        $_.VirtualizationFirmwareEnabled -ne $true
    }).Count
    $feature = Get-CimInstance -ClassName Win32_OptionalFeature -Filter "Name='Microsoft-Hyper-V-All'" -Property InstallState
    $observations = [ordered]@{
        mode = 'observations-only'
        deploymentAuthorized = $false
        windows11Candidate = ($os.ProductType -eq 1 -and [int]$os.BuildNumber -ge 22000 -and $os.OperatingSystemSKU -in @(4,48,121))
        cpuFeaturesReported = ($unsupported -eq 0)
        logicalProcessors = ($cpu | Measure-Object -Property NumberOfLogicalProcessors -Sum).Sum
        dep = ($os.DataExecutionPrevention_Available -eq $true)
        hyperV = ($feature.InstallState -eq 1 -and $system.HypervisorPresent -eq $true -and $null -ne $vmHost -and $service.Status -eq 'Running')
        secureBoot = ($secureBoot -eq $true)
        tpmInitiallyEnabledAndActivated = $tpmInitial
        # Initial flags alone cannot establish current provisioning readiness.
        tpmReady = 'UNKNOWN'
        encrypted = $encrypted
        usableMiB = [math]::Floor($os.TotalVisibleMemorySize / 1024)
        freeMiB = [math]::Floor($os.FreePhysicalMemory / 1024)
        diskFreeGiB = [math]::Floor($drive[0].FreeSpace / 1GB)
        reservedNameCollisions = $collisions
    }
    $observations | ConvertTo-Json -Compress
} catch {
    throw 'Inspection blocked. Check explicit read permissions, local volume and Windows prerequisites. No deployment authorized.'
}
