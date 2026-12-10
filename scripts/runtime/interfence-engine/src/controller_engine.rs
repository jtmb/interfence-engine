//! Process-level Stop for the shared controller through its owned launcher.
//!
//! The controller on 8082 is one shared service. The only supported stop route
//! is the packaged `strata-latest.ps1 -Action Stop` script, which owns the
//! receipt and maintenance gating itself: it re-reads the ownership receipt
//! (pid, creation time, launcher executable, config binding), refuses while a
//! request is in flight, unloads the model, retires the controller, refuses
//! unexpected descendants and only then stops the recorded supervisor.
//!
//! This module is the narrow native adapter around that one contract:
//!
//! - The helper path is *derived* from a supplied trusted root. No caller can
//!   pass an arbitrary script, argument or command, and there is no setter.
//! - The installed helper must be byte-identical to the reviewed helper source
//!   embedded at compile time (`include_bytes!`), read under a fixed bound. A
//!   stale or foreign same-name helper is refused before any command is built.
//! - Before anything runs, the trusted root, every ancestor of the helper and
//!   the helper itself are validated as real (non-symlink, non-reparse) paths
//!   contained in the root, and the program is validated as the installed
//!   Windows PowerShell under the real Windows directory. The helper must have
//!   the exact packaged role (`interfence-engine/control/strata-latest.ps1`).
//! - The arguments have a fixed shape (`-NoProfile -NonInteractive
//!   -ExecutionPolicy Bypass -File <owned helper> -Action Stop` followed by the
//!   exact expected receipt), the console is hidden with `CREATE_NO_WINDOW`,
//!   and nothing requests elevation.
//! - Stop cannot run without a [`StopContract`]: the expected positive pid,
//!   the receipt's process creation time, the canonical executable path and one
//!   exact configuration flag/value. The helper independently derives the
//!   allowed controller image and config from its own installation metadata,
//!   compares the contract's caller-confirmed values and the held process to
//!   that role, refuses a changed receipt, a foreign process or ongoing work,
//!   verifies the owned backend child through the deployed source manifest, and
//!   terminates only through the one process handle it verified.
//! - A successful helper exit is not proof of anything. The caller must pass a
//!   fresh observer callback; only an observation that positively proves the
//!   endpoint *and* the process retired is reported as stopped. Memory release
//!   is carried separately and is never inferred from a closed listener.
//!
//! It never restarts an engine, never stops a peer engine and never calls the
//! official engine's legacy force-stop path. Wiring this adapter to the Engines
//! panel (with named confirmation for peers) is a separate slice.
//!
//! Residual limits, recorded instead of hidden:
//!
//! - The helper is kept open with read-only sharing from before verification
//!   until the fixed invocation returns, so direct writes, deletion and
//!   replacement of that exact file fail while it runs. This is not full
//!   atomic containment: an ancestor directory can still be renamed or
//!   re-pointed, another thread is not constrained, and the guard is released
//!   when the invocation returns. Execution authority is unchanged: PowerShell
//!   still opens the helper by path.
//! - The strict helper route terminates through one verified process handle.
//!   The shared legacy CLI route (`-Action Stop` without the expected receipt)
//!   keeps its pid-based termination for authority outside the app.
//! - The helper's start-time check bridges two clocks: the receipt comes from
//!   WMI (microsecond precision) while the held handle reports FILETIME 100 ns
//!   ticks. The helper requires the WMI observation to equal the receipt
//!   exactly and allows only the documented sub-millisecond precision gap
//!   against the handle.
//! - The strict helper route requires the deployed
//!   `runtime/controller-source.json` manifest and refuses if it is missing,
//!   foreign or changed; it also refuses when the controller's own activity
//!   answer is ambiguous rather than guessing.
//! - Neither the helper nor this adapter proves memory release. Only a
//!   separate measurement does, which is why [`MemoryState`] never defaults to
//!   [`MemoryState::Released`].

use std::fmt;
use std::fs;
use std::io::Read;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};

/// The only helper this adapter may ever run, relative to the trusted root.
///
/// This mirrors the packaged app layout: `app/control/strata-latest.ps1` is
/// installed as `<install root>/interfence-engine/control/strata-latest.ps1`.
pub const HELPER_COMPONENTS: [&str; 3] = ["interfence-engine", "control", "strata-latest.ps1"];

/// The reviewed helper source, embedded at compile time.
///
/// The path is explicit and relative to this file:
/// `scripts/runtime/interfence-engine/src/../../strata-latest.ps1` resolves to
/// `scripts/runtime/strata-latest.ps1`. `include_bytes!` is resolved against
/// the containing source file, so standalone `rustc` from any working
/// directory sees the same bytes, and a missing source is a compile error
/// rather than a runtime guess.
const HELPER_SOURCE: &[u8] = include_bytes!("../../strata-latest.ps1");

/// Upper bound on the helper read. The embedded source is far smaller; this
/// bounds the installed-file read even if that file grew after its metadata
/// was read.
const MAX_HELPER_BYTES: usize = 512 * 1024;

/// The exact Windows PowerShell role: the inbox 5.1 host under the real
/// Windows directory, never `pwsh`, a copy on `PATH` or a user directory.
const POWERSHELL_COMPONENTS: [&str; 4] =
    ["System32", "WindowsPowerShell", "v1.0", "powershell.exe"];

/// The one fixed prefix of the helper invocation.
const FIXED_ARGUMENTS: [&str; 5] =
    ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"];

/// The one fixed action. Nothing else is ever passed to the helper.
const STOP_ARGUMENTS: [&str; 2] = ["-Action", "Stop"];

/// `CREATE_NO_WINDOW`: the helper must never flash a console window.
pub const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Longest helper excerpt carried back to the caller.
const MAX_DETAIL_CHARS: usize = 400;

/// What a fresh observation says about the controller endpoint.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum EndpointState {
    /// Positively nothing is listening (a real connection refusal), not a
    /// timeout, an empty enumeration or an assumed exit.
    Refused,
    /// Something answered. Carries a short, non-secret description.
    Answering(String),
    /// The endpoint could not be observed.
    Unknown(String),
}

/// What a fresh observation says about the recorded controller process.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ProcessState {
    /// The recorded process *and* every owned descendant are positively gone.
    /// Use exact pid + creation-time ownership evidence for this, never a
    /// process name or a listening port.
    Retired,
    /// The recorded process, or one of its owned descendants, is still alive.
    Alive(String),
    /// The process could not be observed (access denied, unsupported).
    Unknown(String),
}

