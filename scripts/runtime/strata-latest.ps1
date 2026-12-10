param(
    [ValidateSet('Start','Status','Unload','Stop','Serve')][string]$Action='Start',
    [string]$Model,
    [int]$ExpectedPid=0,
    [string]$ExpectedStartUtc,
    [string]$ExpectedExecutable,
    [ValidateSet('','catalog','config')][string]$ExpectedConfigFlag,
    [string]$ExpectedConfig
)
$ErrorActionPreference='Stop'
$strataRoot='D:\Codex\strata'
$strataControl=Join-Path $strataRoot 'candidate-0.1.75.2\control'
$strataConfigPath=Join-Path $strataRoot 'strata-coder-uncensored-latest.json'
$strataRuntime=Join-Path $strataRoot 'runtime'
$strataOwnerPath=Join-Path $strataRuntime 'owner.json'
$strataSourceManifestPath=Join-Path $strataRuntime 'controller-source.json'
# The controller's private backend port: model_controller.py's default and the
# documented installation invariant (shared controller 8082, backend 19082).
$strataBackendPort=19082
$strataConfig=Get-Content -LiteralPath $strataConfigPath -Raw | ConvertFrom-Json
$strataCatalogPath=Join-Path $strataRoot 'models.json'
$strataCatalog=if(Test-Path -LiteralPath $strataCatalogPath){Get-Content -LiteralPath $strataCatalogPath -Raw|ConvertFrom-Json}else{$null}
if($Action -eq 'Start' -and -not $Model -and $strataCatalog) {$Model=$strataCatalog.default_model}
if($Model -and (-not $strataCatalog -or $Model -notin @($strataCatalog.models.PSObject.Properties.Name))) {throw 'Requested model is not in the reviewed catalog.'}
$strataBase='http://{0}:{1}' -f $strataConfig.host,$strataConfig.port

# The exact expected receipt is an app-route contract. Without it, the shared
# legacy CLI semantics stay unchanged for authority outside the app; with any
# part of it supplied, Stop refuses unless the whole exact receipt is present.
$strataExpectedNames=@('ExpectedPid','ExpectedStartUtc','ExpectedExecutable','ExpectedConfigFlag','ExpectedConfig')
$strataBoundNames=@($strataExpectedNames|Where-Object {$PSBoundParameters.ContainsKey($_)})
$strataStrict=$strataBoundNames.Count -gt 0
$strataStrictComplete=$strataBoundNames.Count -eq $strataExpectedNames.Count
# WMI (the receipt's source) stores microseconds while the held process handle
# reports FILETIME 100 ns ticks. Allow only that documented precision gap.
$strataStartToleranceTicks=10000

function Read-StrataHealth {
    try { Invoke-RestMethod -Uri "$strataBase/health" -TimeoutSec 3 } catch { $null }
}
function Assert-StrataHealth($Value) {
    $strataAllowed=if($strataCatalog){@($strataCatalog.models.PSObject.Properties.Name)}else{@($strataConfig.model_name)}
    # An explicitly selected, reviewed benchmark can remain selected after unload.
    # Recognize its controller health without publishing it or allowing private
    # startup selections. Authentication/PID/busy/retirement checks remain below.
    if($Value.controller -eq 1 -and $strataCatalog -and $strataCatalog.benchmark_models) {
        $strataAllowed=@($strataAllowed)+@($strataCatalog.benchmark_models.PSObject.Properties.Name)
    }
    if(-not $Value -or $Value.service -ne 'strata' -or $Value.model -notin $strataAllowed -or
       -not $Value.api_key -or $Value.max_context -ne 131072) { throw 'The endpoint is not the expected protected Strata model.' }
}
function Read-StrataHeaders {
    Add-Type -AssemblyName System.Security
    $strataKeyFile=Join-Path $env:LOCALAPPDATA 'Strata\uncensored-api-key.dpapi'
    $strataPlain=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($strataKeyFile),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    $strataKey=[Text.Encoding]::UTF8.GetString($strataPlain)
    if(-not $strataKey) {throw 'The existing protected Strata key is empty.'}
    @{Authorization='Bearer '+$strataKey}
}
function Read-OwnedServer {
    if(-not(Test-Path -LiteralPath $strataOwnerPath)) {throw 'No latest-Strata ownership receipt; no process will be stopped.'}
    $strataOwner=Get-Content -LiteralPath $strataOwnerPath -Raw | ConvertFrom-Json
    $strataProcess=Get-CimInstance Win32_Process -Filter "ProcessId=$($strataOwner.pid)"
    if(-not $strataProcess) {return $null}
    $strataOwnedConfig=if($strataOwner.catalog){$strataCatalogPath}else{$strataConfigPath}
    if($strataProcess.ExecutablePath -ne (Join-Path $strataControl 'python\python.exe') -or
       $strataProcess.CommandLine -notlike "*$strataOwnedConfig*" -or
       ([DateTime]$strataProcess.CreationDate).ToUniversalTime().Ticks -ne ([DateTime]$strataOwner.startUtc).ToUniversalTime().Ticks) {
        throw 'The PID no longer identifies the owned latest-Strata server; preserved.'
    }
    $strataProcess
}