/// Separate memory evidence. Endpoint or process absence never sets this.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum MemoryState {
    /// Independently measured free RAM/VRAM (or equivalent) proves the memory
    /// is available for a replacement engine.
    Released,
    /// No separate memory measurement was made. This is the honest default:
    /// a closed listener and a dead process do not prove Windows released the
    /// committed pages, working sets, driver allocations or GPU memory.
    Unproven,
    /// Separate evidence shows memory is still held. Carries the reason.
    Held(String),
}

impl MemoryState {
    /// Whether this is positive memory-release evidence.
    pub fn proves_release(&self) -> bool {
        matches!(self, Self::Released)
    }
}

/// One fresh, independent observation taken after the helper ran.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RetirementObservation {
    pub endpoint: EndpointState,
    pub process: ProcessState,
    pub memory: MemoryState,
}

impl RetirementObservation {
    /// Endpoint and process are both positively retired.
    ///
    /// This is the minimum before any "stopped" claim. It says nothing about
    /// memory; see [`Self::proves_memory_release`].
    pub fn proves_retired(&self) -> bool {
        matches!(self.endpoint, EndpointState::Refused)
            && matches!(self.process, ProcessState::Retired)
    }

    /// Retirement plus separate memory-release evidence. The only state from
    /// which a replacement engine may be started.
    pub fn proves_memory_release(&self) -> bool {
        self.proves_retired() && self.memory.proves_release()
    }
}

/// One supported launcher configuration flag.
///
/// The token is the exact argv spelling the helper binds; the parameter is the
/// safe PowerShell parameter value (a value beginning with `--` would be parsed
/// as a parameter name by PowerShell).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ConfigFlag {
    Catalog,
    Config,
}

impl ConfigFlag {
    pub const fn argument(self) -> &'static str {
        match self {
            Self::Catalog => "--catalog",
            Self::Config => "--config",
        }
    }

    const fn parameter(self) -> &'static str {
        match self {
            Self::Catalog => "catalog",
            Self::Config => "config",
        }
    }
}

/// The exact expected receipt the helper must verify before it may stop anything.
///
/// Every field is explicit and checked: a positive pid, the receipt's process
/// creation time in its own round-trip UTC form, the OS-resolved executable path
/// and one exact configuration flag/value. The helper compares all of them
/// exactly against the live receipt and process; there is no substring match.
///
/// Fields are private so a contract always passed [`Self::new`] validation.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct StopContract {
    pid: u32,
    start_utc: String,
    executable: PathBuf,
    config_flag: ConfigFlag,
    config: PathBuf,
}

impl StopContract {
    /// Validate and construct one exact contract.
    ///
    /// `start_utc` must be the receipt's own `startUtc` value (ISO-8601 UTC
    /// with seven fractional digits and a `Z`), `executable` the OS-resolved
    /// final image path and `config` the exact path bound by `config_flag`.
    pub fn new(
        pid: u32,
        start_utc: impl Into<String>,
        executable: impl Into<PathBuf>,
        config_flag: ConfigFlag,
        config: impl Into<PathBuf>,
    ) -> Result<Self, Refusal> {
        let contract = Self {
            pid,
            start_utc: start_utc.into(),
            executable: executable.into(),
            config_flag,
            config: config.into(),
        };
        contract.check()?;
        Ok(contract)
    }

    fn check(&self) -> Result<(), Refusal> {
        if self.pid == 0 || self.pid > i32::MAX as u32 {
            return Err(Refusal::Contract(
                "the expected process id must be a positive Windows process id".into(),
            ));
        }
        if !is_receipt_timestamp(&self.start_utc) {
            return Err(Refusal::Contract(
                "the expected start time must be the receipt's round-trip UTC timestamp".into(),
            ));
        }
        check_contract_path(&self.executable, "expected executable")?;
        check_contract_path(&self.config, "expected configuration")?;
        Ok(())
    }

    pub fn pid(&self) -> u32 {
        self.pid
    }

    pub fn start_utc(&self) -> &str {
        &self.start_utc
    }

    pub fn executable(&self) -> &Path {
        &self.executable
    }

    pub fn config_flag(&self) -> ConfigFlag {
        self.config_flag
    }

    pub fn config(&self) -> &Path {
        &self.config
    }
}

/// Validate one contract path: absolute, non-empty and without `..`.
fn check_contract_path(path: &Path, label: &str) -> Result<(), Refusal> {
    if path.as_os_str().is_empty() || !path.is_absolute() {
        return Err(Refusal::Contract(format!("{label} must be an absolute path")));
    }
    if path.components().any(|component| matches!(component, Component::ParentDir)) {
        return Err(Refusal::Contract(format!(
            "{label} must not contain a parent-directory component"
        )));
    }
    Ok(())
}

/// The exact `DateTime.ToString("o")` UTC shape the ownership receipt stores:
/// `YYYY-MM-DDTHH:MM:SS.fffffffZ` (28 ASCII characters).
///
/// A shape check, not date arithmetic: it guarantees one safe argv token and
/// that the helper can parse it; the helper performs the exact tick comparison.
fn is_receipt_timestamp(value: &str) -> bool {
    let bytes = value.as_bytes();
    if bytes.len() != 28 {
        return false;
    }
    for (index, byte) in bytes.iter().enumerate() {
        let expected = match index {
            4 | 7 => Some(b'-'),
            10 => Some(b'T'),
            13 | 16 => Some(b':'),
            19 => Some(b'.'),
            27 => Some(b'Z'),
            _ => None,
        };
        match expected {
            Some(punctuation) if *byte != punctuation => return false,
            Some(_) => {}
            None if !byte.is_ascii_digit() => return false,
            None => {}
        }
    }
    true
}



/// Why the adapter refused before running anything.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Refusal {
    /// The supplied trusted root is not an absolute, existing, real directory.
    TrustedRoot(String),
    /// The derived helper is missing, not a real regular file, is reached
    /// through a reparse point, or resolves outside the trusted root.
    OwnedHelper(String),
    /// The program is not the exact installed Windows PowerShell.
    PowerShell(String),
    /// The installed helper is not byte-identical to the reviewed bundled
    /// helper source, so it may be stale or foreign.
    HelperUnverified(String),
    /// The exact expected receipt is malformed or incomplete.
    Contract(String),
}

impl Refusal {
    pub fn reason(&self) -> &str {
        match self {
            Self::TrustedRoot(reason)
            | Self::OwnedHelper(reason)
            | Self::PowerShell(reason)
            | Self::HelperUnverified(reason)
            | Self::Contract(reason) => reason,
        }
    }
}

impl fmt::Display for Refusal {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(self.reason())
    }
}

/// The bounded result of one helper execution.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct CommandExit {
    pub success: bool,
    pub code: Option<i32>,
    /// A single-line, length-bounded excerpt of the helper's own output. The
    /// helper never prints request headers, and the excerpt is bounded anyway.
    pub detail: String,
}

/// What the adapter can truthfully report.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum StopOutcome {
    /// The helper succeeded and a fresh independent observation proved the
    /// endpoint and the process retired. `memory` is reported separately:
    /// `Stopped` alone never means the memory was released.
    Stopped { memory: MemoryState },
    /// The helper succeeded, but a fresh observation did not prove retirement.
    /// Nothing is claimed stopped.
    RetirementNotProven(RetirementObservation),
    /// The adapter refused before running any command.
    Refused(Refusal),
    /// The helper ran and reported failure.
    HelperFailed(CommandExit),
    /// The helper could not be spawned or waited for.
    RunFailed(String),
}

/// How the fixed command is executed. Tests inject a recorder; production uses
/// [`ProcessRunner`].
pub trait StopRunner {
    fn run(&mut self, command: &mut Command) -> Result<CommandExit, String>;
}

/// The production runner: executes the already-built, hidden, non-elevated
/// command and captures its bounded output.
pub struct ProcessRunner;

impl StopRunner for ProcessRunner {
    fn run(&mut self, command: &mut Command) -> Result<CommandExit, String> {
        let output = command
            .output()
            .map_err(|error| format!("Could not run the owned controller launcher: {error}"))?;
        Ok(CommandExit {
            success: output.status.success(),
            code: output.status.code(),
            detail: bounded_detail(&output.stderr, &output.stdout),
        })
    }
}

/// The Stop adapter. It holds one trusted root and nothing else.
#[derive(Clone, Debug)]
pub struct ControllerStop {
    root: PathBuf,
}

impl ControllerStop {
    /// `root` is the installation root the packaged helper belongs to. It is
    /// not validated until [`Self::validate`] or [`Self::stop`] runs.
    pub fn new(root: impl Into<PathBuf>) -> Self {
        Self { root: root.into() }
    }

    pub fn trusted_root(&self) -> &Path {
        &self.root
    }

    /// The only helper path this adapter can ever run.
    ///
    /// It is always derived from the trusted root; there is deliberately no
    /// API that accepts a helper path from a caller.
    pub fn owned_helper(&self) -> PathBuf {
        let mut path = self.root.clone();
        for component in HELPER_COMPONENTS {
            path.push(component);
        }
        path
    }

    /// Validate the trusted root, the owned helper and the PowerShell program
    /// without running anything.
    pub fn validate(&self) -> Result<(), Refusal> {
        self.resolve().map(|_| ())
    }

    /// Stop the shared controller once, then require a fresh independent
    /// observation before reporting it stopped.
    ///
    /// There is no contract-less overload: the app route cannot execute Stop
    /// unless it supplies the exact expected receipt in `contract`. The helper
    /// verifies it before any unload or retire, and terminates only through
    /// the process handle it verified.
    ///
    /// The observer is called exactly once, only after the helper exits
    /// successfully. It must probe at call time; never capture an earlier
    /// snapshot. Nothing is retried and no peer engine is touched.
    pub fn stop<R: StopRunner, O: FnMut() -> RetirementObservation>(
        &self,
        contract: &StopContract,
        runner: &mut R,
        mut observe: O,
    ) -> StopOutcome {
        let (verified, powershell) = match self.resolve() {
            Ok(resolved) => resolved,
            Err(refusal) => return StopOutcome::Refused(refusal),
        };
        let mut command = stop_command(&powershell, verified.path(), contract);
        let exit = match runner.run(&mut command) {
            Ok(exit) => exit,
            Err(reason) => return StopOutcome::RunFailed(reason),
        };
        // The sharing guard covered the whole invocation; release it only now.
        drop(verified);
        if !exit.success {
            return StopOutcome::HelperFailed(exit);
        }
        let observation = observe();
        if !observation.proves_retired() {
            return StopOutcome::RetirementNotProven(observation);
        }
        StopOutcome::Stopped { memory: observation.memory }
    }

    /// Resolve and validate the helper guard and the PowerShell program.
    fn resolve(&self) -> Result<(VerifiedHelper, PathBuf), Refusal> {
        let canonical_root = validate_root(&self.root).map_err(Refusal::TrustedRoot)?;
        let helper = validate_below(&self.root, &canonical_root, &HELPER_COMPONENTS)
            .map_err(Refusal::OwnedHelper)?;
        let verified = verify_helper_source(&helper)?;
        let powershell = system_powershell()?;
        Ok((verified, powershell))
    }
}

/// Validate the trusted root itself and return its OS-resolved form.
fn validate_root(root: &Path) -> Result<PathBuf, String> {
    if !root.is_absolute() {
        return Err(format!("{} is not an absolute path", root.display()));
    }
    if root.components().any(|component| matches!(component, Component::ParentDir)) {
        return Err(format!("{} contains a parent-directory component", root.display()));
    }
    let metadata = fs::symlink_metadata(root)
        .map_err(|error| format!("{} cannot be inspected: {error}", root.display()))?;
    if ObservedKind::of(&metadata) != ObservedKind::Directory {
        return Err(format!("{} is not a real directory", root.display()));
    }
    fs::canonicalize(root).map_err(|error| format!("{} cannot be resolved: {error}", root.display()))
}

/// Validate one fixed path built from `components` under `root`.
///
/// Every component from `root` down is required to be real: no symbolic link
/// and no reparse point (junction, mount point, application link). Intermediate
/// components must be directories and the final one a regular file. The final
/// path must also resolve inside the resolved root, so an ancestor that
/// redirects elsewhere is refused even if its metadata looked ordinary.
///
/// Above `root`, the caller's chosen root is the trust anchor: it is resolved by
/// the OS once and every owned path must stay inside that resolved directory.
fn validate_below(
    root: &Path,
    canonical_root: &Path,
    components: &[&str],
) -> Result<PathBuf, String> {
    let mut current = root.to_path_buf();
    for (index, component) in components.iter().enumerate() {
        current.push(component);
        let metadata = fs::symlink_metadata(&current)
            .map_err(|error| format!("{} cannot be inspected: {error}", current.display()))?;
        let last = index + 1 == components.len();
        check_component(ObservedKind::of(&metadata), last)
            .map_err(|problem| format!("{} {problem}", current.display()))?;
    }

    let canonical = fs::canonicalize(&current)
        .map_err(|error| format!("{} cannot be resolved: {error}", current.display()))?;
    if !canonical.starts_with(canonical_root) {
        return Err(format!("{} resolves outside {}", current.display(), root.display()));
    }
    Ok(current)
}