# The exact-receipt route's only native holder. One handle is opened with the
# exact access the operation needs (terminate, limited query, synchronize),
# identity is read through that handle, and termination waits on the same one.
# No process is ever re-found by pid for a destructive action.
$strataGuardTypeDefinition=@'
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;

public sealed class StrataGuardedProcess : IDisposable
{
    private const uint ProcessTerminate = 0x0001;
    private const uint ProcessQueryLimitedInformation = 0x1000;
    private const uint Synchronize = 0x00100000;
    private const uint RequiredAccess = ProcessTerminate | ProcessQueryLimitedInformation | Synchronize;
    private const uint WaitObject0 = 0x00000000;
    private const uint WaitTimeout = 0x00000102;

    [StructLayout(LayoutKind.Sequential)]
    private struct FileTime
    {
        public uint Low;
        public uint High;
        public long Ticks { get { return ((long)High << 32) | Low; } }
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern IntPtr OpenProcess(uint access, bool inheritHandle, uint processId);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetProcessTimes(IntPtr handle, out FileTime creation, out FileTime exit, out FileTime kernel, out FileTime user);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool QueryFullProcessImageName(IntPtr handle, uint flags, StringBuilder name, ref uint size);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool TerminateProcess(IntPtr handle, uint exitCode);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint WaitForSingleObject(IntPtr handle, uint milliseconds);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr handle);
    [DllImport("shell32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern IntPtr CommandLineToArgvW(string commandLine, out int argumentCount);
    [DllImport("kernel32.dll")]
    private static extern IntPtr LocalFree(IntPtr memory);

    private IntPtr handle;

    private StrataGuardedProcess(IntPtr handle)
    {
        this.handle = handle;
    }

    public int ProcessId { get; private set; }
    public long CreationUtcTicks { get; private set; }
    public string ImagePath { get; private set; }

    public static StrataGuardedProcess Open(int processId)
    {
        if (processId <= 0) throw new ArgumentOutOfRangeException("processId");
        IntPtr opened = OpenProcess(RequiredAccess, false, (uint)processId);
        if (opened == IntPtr.Zero)
        {
            int error = Marshal.GetLastWin32Error();
            if (error == 87) return null;
            throw new Win32Exception(error, "OpenProcess failed");
        }
        StrataGuardedProcess guarded = new StrataGuardedProcess(opened);
        guarded.ProcessId = processId;
        try
        {
            guarded.ReadIdentity();
        }
        catch
        {
            guarded.Dispose();
            throw;
        }
        return guarded;
    }

    private void ReadIdentity()
    {
        FileTime creation, exit, kernel, user;
        if (!GetProcessTimes(handle, out creation, out exit, out kernel, out user))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "GetProcessTimes failed");
        CreationUtcTicks = DateTime.FromFileTimeUtc(creation.Ticks).Ticks;
        uint size = 32768;
        StringBuilder name = new StringBuilder((int)size);
        if (!QueryFullProcessImageName(handle, 0, name, ref size))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "QueryFullProcessImageName failed");
        ImagePath = name.ToString();
    }

    public void TerminateAndWait(int milliseconds)
    {
        if (handle == IntPtr.Zero) throw new ObjectDisposedException("StrataGuardedProcess");
        uint current = WaitForSingleObject(handle, 0);
        if (current == WaitObject0) return;
        if (current != WaitTimeout) throw new Win32Exception(Marshal.GetLastWin32Error(), "WaitForSingleObject failed");
        if (!TerminateProcess(handle, 1)) throw new Win32Exception(Marshal.GetLastWin32Error(), "TerminateProcess failed");
        uint waited = WaitForSingleObject(handle, unchecked((uint)milliseconds));
        if (waited == WaitTimeout) throw new TimeoutException("The held process did not exit in time.");
        if (waited != WaitObject0) throw new Win32Exception(Marshal.GetLastWin32Error(), "WaitForSingleObject failed");
    }

    public static string[] SplitCommandLine(string commandLine)
    {
        int count;
        IntPtr argv = CommandLineToArgvW(commandLine, out count);
        if (argv == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error(), "CommandLineToArgvW failed");
        try
        {
            string[] result = new string[count];
            for (int index = 0; index < count; index++)
                result[index] = Marshal.PtrToStringUni(Marshal.ReadIntPtr(argv, index * IntPtr.Size));
            return result;
        }
        finally
        {
            LocalFree(argv);
        }
    }

    public void Dispose()
    {
        if (handle == IntPtr.Zero) return;
        CloseHandle(handle);
        handle = IntPtr.Zero;
        GC.SuppressFinalize(this);
    }

    ~StrataGuardedProcess()
    {
        if (handle != IntPtr.Zero) CloseHandle(handle);
    }
}
'@

function Initialize-StrataGuardType {
    if(-not ('StrataGuardedProcess' -as [type])) {
        Add-Type -TypeDefinition $strataGuardTypeDefinition -Language CSharp
    }
}