/// The verified helper file, held open for the whole fixed invocation.
///
/// On Windows the handle is opened with `FILE_SHARE_READ` only: other readers
/// (PowerShell itself) may still open the file, but no writer, deleter or
/// replacer can while this value is alive. Dropping it closes the handle.
struct VerifiedHelper {
    /// Held only for its sharing lock; never read again after verification.
    _file: fs::File,
    path: PathBuf,
}

impl VerifiedHelper {
    fn path(&self) -> &Path {
        &self.path
    }
}

/// Open the helper for verification with a sharing mode that denies writes and
/// deletion but allows reads. There is deliberately no fallback: if the lock
/// cannot be taken, Stop refuses.
#[cfg(windows)]
fn open_helper_for_verification(path: &Path) -> std::io::Result<fs::File> {
    use std::os::windows::fs::OpenOptionsExt;
    const FILE_SHARE_READ: u32 = 0x0000_0001;
    fs::OpenOptions::new().read(true).share_mode(FILE_SHARE_READ).open(path)
}

#[cfg(not(windows))]
fn open_helper_for_verification(path: &Path) -> std::io::Result<fs::File> {
    fs::File::open(path)
}

/// Refuse unless the installed helper is byte-identical to the reviewed source
/// embedded at compile time, and keep it locked against writes and deletion.
///
/// A same-name helper with different bytes (an older version, a wrapper or a
/// foreign script) is refused before any command is built or run. The read is
/// bounded: the file is opened once and at most [`MAX_HELPER_BYTES`] are read,
/// so a file that grows after its metadata is read cannot make this read
/// unbounded. The returned guard must stay alive until the invocation ends.
///
/// The sharing guard protects the file object, not the path: while it is held
/// direct writes, deletion and replacement of this file fail, but an ancestor
/// directory could still be renamed or re-pointed, another thread is not
/// constrained, and after the guard drops the path is unprotected. Execution
/// authority is unchanged: PowerShell still opens the helper by path.
fn verify_helper_source(helper: &Path) -> Result<VerifiedHelper, Refusal> {
    if HELPER_SOURCE.is_empty() || HELPER_SOURCE.len() > MAX_HELPER_BYTES {
        return Err(Refusal::HelperUnverified(
            "the bundled helper source is empty or exceeds the read bound".into(),
        ));
    }
    let file = open_helper_for_verification(helper).map_err(|error| {
        Refusal::HelperUnverified(format!(
            "{} cannot be opened for verified read-only use: {error}",
            helper.display()
        ))
    })?;
    let metadata = file.metadata().map_err(|error| {
        Refusal::HelperUnverified(format!("{} cannot be read: {error}", helper.display()))
    })?;
    if metadata.len() != HELPER_SOURCE.len() as u64 {
        return Err(Refusal::HelperUnverified(format!(
            "{} is not the bundled helper ({} bytes installed, {} expected)",
            helper.display(),
            metadata.len(),
            HELPER_SOURCE.len()
        )));
    }
    let mut installed = Vec::with_capacity(HELPER_SOURCE.len());
    (&file)
        .take((MAX_HELPER_BYTES + 1) as u64)
        .read_to_end(&mut installed)
        .map_err(|error| {
            Refusal::HelperUnverified(format!("{} cannot be read: {error}", helper.display()))
        })?;
    if installed.len() > MAX_HELPER_BYTES || installed != HELPER_SOURCE {
        return Err(Refusal::HelperUnverified(format!(
            "{} is not the reviewed helper source",
            helper.display()
        )));
    }
    Ok(VerifiedHelper { _file: file, path: helper.to_path_buf() })
}

/// The filesystem facts a path component may present.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum ObservedKind {
    Directory,
    File,
    SymbolicLink,
    /// A junction, mount point or other reparse point.
    Reparse,
    /// A device, pipe or other non-regular object.
    Other,
}

impl ObservedKind {
    fn of(metadata: &fs::Metadata) -> Self {
        if metadata.file_type().is_symlink() {
            Self::SymbolicLink
        } else if is_reparse(metadata) {
            Self::Reparse
        } else if metadata.is_dir() {
            Self::Directory
        } else if metadata.is_file() {
            Self::File
        } else {
            Self::Other
        }
    }
}

/// One component verdict. Pure, so every refusal branch is testable without
/// creating reparse points or devices.
fn check_component(kind: ObservedKind, last: bool) -> Result<(), &'static str> {
    match kind {
        ObservedKind::SymbolicLink => Err("is a symbolic link"),
        ObservedKind::Reparse => Err("is a reparse point"),
        ObservedKind::Other => Err("is not a regular file or directory"),
        ObservedKind::Directory if last => Err("is not a real file"),
        ObservedKind::File if !last => Err("is not a real directory"),
        ObservedKind::Directory | ObservedKind::File => Ok(()),
    }
}

/// Whether a path has the Windows reparse attribute. A junction is a directory
/// with that attribute, so checking only `is_symlink` would miss it.
fn is_reparse(metadata: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        const FILE_ATTRIBUTE_REPARSE_POINT: u32 = 0x400;
        metadata.file_attributes() & FILE_ATTRIBUTE_REPARSE_POINT != 0
    }
    #[cfg(not(windows))]
    {
        let _ = metadata;
        false
    }
}

/// The real Windows directory, asked from the OS instead of trusting the
/// inherited `SystemRoot` environment variable.
#[cfg(windows)]
fn windows_directory() -> Result<PathBuf, String> {
    use std::ffi::OsString;
    use std::os::windows::ffi::OsStringExt;

    #[link(name = "kernel32")]
    extern "system" {
        fn GetWindowsDirectoryW(buffer: *mut u16, size: u32) -> u32;
    }

    let mut buffer = vec![0u16; 32_768];
    // SAFETY: `buffer` is a valid writable slice of `buffer.len()` UTF-16
    // units and the call only writes into it.
    let length = unsafe { GetWindowsDirectoryW(buffer.as_mut_ptr(), buffer.len() as u32) } as usize;
    if length == 0 {
        return Err("GetWindowsDirectoryW failed".into());
    }
    if length >= buffer.len() {
        return Err("The Windows directory path is too long".into());
    }
    buffer.truncate(length);
    Ok(PathBuf::from(OsString::from_wide(&buffer)))
}

#[cfg(windows)]
fn system_powershell() -> Result<PathBuf, Refusal> {
    let windows = windows_directory().map_err(Refusal::PowerShell)?;
    let canonical = validate_root(&windows).map_err(Refusal::PowerShell)?;
    validate_below(&windows, &canonical, &POWERSHELL_COMPONENTS).map_err(Refusal::PowerShell)
}

#[cfg(not(windows))]
fn system_powershell() -> Result<PathBuf, Refusal> {
    Err(Refusal::PowerShell("Windows PowerShell is only available on Windows".into()))
}

/// The one production command builder: fixed program, fixed argument shape,
/// hidden console, no elevation and no shell.
///
/// The only variable tokens are the contract's exact expected receipt, each
/// passed as its own argument. No caller text reaches PowerShell as a command.
fn stop_command(powershell: &Path, helper: &Path, contract: &StopContract) -> Command {
    let mut command = Command::new(powershell);
    command.args(FIXED_ARGUMENTS);
    command.arg(helper);
    command.args(STOP_ARGUMENTS);
    command.arg("-ExpectedPid").arg(contract.pid.to_string());
    command.arg("-ExpectedStartUtc").arg(&contract.start_utc);
    command.arg("-ExpectedExecutable").arg(&contract.executable);
    command.arg("-ExpectedConfigFlag").arg(contract.config_flag.parameter());
    command.arg("-ExpectedConfig").arg(&contract.config);
    command.stdin(Stdio::null());
    command.stdout(Stdio::piped());
    command.stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command
}

/// One bounded, single-line excerpt of helper output. Never the full log and
/// never environment or request headers.
fn bounded_detail(stderr: &[u8], stdout: &[u8]) -> String {
    let bytes = if stderr.is_empty() { stdout } else { stderr };
    let text = String::from_utf8_lossy(bytes);
    let single_line = text.split_whitespace().collect::<Vec<_>>().join(" ");
    if single_line.chars().count() <= MAX_DETAIL_CHARS {
        return single_line;
    }
    let mut bounded: String = single_line.chars().take(MAX_DETAIL_CHARS).collect();
    bounded.push_str("...");
    bounded
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;
    use std::rc::Rc;

    /// A self-cleaning scratch directory under the OS temp directory.
    struct Scratch(PathBuf);

    impl Scratch {
        fn new(name: &str) -> Self {
            let path = std::env::temp_dir()
                .join(format!("interfence-controller-stop-{}-{name}", std::process::id()));
            let _ = fs::remove_dir_all(&path);
            fs::create_dir_all(&path).expect("scratch directory");
            Self(path)
        }

        fn root(&self) -> &Path {
            &self.0
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn write_helper(root: &Path) -> PathBuf {
        let helper = root.join("interfence-engine").join("control").join("strata-latest.ps1");
        fs::create_dir_all(helper.parent().expect("helper parent")).expect("helper parent");
        fs::write(&helper, HELPER_SOURCE).expect("helper fixture");
        helper
    }

    fn success() -> CommandExit {
        CommandExit { success: true, code: Some(0), detail: "Latest Strata stopped.".into() }
    }

    fn retired_memory_unproven() -> RetirementObservation {
        RetirementObservation {
            endpoint: EndpointState::Refused,
            process: ProcessState::Retired,
            memory: MemoryState::Unproven,
        }
    }

    const RECEIPT_START: &str = "2026-12-08T06:33:23.5030000Z";
    const RECEIPT_PID: u32 = 4321;
    const RECEIPT_EXECUTABLE: &str =
        r"D:\Codex\strata\candidate-0.1.75.2\control\python\python.exe";
    const RECEIPT_CONFIG: &str = r"D:\Codex\strata\models.json";

    fn contract() -> StopContract {
        StopContract::new(
            RECEIPT_PID,
            RECEIPT_START,
            RECEIPT_EXECUTABLE,
            ConfigFlag::Catalog,
            RECEIPT_CONFIG,
        )
        .expect("a valid exact contract")
    }

    /// Records the exact program and arguments instead of executing anything.
    struct RecordingRunner {
        result: Option<Result<CommandExit, String>>,
        runs: Rc<Cell<usize>>,
        program: Option<PathBuf>,
        arguments: Vec<String>,
    }

    impl RecordingRunner {
        fn new(result: Result<CommandExit, String>) -> (Self, Rc<Cell<usize>>) {
            let runs = Rc::new(Cell::new(0));
            (
                Self { result: Some(result), runs: runs.clone(), program: None, arguments: Vec::new() },
                runs,
            )
        }
    }

    impl StopRunner for RecordingRunner {
        fn run(&mut self, command: &mut Command) -> Result<CommandExit, String> {
            self.runs.set(self.runs.get() + 1);
            self.program = Some(PathBuf::from(command.get_program()));
            self.arguments =
                command.get_args().map(|argument| argument.to_string_lossy().into_owned()).collect();
            self.result.take().expect("the adapter must run the helper at most once")
        }
    }

    /// Attempts real filesystem writes while the production sharing guard is
    /// held during `run`; it never executes anything.
    struct GuardProbeRunner {
        exit: Option<Result<CommandExit, String>>,
        helper: PathBuf,
        replacement: PathBuf,
        write_blocked: Option<bool>,
        replace_blocked: Option<bool>,
    }

    impl StopRunner for GuardProbeRunner {
        fn run(&mut self, command: &mut Command) -> Result<CommandExit, String> {
            let arguments: Vec<String> = command
                .get_args()
                .map(|argument| argument.to_string_lossy().into_owned())
                .collect();
            let index = arguments
                .iter()
                .position(|argument| argument == "-File")
                .expect("the helper is passed after -File")
                + 1;
            assert_eq!(PathBuf::from(&arguments[index]), self.helper);
            self.write_blocked =
                Some(fs::OpenOptions::new().write(true).open(&self.helper).is_err());
            self.replace_blocked = Some(fs::rename(&self.replacement, &self.helper).is_err());
            self.exit.take().expect("the adapter must run the helper at most once")
        }
    }

    #[test]
    fn owned_helper_is_derived_from_the_trusted_root_only() {
        let scratch = Scratch::new("layout");
        let adapter = ControllerStop::new(scratch.root());
        assert_eq!(
            adapter.owned_helper(),
            scratch
                .root()
                .join("interfence-engine")
                .join("control")
                .join("strata-latest.ps1")
        );
        assert_eq!(adapter.trusted_root(), scratch.root());
    }

    #[test]
    fn command_is_the_exact_hidden_non_elevated_stop() {
        let scratch = Scratch::new("command");
        let helper = write_helper(scratch.root());
        let contract = contract();
        let (mut runner, _runs) = RecordingRunner::new(Ok(success()));
        let outcome = ControllerStop::new(scratch.root()).stop(
            &contract,
            &mut runner,
            retired_memory_unproven,
        );
        assert_eq!(outcome, StopOutcome::Stopped { memory: MemoryState::Unproven });

        let powershell = system_powershell().expect("installed Windows PowerShell");
        assert_eq!(runner.program.as_deref(), Some(powershell.as_path()));
        let expected: Vec<String> = vec![
            "-NoProfile".into(),
            "-NonInteractive".into(),
            "-ExecutionPolicy".into(),
            "Bypass".into(),
            "-File".into(),
            helper.to_string_lossy().into_owned(),
            "-Action".into(),
            "Stop".into(),
            "-ExpectedPid".into(),
            RECEIPT_PID.to_string(),
            "-ExpectedStartUtc".into(),
            RECEIPT_START.into(),
            "-ExpectedExecutable".into(),
            RECEIPT_EXECUTABLE.into(),
            "-ExpectedConfigFlag".into(),
            "catalog".into(),
            "-ExpectedConfig".into(),
            RECEIPT_CONFIG.into(),
        ];
        assert_eq!(runner.arguments, expected);
        // No shell, no elevation and no arbitrary command form.
        for banned in ["-Command", "-EncodedCommand", "RunAs", "Start-Process", "Verb", "cmd.exe"] {
            assert!(
                !runner.arguments.iter().any(|argument| argument.eq_ignore_ascii_case(banned)),
                "the fixed invocation must never contain {banned}"
            );
        }
        assert!(!runner.arguments.iter().any(|argument| argument.contains("runas")));
        // `Command` exposes no getter for creation flags, so the hidden-console
        // flag is asserted as the value the single builder applies.
        assert_eq!(CREATE_NO_WINDOW, 0x0800_0000);
    }

    #[test]
    fn a_contract_requires_every_exact_positive_field() {
        assert_eq!(ConfigFlag::Catalog.argument(), "--catalog");
        assert_eq!(ConfigFlag::Config.argument(), "--config");
        assert_eq!(ConfigFlag::Catalog.parameter(), "catalog");
        assert_eq!(ConfigFlag::Config.parameter(), "config");

        assert!(matches!(
            StopContract::new(0, RECEIPT_START, RECEIPT_EXECUTABLE, ConfigFlag::Catalog, RECEIPT_CONFIG),
            Err(Refusal::Contract(_))
        ));
        assert!(matches!(
            StopContract::new(u32::MAX, RECEIPT_START, RECEIPT_EXECUTABLE, ConfigFlag::Catalog, RECEIPT_CONFIG),
            Err(Refusal::Contract(_))
        ));
        for timestamp in [
            "",
            "2026-12-08",
            "2026-12-08T06:33:23Z",
            "2026-12-08T06:33:23.5030000",
            "2026-12-08T06:33:23.5030000+00:00",
            "2026-12-08 06:33:23.5030000Z",
            "2026-12-08T06:33:23.5030000Z ",
            "2026-12-08T06:33:23.503000Z",
            "2026-12-08T06:33:23.5030000z",
            "2026-12-08T06:33:23.5030000Z'; Stop-Process -Id 1; '",
        ] {
            assert!(
                matches!(
                    StopContract::new(RECEIPT_PID, timestamp, RECEIPT_EXECUTABLE, ConfigFlag::Catalog, RECEIPT_CONFIG),
                    Err(Refusal::Contract(_))
                ),
                "timestamp {timestamp:?} must be refused"
            );
        }
        for path in [r"relative\python.exe".to_string(), String::new()] {
            assert!(matches!(
                StopContract::new(RECEIPT_PID, RECEIPT_START, path, ConfigFlag::Catalog, RECEIPT_CONFIG),
                Err(Refusal::Contract(_))
            ));
        }
        assert!(matches!(
            StopContract::new(
                RECEIPT_PID,
                RECEIPT_START,
                RECEIPT_EXECUTABLE,
                ConfigFlag::Catalog,
                r"D:\Codex\strata\..\models.json"
            ),
            Err(Refusal::Contract(_))
        ));
        let valid = contract();
        assert_eq!(valid.pid(), RECEIPT_PID);
        assert_eq!(valid.start_utc(), RECEIPT_START);
        assert_eq!(valid.executable(), Path::new(RECEIPT_EXECUTABLE));
        assert_eq!(valid.config_flag(), ConfigFlag::Catalog);
        assert_eq!(valid.config(), Path::new(RECEIPT_CONFIG));
    }

    #[test]
    fn a_wrong_root_contract_is_forwarded_exactly_and_only_the_helper_can_refuse_it() {
        let scratch = Scratch::new("wrong-root");
        write_helper(scratch.root());
        let wrong = StopContract::new(
            RECEIPT_PID,
            RECEIPT_START,
            r"D:\Foreign\python.exe",
            ConfigFlag::Catalog,
            r"D:\Foreign\models.json",
        )
        .expect("a shape-valid but foreign contract");
        let refusal = CommandExit {
            success: false,
            code: Some(1),
            detail: "The expected executable is not the installed controller image; preserved."
                .into(),
        };
        let (mut runner, _runs) = RecordingRunner::new(Ok(refusal.clone()));
        let observed = Cell::new(0);
        let outcome = ControllerStop::new(scratch.root()).stop(&wrong, &mut runner, || {
            observed.set(observed.get() + 1);
            retired_memory_unproven()
        });
        assert_eq!(outcome, StopOutcome::HelperFailed(refusal));
        assert_eq!(observed.get(), 0);
        // The wrapper forwards caller-confirmed values verbatim. Deriving the
        // allowed role is the helper's responsibility, so nothing is rewritten
        // to make a foreign contract look acceptable.
        let arguments = &runner.arguments;
        let value_of = |flag: &str| {
            arguments
                .iter()
                .position(|argument| argument == flag)
                .map(|index| arguments[index + 1].clone())
                .expect(flag)
        };
        assert_eq!(value_of("-ExpectedExecutable"), r"D:\Foreign\python.exe");
        assert_eq!(value_of("-ExpectedConfig"), r"D:\Foreign\models.json");
    }

    #[test]
    fn the_bundled_helper_source_is_the_reviewed_script() {
        assert!(HELPER_SOURCE.starts_with(b"param("));
        assert!(HELPER_SOURCE.len() <= MAX_HELPER_BYTES);
    }

    #[test]
    fn the_bundled_helper_carries_the_strict_retirement_contract() {
        let helper = std::str::from_utf8(HELPER_SOURCE).expect("the helper source is UTF-8");
        assert!(helper.contains("function Invoke-StrataStrictRetirement"));
        assert!(helper.contains("function Assert-StrataStrictRetirement"));
        assert_eq!(
            helper.matches("/v1/unload").count(),
            1,
            "only the unchanged legacy route may unload separately"
        );
    }

    #[test]
    fn a_stale_or_foreign_same_name_helper_is_refused_before_invoke() {
        let scratch = Scratch::new("stale-helper");
        let helper = scratch
            .root()
            .join("interfence-engine")
            .join("control")
            .join("strata-latest.ps1");
        fs::create_dir_all(helper.parent().expect("helper parent")).expect("helper parent");
        let mut truncated = HELPER_SOURCE.to_vec();
        truncated.truncate(truncated.len() - 1);
        for bytes in [
            b"# old same-name helper; never executed\n".to_vec(),
            truncated,
            vec![b'x'; MAX_HELPER_BYTES + 1],
        ] {
            fs::write(&helper, &bytes).expect("helper fixture");
            let (mut runner, runs) = RecordingRunner::new(Ok(success()));
            let observed = Cell::new(0);
            let outcome =
                ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, || {
                    observed.set(observed.get() + 1);
                    retired_memory_unproven()
                });
            assert!(
                matches!(outcome, StopOutcome::Refused(Refusal::HelperUnverified(_))),
                "a same-name helper with different bytes must be refused"
            );
            assert_eq!(runs.get(), 0, "the helper must never be invoked");
            assert_eq!(observed.get(), 0);
        }
    }

    #[test]
    fn the_held_sharing_guard_blocks_modification_and_replacement() {
        let scratch = Scratch::new("sharing-guard");
        let helper = write_helper(scratch.root());
        let guard = verify_helper_source(&helper).expect("the bundled bytes verify");
        assert!(fs::OpenOptions::new().write(true).open(&helper).is_err());
        assert!(fs::write(&helper, b"tampered").is_err());
        assert!(fs::remove_file(&helper).is_err());
        let replacement = scratch.root().join("replacement.ps1");
        fs::write(&replacement, b"replacement").expect("replacement fixture");
        assert!(fs::rename(&replacement, &helper).is_err());
        assert!(fs::copy(&replacement, &helper).is_err());
        drop(guard);
        fs::write(&helper, b"after the guard").expect("writable after the guard drops");
    }

    #[cfg(windows)]
    #[test]
    fn a_helper_that_cannot_be_locked_is_refused_without_fallback() {
        use std::os::windows::fs::OpenOptionsExt;
        let scratch = Scratch::new("lock-refused");
        let helper = write_helper(scratch.root());
        let blocker = fs::OpenOptions::new()
            .read(true)
            .share_mode(0)
            .open(&helper)
            .expect("an exclusive fixture handle");
        let (mut runner, runs) = RecordingRunner::new(Ok(success()));
        let outcome = ControllerStop::new(scratch.root()).stop(
            &contract(),
            &mut runner,
            retired_memory_unproven,
        );
        assert!(matches!(outcome, StopOutcome::Refused(Refusal::HelperUnverified(_))));
        assert_eq!(runs.get(), 0);
        drop(blocker);
    }

    #[test]
    fn the_sharing_guard_is_held_while_the_invocation_runs() {
        let scratch = Scratch::new("guard-during-run");
        let helper = write_helper(scratch.root());
        let replacement = scratch.root().join("replacement.ps1");
        fs::write(&replacement, b"replacement").expect("replacement fixture");
        let mut runner = GuardProbeRunner {
            exit: Some(Ok(success())),
            helper: helper.clone(),
            replacement,
            write_blocked: None,
            replace_blocked: None,
        };
        let outcome = ControllerStop::new(scratch.root()).stop(
            &contract(),
            &mut runner,
            retired_memory_unproven,
        );
        assert_eq!(outcome, StopOutcome::Stopped { memory: MemoryState::Unproven });
        assert_eq!(runner.write_blocked, Some(true));
        assert_eq!(runner.replace_blocked, Some(true));
        // The guard is released after the invocation.
        fs::write(&helper, b"after the guard").expect("writable after stop returns");
    }

    #[test]
    fn a_relative_or_missing_root_is_refused() {
        assert!(matches!(
            ControllerStop::new(Path::new("relative/root")).validate(),
            Err(Refusal::TrustedRoot(_))
        ));
        let scratch = Scratch::new("missing-root");
        let missing = scratch.root().join("does-not-exist");
        assert!(matches!(
            ControllerStop::new(missing.as_path()).validate(),
            Err(Refusal::TrustedRoot(_))
        ));
    }

    #[test]
    fn a_root_with_a_parent_component_is_refused() {
        let scratch = Scratch::new("parent-root");
        let with_parent = scratch.root().join("..").join("elsewhere");
        assert!(matches!(
            ControllerStop::new(with_parent.as_path()).validate(),
            Err(Refusal::TrustedRoot(_))
        ));
    }

    #[test]
    fn a_missing_helper_is_refused_before_anything_runs() {
        let scratch = Scratch::new("missing-helper");
        let (mut runner, runs) = RecordingRunner::new(Ok(success()));
        let observed = Cell::new(0);
        let outcome = ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, || {
            observed.set(observed.get() + 1);
            retired_memory_unproven()
        });
        assert!(matches!(outcome, StopOutcome::Refused(Refusal::OwnedHelper(_))));
        assert_eq!(runs.get(), 0);
        assert_eq!(observed.get(), 0);
    }

    #[test]
    fn a_helper_that_is_not_a_real_file_is_refused() {
        let scratch = Scratch::new("helper-directory");
        fs::create_dir_all(
            scratch.root().join("interfence-engine").join("control").join("strata-latest.ps1"),
        )
        .expect("helper directory");
        assert!(matches!(
            ControllerStop::new(scratch.root()).validate(),
            Err(Refusal::OwnedHelper(_))
        ));
    }

    #[test]
    fn a_helper_ancestor_that_is_a_file_is_refused() {
        let scratch = Scratch::new("ancestor-file");
        fs::write(scratch.root().join("interfence-engine"), "not a directory")
            .expect("ancestor file");
        assert!(matches!(
            ControllerStop::new(scratch.root()).validate(),
            Err(Refusal::OwnedHelper(_))
        ));
    }

    #[cfg(windows)]
    #[test]
    fn a_reparse_point_ancestor_is_refused() {
        let scratch = Scratch::new("reparse");
        let outside = scratch.root().join("outside");
        let control = outside.join("control");
        fs::create_dir_all(&control).expect("outside control");
        fs::write(control.join("strata-latest.ps1"), "# fixture\n").expect("outside helper");
        let link = scratch.root().join("interfence-engine");
        if std::os::windows::fs::symlink_dir(&outside, &link).is_err() {
            eprintln!("skipped: directory symbolic links are not permitted in this environment");
            return;
        }
        match ControllerStop::new(scratch.root()).validate() {
            Err(Refusal::OwnedHelper(reason)) => {
                assert!(reason.contains("reparse") || reason.contains("symbolic"), "{reason}")
            }
            Err(other) => panic!("unexpected refusal {other:?}"),
            Ok(()) => panic!("a reparse point ancestor must be refused"),
        }
    }

    #[cfg(windows)]
    #[test]
    fn system_powershell_is_the_installed_windows_powershell() {
        let powershell = system_powershell().expect("the installed Windows PowerShell must resolve");
        assert!(powershell.is_absolute());
        assert!(powershell.ends_with(Path::new(
            r"System32\WindowsPowerShell\v1.0\powershell.exe"
        )));
        assert!(fs::symlink_metadata(&powershell)
            .expect("the installed powershell.exe")
            .file_type()
            .is_file());
    }

    #[test]
    fn every_component_verdict_refuses_links_reparse_and_wrong_roles() {
        assert_eq!(
            check_component(ObservedKind::SymbolicLink, false),
            Err("is a symbolic link")
        );
        assert_eq!(check_component(ObservedKind::Reparse, true), Err("is a reparse point"));
        assert_eq!(
            check_component(ObservedKind::Other, false),
            Err("is not a regular file or directory")
        );
        assert_eq!(
            check_component(ObservedKind::File, false),
            Err("is not a real directory")
        );
        assert_eq!(
            check_component(ObservedKind::Directory, true),
            Err("is not a real file")
        );
        assert_eq!(check_component(ObservedKind::Directory, false), Ok(()));
        assert_eq!(check_component(ObservedKind::File, true), Ok(()));
    }

    #[test]
    fn a_helper_failure_is_reported_and_nothing_is_observed() {
        let scratch = Scratch::new("helper-failure");
        write_helper(scratch.root());
        let failure =
            CommandExit { success: false, code: Some(1), detail: "Strata is working".into() };
        let (mut runner, runs) = RecordingRunner::new(Ok(failure.clone()));
        let observed = Cell::new(0);
        let outcome = ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, || {
            observed.set(observed.get() + 1);
            retired_memory_unproven()
        });
        assert_eq!(outcome, StopOutcome::HelperFailed(failure));
        assert_eq!(runs.get(), 1);
        assert_eq!(observed.get(), 0);
    }

    #[test]
    fn a_runner_error_is_reported_and_nothing_is_observed() {
        let scratch = Scratch::new("runner-error");
        write_helper(scratch.root());
        let (mut runner, _runs) = RecordingRunner::new(Err("could not spawn".into()));
        let observed = Cell::new(0);
        let outcome = ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, || {
            observed.set(observed.get() + 1);
            retired_memory_unproven()
        });
        assert_eq!(outcome, StopOutcome::RunFailed("could not spawn".into()));
        assert_eq!(observed.get(), 0);
    }

    #[test]
    fn a_successful_helper_without_retirement_proof_is_never_reported_stopped() {
        for observation in [
            RetirementObservation {
                endpoint: EndpointState::Answering("controller still answers".into()),
                process: ProcessState::Retired,
                memory: MemoryState::Released,
            },
            RetirementObservation {
                endpoint: EndpointState::Refused,
                process: ProcessState::Alive("supervisor 4242".into()),
                memory: MemoryState::Held("resident model".into()),
            },
            RetirementObservation {
                endpoint: EndpointState::Unknown("probe timed out".into()),
                process: ProcessState::Unknown("access denied".into()),
                memory: MemoryState::Unproven,
            },
            RetirementObservation {
                endpoint: EndpointState::Refused,
                process: ProcessState::Unknown("access denied".into()),
                memory: MemoryState::Unproven,
            },
        ] {
            let scratch = Scratch::new("not-proven");
            write_helper(scratch.root());
            let (mut runner, _runs) = RecordingRunner::new(Ok(success()));
            let expected = observation.clone();
            let outcome =
                ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, move || observation.clone());
            assert!(!expected.proves_retired());
            assert_eq!(outcome, StopOutcome::RetirementNotProven(expected));
        }
    }

    #[test]
    fn listener_absence_alone_never_proves_memory_release() {
        let observation = retired_memory_unproven();
        assert!(observation.proves_retired());
        assert!(!observation.proves_memory_release());
        assert!(!MemoryState::Unproven.proves_release());
        assert!(!MemoryState::Held("gpu allocation".into()).proves_release());
        assert!(MemoryState::Released.proves_release());
    }

    #[test]
    fn retired_with_separate_memory_evidence_reports_both() {
        let scratch = Scratch::new("released");
        write_helper(scratch.root());
        for memory in [
            MemoryState::Released,
            MemoryState::Unproven,
            MemoryState::Held("driver allocation".into()),
        ] {
            let (mut runner, _runs) = RecordingRunner::new(Ok(success()));
            let reported = memory.clone();
            let outcome = ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, move || {
                RetirementObservation {
                    endpoint: EndpointState::Refused,
                    process: ProcessState::Retired,
                    memory: reported.clone(),
                }
            });
            assert_eq!(outcome, StopOutcome::Stopped { memory: memory.clone() });
            match outcome {
                StopOutcome::Stopped { memory } => {
                    assert_eq!(memory.proves_release(), memory == MemoryState::Released)
                }
                other => panic!("unexpected outcome {other:?}"),
            }
        }
    }

    #[test]
    fn the_observer_is_fresh_after_the_helper_and_called_exactly_once() {
        let scratch = Scratch::new("fresh");
        write_helper(scratch.root());
        let (mut runner, runs) = RecordingRunner::new(Ok(success()));
        let observed = Cell::new(0);
        let outcome = ControllerStop::new(scratch.root()).stop(&contract(), &mut runner, || {
            assert_eq!(runs.get(), 1, "the observer must run after the helper, never before");
            observed.set(observed.get() + 1);
            retired_memory_unproven()
        });
        assert_eq!(outcome, StopOutcome::Stopped { memory: MemoryState::Unproven });
        assert_eq!(runs.get(), 1);
        assert_eq!(observed.get(), 1);
    }

    #[test]
    fn bounded_detail_is_single_line_and_capped() {
        let stderr =
            format!("first line\nsecond line {}", "x".repeat(MAX_DETAIL_CHARS * 2)).into_bytes();
        let detail = bounded_detail(&stderr, &[]);
        assert!(!detail.contains('\n'));
        assert_eq!(detail.chars().count(), MAX_DETAIL_CHARS + 3);
        assert_eq!(bounded_detail(&[], &b"stdout fallback".to_vec()), "stdout fallback");
        assert_eq!(bounded_detail(&[], &[]), "");
    }
}