function ConvertTo-StrataUtcTicks([string]$Text) {
    $strataParsed=[DateTimeOffset]::MinValue
    if(-not [DateTimeOffset]::TryParse($Text,[Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::RoundtripKind,[ref]$strataParsed)) {
        throw 'The expected start time is not a timestamp.'
    }
    $strataParsed.UtcDateTime.Ticks
}

function ConvertTo-StrataComparePath([string]$Value) {
    if([string]::IsNullOrWhiteSpace($Value)) {return ''}
    $strataFull=[IO.Path]::GetFullPath($Value)
    if($strataFull.StartsWith('\\?\UNC\',[StringComparison]::OrdinalIgnoreCase)) {$strataFull='\\'+$strataFull.Substring(8)}
    elseif($strataFull.StartsWith('\\?\',[StringComparison]::OrdinalIgnoreCase)) {$strataFull=$strataFull.Substring(4)}
    $strataFull.Replace('/','\').TrimEnd('\')
}

function Test-StrataPathEqual([string]$Left,[string]$Right) {
    [string]::Equals((ConvertTo-StrataComparePath $Left),(ConvertTo-StrataComparePath $Right),[StringComparison]::OrdinalIgnoreCase)
}

function Test-StrataPathMentions([string]$Token,[string]$Expected) {
    if(-not $Token -or -not $Expected) {return $false}
    if($Token.IndexOf($Expected,[StringComparison]::OrdinalIgnoreCase) -ge 0) {return $true}
    $strataNormalized=ConvertTo-StrataComparePath $Expected
    $strataNormalized -and $Token.IndexOf($strataNormalized,[StringComparison]::OrdinalIgnoreCase) -ge 0
}

# Exact argv binding: one supported flag, once, followed by the exact value;
# no inline form, no duplicate, no second occurrence of the value elsewhere.
function Assert-StrataArgumentBinding([string[]]$Tokens,[string]$Flag,[string]$Value) {
    if(-not $Value) {throw 'The expected config value is empty.'}
    if(-not $Tokens -or $Tokens.Count -eq 0) {throw 'The owned server command line is unavailable; preserved.'}
    $strataBound=$false
    $strataIndex=0
    while($strataIndex -lt $Tokens.Count) {
        $strataToken=$Tokens[$strataIndex]
        if($strataToken -eq '--') {
            if(-not $strataBound) {throw 'The owned server command line does not bind the expected config.'}
            for($strataRest=$strataIndex+1;$strataRest -lt $Tokens.Count;$strataRest++) {
                $strataAfter=$Tokens[$strataRest]
                if($strataAfter -match '^--(catalog|config)(=|$)' -or (Test-StrataPathMentions $strataAfter $Value)) {
                    throw 'The owned server command line is ambiguous after the terminator; preserved.'
                }
            }
            break
        }
        if($strataToken -eq '--catalog' -or $strataToken -eq '--config') {
            if($strataBound -or $strataToken -ne $Flag) {throw 'The owned server command line binds a different or duplicate config; preserved.'}
            if($strataIndex+1 -ge $Tokens.Count -or -not (Test-StrataPathEqual $Tokens[$strataIndex+1] $Value)) {
                throw 'The owned server command line does not bind the exact config value; preserved.'
            }
            $strataBound=$true
            $strataIndex+=2
            continue
        }
        if($strataToken -match '^--(catalog|config)=') {throw 'The owned server command line uses an inline config form; preserved.'}
        if(Test-StrataPathMentions $strataToken $Value) {throw 'The owned server command line repeats the config value outside its binding; preserved.'}
        $strataIndex++
    }
    if(-not $strataBound) {throw 'The owned server command line does not bind the expected config.'}
}

function Assert-StrataStrictArguments {
    if($Action -ne 'Stop') {throw 'The exact expected receipt is supported for Stop only.'}
    if(-not $strataStrictComplete) {throw 'The exact expected receipt requires ExpectedPid, ExpectedStartUtc, ExpectedExecutable, ExpectedConfigFlag and ExpectedConfig.'}
    if($ExpectedPid -le 0) {throw 'ExpectedPid must be a positive process id.'}
    $null=ConvertTo-StrataUtcTicks $ExpectedStartUtc
    if($ExpectedConfigFlag -notin 'catalog','config') {throw 'ExpectedConfigFlag must be catalog or config.'}
    foreach($strataPath in @($ExpectedExecutable,$ExpectedConfig)) {
        if([string]::IsNullOrWhiteSpace($strataPath) -or -not [IO.Path]::IsPathRooted($strataPath)) {throw 'Every expected path must be absolute.'}
        if(@($strataPath -split '[\\/]') -contains '..') {throw 'Expected paths must not contain parent components.'}
    }
}

# Verify the exact receipt, then hold one guarded handle and verify identity
# through it. Every ownership check here happens before unload or retire.
# Returns $null only when the recorded process no longer exists.
function Resolve-StrataControllerRole {
    $strataImage=Join-Path $strataControl 'python\python.exe'
    if(-not(Test-Path -LiteralPath $strataImage -PathType Leaf)) {throw 'The installed controller image is missing; preserved.'}
    if(-not(Test-Path -LiteralPath $strataCatalogPath -PathType Leaf)) {throw 'The installed controller catalog is missing; preserved.'}
    if(-not(Test-Path -LiteralPath $strataConfigPath -PathType Leaf)) {throw 'The installed controller config is missing; preserved.'}
    [pscustomobject]@{
        Image=ConvertTo-StrataComparePath $strataImage
        Catalog=ConvertTo-StrataComparePath $strataCatalogPath
        Config=ConvertTo-StrataComparePath $strataConfigPath
    }
}

# Pure comparison between caller-confirmed values and the role independently
# derived from this installation. Kept free of I/O so fixtures can prove the
# wrong-root refusals without touching a real process.
function Assert-StrataControllerRole([string]$Executable,[string]$Config,[string]$Flag,[string]$Image,[string]$Catalog,[string]$ConfigFile) {
    if(-not(Test-StrataPathEqual $Executable $Image)) {throw 'The expected executable is not the installed controller image; preserved.'}
    $strataAllowed=if($Flag -eq 'catalog'){$Catalog}else{$ConfigFile}
    if(-not(Test-StrataPathEqual $Config $strataAllowed)) {throw 'The expected config is not the installed controller config; preserved.'}
}

# Pure containment: the deployed source directory must be strictly inside
# the owned runtime, not a sibling with a matching prefix.
function Test-StrataManifestDirectory([string]$Directory,[string]$RuntimeRoot) {
    if(-not $Directory -or -not $RuntimeRoot) {return $false}
    $strataDirectoryPath=ConvertTo-StrataComparePath $Directory
    $strataRuntimePath=ConvertTo-StrataComparePath $RuntimeRoot
    $strataDirectoryPath.StartsWith($strataRuntimePath+'\',[StringComparison]::OrdinalIgnoreCase)
}

function Read-StrataSourceManifest {
    if(-not(Test-Path -LiteralPath $strataSourceManifestPath -PathType Leaf)) {throw 'The deployed controller source manifest is missing; preserved.'}
    $strataManifest=Get-Content -LiteralPath $strataSourceManifestPath -Raw | ConvertFrom-Json
    if($strataManifest.owner -ne 'CyberTiel managed OpenCode integration') {throw 'The controller source manifest owner changed; preserved.'}
    $strataDirectory=[string]$strataManifest.directory
    if(-not [IO.Path]::IsPathRooted($strataDirectory)) {throw 'The controller source directory is not absolute; preserved.'}
    if(-not(Test-StrataManifestDirectory $strataDirectory $strataRuntime)) {throw 'The controller source directory is outside the owned runtime; preserved.'}
    $strataDirectoryPath=ConvertTo-StrataComparePath $strataDirectory
    if(-not(Test-Path -LiteralPath $strataDirectoryPath -PathType Container)) {throw 'The controller source directory is missing; preserved.'}
    $strataNativeDigest=[string]$strataManifest.files.'native_backend.py'
    if($strataNativeDigest -notmatch '^[0-9a-fA-F]{64}$') {throw 'The controller source manifest has no native_backend.py digest; preserved.'}
    $strataNativePath=Join-Path $strataDirectoryPath 'native_backend.py'
    if(-not(Test-Path -LiteralPath $strataNativePath -PathType Leaf)) {throw 'The controller native backend source is missing; preserved.'}
    if((Get-FileHash -LiteralPath $strataNativePath -Algorithm SHA256).Hash -ne $strataNativeDigest) {throw 'The controller native backend source digest changed; preserved.'}
    [pscustomobject]@{ScriptPath=$strataNativePath}
}

# Exact owned backend invocation, derived from trusted installation values:
# [python.exe, -B, -u, <manifest native_backend.py>, --engine strata,
#  --config <runtime backend-config.json>, --host 127.0.0.1, --port 19082].
# Positional equality only: an extra, duplicate, foreign or `-c` form refuses.
function Test-StrataChildInvocation([string[]]$Tokens,[string]$Python,[string]$ScriptPath,[string]$BackendConfig,[int]$BackendPort) {
    if(-not $Tokens) {return $false}
    $strataExpected=@($Python,'-B','-u',$ScriptPath,'--engine','strata','--config',$BackendConfig,'--host','127.0.0.1','--port',[string]$BackendPort)
    if($Tokens.Count -ne $strataExpected.Count) {return $false}
    for($strataIndex=0;$strataIndex -lt $strataExpected.Count;$strataIndex++) {
        if($strataIndex -in 0,3,7) {
            if(-not(Test-StrataPathEqual $Tokens[$strataIndex] $strataExpected[$strataIndex])) {return $false}
        } elseif($Tokens[$strataIndex] -cne $strataExpected[$strataIndex]) {return $false}
    }
    $true
}

# Existing controller authority only: the authenticated status route is the
# gate's own view. A missing field is ambiguity and refuses; nothing bypasses
# the gate, unload or retire.
function Assert-StrataIdle {
    $strataStatus=Invoke-RestMethod -Uri "$strataBase/v1/status" -Headers $strataHeaders -TimeoutSec 5
    if($null -eq $strataStatus -or $null -eq $strataStatus.activity -or $null -eq $strataStatus.activity.in_flight) {throw 'Controller activity is unknown; preserved.'}
    if([int]$strataStatus.activity.in_flight -ne 0) {throw 'Strata is working; finish or cancel its request before unloading.'}
    if($strataStatus.transition) {throw 'The controller is transitioning; preserved.'}
    if($strataStatus.retiring) {throw 'The controller is already retiring; preserved.'}
}

# The exact strict-retire payload: only `strict` and `owner` (pid + startUtc),
# matching the server's authenticated receipt contract.
function Get-StrataStrictRetireBody([int]$ProcessId,[string]$StartUtc) {
    @{strict=$true;owner=@{pid=$ProcessId;startUtc=$StartUtc}} | ConvertTo-Json -Compress -Depth 4
}

# Validate the server's own strict-retire evidence. Any unknown, older or
# malformed answer refuses; it never falls back to the legacy route.
function Assert-StrataStrictRetirement($Receipt,[int]$ExpectedPid,[long]$ExpectedTicks) {
    if($null -eq $Receipt) {throw 'Strict retirement returned no receipt; preserved.'}
    foreach($strataName in 'retired','loaded','strict','retiring','owner','gate','backend') {
        if(-not $Receipt.PSObject.Properties[$strataName]) {throw "The strict retirement receipt is missing $strataName; preserved."}
    }
    if($Receipt.retired -isnot [bool] -or -not $Receipt.retired) {throw 'Strict retirement did not confirm retirement; preserved.'}
    if($Receipt.loaded -isnot [bool] -or $Receipt.loaded) {throw 'Strict retirement still reports a loaded backend; preserved.'}
    if($Receipt.strict -isnot [bool] -or -not $Receipt.strict) {throw 'The endpoint did not confirm strict retirement; preserved.'}
    if($Receipt.retiring -isnot [bool] -or -not $Receipt.retiring) {throw 'Strict retirement did not confirm the retiring state; preserved.'}
    if([string]$Receipt.gate -cne 'maintenance') {throw 'Strict retirement did not run under the maintenance gate; preserved.'}
    if($null -eq $Receipt.owner) {throw 'Strict retirement returned no exact owner; preserved.'}
    $strataOwnerNames=@($Receipt.owner.PSObject.Properties.Name)
    if($strataOwnerNames.Count -ne 2 -or -not ($strataOwnerNames -contains 'pid') -or -not ($strataOwnerNames -contains 'startUtc')) {throw 'The strict retirement owner is not exactly pid and startUtc; preserved.'}
    $strataOwnerPid=$Receipt.owner.pid
    if($strataOwnerPid -isnot [int] -and $strataOwnerPid -isnot [long]) {throw 'The strict retirement owner PID is not an integer; preserved.'}
    if([long]$strataOwnerPid -ne $ExpectedPid) {throw 'Strict retirement returned a different owner PID; preserved.'}
    if((ConvertTo-StrataUtcTicks ([string]$Receipt.owner.startUtc)) -ne $ExpectedTicks) {throw 'Strict retirement returned a different owner start time; preserved.'}
    if($null -eq $Receipt.backend) {throw 'Strict retirement returned no backend evidence; preserved.'}
    $strataBackendNames=@($Receipt.backend.PSObject.Properties.Name)
    if($strataBackendNames.Count -ne 2 -or -not ($strataBackendNames -contains 'model') -or -not ($strataBackendNames -contains 'pid')) {throw 'The strict retirement backend is not exactly model and pid; preserved.'}
    if($null -ne $Receipt.backend.pid) {
        $strataBackendPid=$Receipt.backend.pid
        if(($strataBackendPid -isnot [int] -and $strataBackendPid -isnot [long]) -or [long]$strataBackendPid -le 0) {throw 'Strict retirement returned an invalid backend PID; preserved.'}
    }
    if($null -ne $Receipt.backend.model -and [string]::IsNullOrWhiteSpace([string]$Receipt.backend.model)) {throw 'Strict retirement returned an empty backend model; preserved.'}
}

# One authenticated strict retirement through the controller's existing
# authority. It never unloads separately and never falls back to the legacy
# route. The exact receipt confirms the controller's own state; it does not
# change the helper's path-resolution limits (an ancestor can still be renamed).
function Invoke-StrataStrictRetirement {
    $strataExpectedTicks=ConvertTo-StrataUtcTicks $ExpectedStartUtc
    $strataBody=Get-StrataStrictRetireBody ([int]$ExpectedPid) $ExpectedStartUtc
    $strataRetired=Invoke-RestMethod -Uri "$strataBase/v1/retire" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body $strataBody -TimeoutSec 600
    Assert-StrataStrictRetirement $strataRetired ([int]$ExpectedPid) $strataExpectedTicks
    $strataRetired
}

# Verify the exact receipt against values this installation derives itself,
# then hold one guarded handle and verify identity through it. Every ownership
# check here happens before unload or retire.
# Returns $null only when the recorded process no longer exists.
function Open-StrataStrictServer {
    if(-not(Test-Path -LiteralPath $strataOwnerPath)) {throw 'No latest-Strata ownership receipt; no process will be stopped.'}
    $strataRole=Resolve-StrataControllerRole
    Assert-StrataControllerRole $ExpectedExecutable $ExpectedConfig $ExpectedConfigFlag $strataRole.Image $strataRole.Catalog $strataRole.Config
    $strataRoleConfig=if($ExpectedConfigFlag -eq 'catalog'){$strataRole.Catalog}else{$strataRole.Config}
    $strataOwner=Get-Content -LiteralPath $strataOwnerPath -Raw | ConvertFrom-Json
    $strataOwnerPid=[long]$strataOwner.pid
    if($strataOwnerPid -le 0 -or $strataOwnerPid -gt [int]::MaxValue -or $strataOwnerPid -ne $ExpectedPid) {throw 'The ownership receipt PID changed; preserved.'}
    $strataExpectedTicks=ConvertTo-StrataUtcTicks $ExpectedStartUtc
    if((ConvertTo-StrataUtcTicks ([string]$strataOwner.startUtc)) -ne $strataExpectedTicks) {throw 'The ownership receipt start time changed; preserved.'}
    $strataOwnerConfig=if($ExpectedConfigFlag -eq 'catalog'){[string]$strataOwner.catalog}else{[string]$strataOwner.config}
    if(-not $strataOwnerConfig) {throw 'The ownership receipt has no config binding; preserved.'}
    if(-not(Test-StrataPathEqual $strataOwnerConfig $strataRoleConfig)) {throw 'The ownership receipt config is not the installed controller config; preserved.'}
    if(-not(Test-Path -LiteralPath $strataRoleConfig -PathType Leaf)) {throw 'The installed controller config is missing; preserved.'}
    Initialize-StrataGuardType
    $strataGuard=[StrataGuardedProcess]::Open([int]$ExpectedPid)
    if(-not $strataGuard) {return $null}
    try {
        if([Math]::Abs($strataGuard.CreationUtcTicks-$strataExpectedTicks) -gt $strataStartToleranceTicks) {throw 'The held process creation time does not match the receipt; preserved.'}
        if(-not(Test-StrataPathEqual $strataGuard.ImagePath $strataRole.Image)) {throw 'The held process image is not the installed controller image; preserved.'}
        $strataObserved=Get-CimInstance Win32_Process -Filter "ProcessId=$ExpectedPid"
        if(-not $strataObserved) {throw 'The held process command line could not be observed; preserved.'}
        if((([DateTime]$strataObserved.CreationDate).ToUniversalTime().Ticks) -ne $strataExpectedTicks) {throw 'The command-line observation is for a different process; preserved.'}
        $strataFlagToken=if($ExpectedConfigFlag -eq 'catalog'){'--catalog'}else{'--config'}
        Assert-StrataArgumentBinding ([StrataGuardedProcess]::SplitCommandLine([string]$strataObserved.CommandLine)) $strataFlagToken $strataRoleConfig
        return $strataGuard
    } catch {
        $strataGuard.Dispose()
        throw
    }
}

function Test-StrataExpectedChild($Child,[int]$ParentPid,$Manifest) {
    if([int]$Child.ParentProcessId -ne $ParentPid) {return $false}
    if($Child.Name -eq 'conhost.exe') {
        return (Test-StrataPathEqual $Child.ExecutablePath (Join-Path ([Environment]::SystemDirectory) 'conhost.exe'))
    }
    if($strataHealth.controller -eq 1) {
        $strataPython=Join-Path $strataControl 'python\python.exe'
        if(-not(Test-StrataPathEqual $Child.ExecutablePath $strataPython)) {return $false}
        if(-not $Child.CommandLine) {return $false}
        $strataBackendConfigPath=Join-Path $strataRuntime 'backend-config.json'
        if(-not(Test-Path -LiteralPath $strataBackendConfigPath -PathType Leaf)) {return $false}
        $strataBackendConfig=Get-Content -LiteralPath $strataBackendConfigPath -Raw | ConvertFrom-Json
        if([int]$strataBackendConfig.port -ne $strataBackendPort) {return $false}
        $strataChildTokens=[StrataGuardedProcess]::SplitCommandLine([string]$Child.CommandLine)
        return (Test-StrataChildInvocation $strataChildTokens $strataPython $Manifest.ScriptPath $strataBackendConfigPath $strataBackendPort)
    }
    return $false
}


$strataHealth=Read-StrataHealth
if($Action -eq 'Status') {
    if($strataHealth) {Assert-StrataHealth $strataHealth;$strataHealth|ConvertTo-Json -Compress}
    else {Write-Output '{"status":"stopped","version":"0.1.75.2"}'}
    exit 0
}
$strataHeaders=Read-StrataHeaders
if($Action -in 'Unload','Stop') {
    if($strataStrict) {Assert-StrataStrictArguments}
    if(-not $strataHealth) {
        if(Get-NetTCPConnection -LocalPort $strataConfig.port -State Listen -ErrorAction SilentlyContinue) {throw 'Port occupied; endpoint ownership unverified.'}
        if($strataStrict -and (Test-Path -LiteralPath $strataOwnerPath)) {
            $strataGuard=Open-StrataStrictServer
            if($strataGuard) {
                $strataGuard.Dispose()
                throw 'The recorded latest-Strata process is alive without an endpoint; preserved.'
            }
        }
        Write-Host 'Strata is not running.';exit 0
    }
    Assert-StrataHealth $strataHealth
    if($strataStrict -and $strataHealth.controller -ne 1) {throw 'The endpoint is not the shared controller; preserved.'}
    $strataGuard=$null
    try {
        if($strataStrict) {
            $strataGuard=Open-StrataStrictServer
            if(-not $strataGuard) {throw 'The recorded latest-Strata process is gone but its endpoint answers; preserved.'}
            $strataPid=[int]$ExpectedPid
        } else {
            $strataOwned=Read-OwnedServer
            if(-not $strataOwned) {throw 'Endpoint exists without the recorded owned process; preserved.'}
            $strataPid=$strataOwned.ProcessId
        }
        $strataManifest=$null
        if($strataStrict) {
            # Prerequisite ownership metadata, verified before any side effect.
            $strataManifest=Read-StrataSourceManifest
            Assert-StrataIdle
            # One authenticated strict retirement replaces the separate unload
            # and retire. Any refusal here preserves everything and terminates
            # nothing.
            $null=Invoke-StrataStrictRetirement
        } else {
            $strataStatus=Invoke-RestMethod -Uri "$strataBase/v1/status" -Headers $strataHeaders -TimeoutSec 5
            if($strataStatus.activity.in_flight -ne 0) {throw 'Strata is working; finish or cancel its request before unloading.'}
            if($strataHealth.loaded) {
                $strataUnloaded=Invoke-RestMethod -Uri "$strataBase/v1/unload" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body '{}' -TimeoutSec 120
                if($strataUnloaded.status -ne 'unloaded' -or $strataUnloaded.loaded) {throw 'Unload was not confirmed; server preserved.'}
            }
            if($Action -eq 'Stop' -and $strataHealth.controller -eq 1){
                $strataRetired=Invoke-RestMethod -Uri "$strataBase/v1/retire" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body '{}' -TimeoutSec 600
                if(-not $strataRetired.retired -or $strataRetired.loaded){throw 'Controller retirement was not confirmed; preserved.'}
            }
        }
        $strataChildren=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$strataPid")
        $strataUnexpected=@($strataChildren|Where-Object {
            if($strataStrict) {-not (Test-StrataExpectedChild $_ $strataPid $strataManifest)}
            else {-not (($_.Name -eq 'conhost.exe' -and $_.ExecutablePath -eq (Join-Path $env:SystemRoot 'System32\conhost.exe')) -or
                ($strataHealth.controller -eq 1 -and $_.ExecutablePath -eq (Join-Path $strataControl 'python\python.exe') -and $_.CommandLine -like '*native_backend.py*'))} })
        if($strataUnexpected.Count -ne 0) {throw 'Engine/helper descendants remain after unload; supervisor preserved.'}
        if($Action -eq 'Stop') {
            if($strataHealth.controller -eq 1){
                $strataEngineDescendants=@(Get-CimInstance Win32_Process | Where-Object {$_.Name -in 'strata.exe','strata-vision.exe','strata-vision-hip.exe'})
                if($strataEngineDescendants.Count){throw 'Engine descendants remain; controller preserved.'}
            }
            if($strataStrict) {
                # One held handle, verified before unload/retire, is the only
                # object allowed to terminate this pid.
                $strataGuard.TerminateAndWait(15000)
            } else {
                $strataOwned=Read-OwnedServer
                if($strataOwned) {Stop-Process -Id $strataOwned.ProcessId;Wait-Process -Id $strataOwned.ProcessId -Timeout 15 -ErrorAction SilentlyContinue}
            }
            $strataConsoleDeadline=[DateTime]::UtcNow.AddSeconds(10)
            do {
                $strataConsoleRemaining=@($strataChildren|Where-Object {Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue})
                if($strataConsoleRemaining.Count -ne 0) {Start-Sleep -Milliseconds 250}
            } while($strataConsoleRemaining.Count -ne 0 -and [DateTime]::UtcNow -lt $strataConsoleDeadline)
            if($strataConsoleRemaining.Count -ne 0) {throw 'The owned console host did not exit with the supervisor; preserved for inspection.'}
            Write-Host 'Latest Strata stopped.'
        } else {Write-Host 'Strata unloaded; the next request loads it.'}
    } finally {
        if($strataGuard) {$strataGuard.Dispose()}
    }
    exit 0
}

function Start-StrataControllerIfOff {
    $launchMutex=[Threading.Mutex]::new($false,'Local\StrataControllerLaunch8082')
    $launchAcquired=$false
    try {
        try { $launchAcquired=$launchMutex.WaitOne([TimeSpan]::FromSeconds(75)) }
        catch [Threading.AbandonedMutexException] { $launchAcquired=$true }
        if(-not $launchAcquired) { throw 'Timed out waiting for another controller launch.' }
        $runningHealth=Read-StrataHealth
        if($runningHealth) { return $runningHealth }
    if(Get-NetTCPConnection -LocalPort $strataConfig.port -State Listen -ErrorAction SilentlyContinue) {throw 'The Strata port is occupied; no other service will be stopped.'}
    if(Get-CimInstance Win32_Process -Filter "Name='strata.exe'") {throw 'Another Strata model is loaded. Unload it before starting this one.'}
    New-Item -ItemType Directory -Force -Path $strataRuntime | Out-Null
    $strataProcessSettings=@{
        TEMP=(Join-Path $strataRoot 'state\tmp');TMP=(Join-Path $strataRoot 'state\tmp');TMPDIR=(Join-Path $strataRoot 'state\tmp');
        APPDATA=(Join-Path $strataRoot 'state\appdata');LOCALAPPDATA=(Join-Path $strataRoot 'state\localappdata');
        XDG_CACHE_HOME=(Join-Path $strataRoot 'state\cache');XDG_CONFIG_HOME=(Join-Path $strataRoot 'state\config');
        XDG_DATA_HOME=(Join-Path $strataRoot 'state\data');XDG_STATE_HOME=(Join-Path $strataRoot 'state\state');
        PYTHONPATH=$strataControl;PYTHONDONTWRITEBYTECODE='1';PYTHONNOUSERSITE='1';PYTHONUTF8='1';
        STRATA_API_KEY=$strataHeaders.Authorization.Substring(7)
    }
    $strataPrior=@{}
    try {
        foreach($strataName in $strataProcessSettings.Keys) {
            if($strataName -in 'TEMP','TMP','TMPDIR','APPDATA','LOCALAPPDATA','XDG_CACHE_HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_STATE_HOME') {
                New-Item -ItemType Directory -Force -Path $strataProcessSettings[$strataName]|Out-Null
            }
            $strataPrior[$strataName]=[Environment]::GetEnvironmentVariable($strataName,'Process')
            [Environment]::SetEnvironmentVariable($strataName,$strataProcessSettings[$strataName],'Process')
        }
        $strataLaunchArgs=@('-B',(Join-Path $PSScriptRoot 'start_runtime.py'))
        if($Model){$strataLaunchArgs+=@('--initial-model',$Model)}
        $strataLaunchJson=& (Join-Path $strataControl 'python\python.exe') @strataLaunchArgs
        if($LASTEXITCODE -ne 0) {throw 'Latest Strata background launch failed.'}
        $strataLaunch=$strataLaunchJson|ConvertFrom-Json
        $strataStarted=Get-Process -Id $strataLaunch.pid
    } finally {
        foreach($strataName in $strataPrior.Keys) {[Environment]::SetEnvironmentVariable($strataName,$strataPrior[$strataName],'Process')}
    }
    $strataActual=Get-CimInstance Win32_Process -Filter "ProcessId=$($strataStarted.Id)"
    @{pid=$strataStarted.Id;startUtc=([DateTime]$strataActual.CreationDate).ToUniversalTime().ToString('o');catalog=$strataCatalogPath;config=$strataConfigPath;version='0.1.75.2';consumer='User Strata coding service';endCondition='Stop/unload through strata-latest.ps1; runtime package retained while used'}|ConvertTo-Json|Set-Content -LiteralPath $strataOwnerPath -Encoding UTF8
    $strataDeadline=[DateTime]::UtcNow.AddSeconds(60)
    do {Start-Sleep -Milliseconds 500;$strataHealth=Read-StrataHealth} while(-not $strataHealth -and [DateTime]::UtcNow -lt $strataDeadline -and -not $strataStarted.HasExited)
        return $strataHealth
    } finally {
        if($launchAcquired) { $launchMutex.ReleaseMutex() }
        $launchMutex.Dispose()
    }
}
if(-not $strataHealth) { $strataHealth=Start-StrataControllerIfOff }
Assert-StrataHealth $strataHealth
if(-not (Read-OwnedServer)) { throw 'Endpoint exists without the recorded owned process; preserved.' }
if($Action -eq 'Serve') {$strataHealth|ConvertTo-Json -Compress;exit 0}
if(-not $strataHealth.controller) {throw 'The previous single-model server is still running; migrate only when OpenCode and Strata are idle.'}
if(-not $strataHealth.loaded -or ($Model -and $strataHealth.model -ne $Model)) {
    Write-Host 'Loading Strata 0.1.75.2...'
    $strataLoadBody=if($Model){@{model=$Model}|ConvertTo-Json -Compress}else{'{}'}
    Invoke-RestMethod -Uri "$strataBase/v1/load" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body $strataLoadBody -TimeoutSec 600 | Out-Null
}
$strataHealth=Read-StrataHealth;Assert-StrataHealth $strataHealth
if(-not $strataHealth.loaded) {throw "The model did not load; inspect $strataRuntime logs."}
Write-Host "Strata 0.1.75.2 ready: $strataBase"
$strataHealth|ConvertTo-Json -Compress
