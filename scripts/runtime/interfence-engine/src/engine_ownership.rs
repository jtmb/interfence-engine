//! Ownership evidence for one engine process.
//!
//! This module answers one question only: does the process recorded in an
//! ownership receipt still exist, and is it exactly the recorded process? It
//! never starts, stops, loads or reconfigures anything. Ordering, confirmation
//! and retirement stay in [`engine_transition`](crate::engine_transition); this
//! is not a second lifecycle.
//!
//! The receipt mirrors `Read-OwnedServer` in
//! `scripts/runtime/strata-latest.ps1`: the recorded pid, its exact creation
//! time, the launcher executable and the config path passed to it. It is
//! deliberately stricter than that script:
//!
//! - the executable is an OS-resolved [`FinalPath`], not a raw string;
//! - the config must be bound exactly once by its supported `--catalog` or
//!   `--config` flag as an exact value, not a `-like` substring;
//! - a live pid with a different creation time is reported as [`Ownership::Reused`]
//!   instead of being treated as the owned process;
//! - identity is never inferred from a process name or a listening port.
//!
//! Retirement is not memory release. [`Ownership::Retired`] and
//! [`Ownership::Reused`] prove only that the recorded process is gone. Windows
//! can still hold committed pages, working sets, driver allocations or GPU
//! memory, so the adapter must obtain separate memory evidence before starting
//! a replacement ([`engine_transition::Observation::Available`](crate::engine_transition::Observation::Available)
//! already requires it). Nothing this module observes can prove release.
//!
//! Integration boundary: a Win32 junction (or symlink, or 8.3 short name) can
//! make two different path strings name one executable. Raw strings are never
//! treated as proof: [`FinalPath`] is constructed only by [`FinalPath::resolve`],
//! which asks the OS for the final path, and an observation whose executable
//! could not be resolved carries [`ExecutableObservation::Unresolved`] and
//! classifies as [`Ownership::Unknown`]. The adapter must use these types, not
//! its own lexical comparison. `..` is never collapsed lexically.
//!
//! Wiring: the adapter implements `engine_transition::Ports::probe` by probing
//! the pid, attaching the exact argv it recorded at launch, and calling
//! [`OwnershipReceipt::classify`]. `Occupied` can become
//! `Observation::Active`; `Retired`/`Reused` must stay `Observation::Retiring`
//! until separate memory evidence proves availability; `Unknown` becomes
//! `Observation::Unknown`. No ownership result maps directly to
//! `Observation::Available`.

use std::fmt;
use std::net::SocketAddr;
#[cfg(any(windows, test))]
use std::net::SocketAddrV4;
use std::path::{Path, PathBuf};

/// Exact process identity: a pid is only half of it.
///
/// Windows reuses pids, so a pid alone can name a different process later. The
/// creation timestamp belongs to the process object and cannot change while
/// that process exists.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ProcessIdentity {
    pub pid: u32,
    /// Raw Windows FILETIME ticks: 100 ns units since 1601-01-01 UTC.
    ///
    /// `D:\Codex\strata\runtime\owner.json` stores the same instant as an ISO
    /// `startUtc` string. The adapter must convert it to exactly these ticks,
    /// never round it to seconds.
    pub created_100ns: u64,
}

impl ProcessIdentity {
    pub const fn new(pid: u32, created_100ns: u64) -> Self {
        Self { pid, created_100ns }
    }
}

/// One launcher flag that can bind a configuration path.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ConfigFlag {
    Catalog,
    Config,
}

impl ConfigFlag {
    pub const fn token(self) -> &'static str {
        match self {
            Self::Catalog => "--catalog",
            Self::Config => "--config",
        }
    }

    fn from_token(argument: &str) -> Option<Self> {
        match argument {
            "--catalog" => Some(Self::Catalog),
            "--config" => Some(Self::Config),
            _ => None,
        }
    }

    fn inline_prefix(self) -> &'static str {
        match self {
            Self::Catalog => "--catalog=",
            Self::Config => "--config=",
        }
    }

    fn inline(argument: &str) -> Option<Self> {
        [Self::Catalog, Self::Config]
            .into_iter()
            .find(|flag| argument.starts_with(flag.inline_prefix()))
    }
}

/// The one exact configuration binding an owned launcher recorded.
///
/// `flag` is the supported launcher flag and `token` is the exact argv value
/// that followed it. A path alone is not a binding: it must be the value of
/// this flag, exactly once.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct OwnedConfig {
    pub flag: ConfigFlag,
    pub token: String,
}

impl OwnedConfig {
    pub fn new(flag: ConfigFlag, token: impl Into<String>) -> Self {
        Self { flag, token: token.into() }
    }
}

/// A path the OS resolved to its final form.
///
/// The inner path is private and the only constructor is [`FinalPath::resolve`],
/// which on Windows opens the path and asks the filesystem for its final name
/// (`GetFinalPathNameByHandleW` through `std::fs::canonicalize`). That resolves
/// Win32 junctions, symlinks, 8.3 short names and `..` through the real object
/// namespace. A raw observed string can never be mistaken for this proof.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct FinalPath(PathBuf);

impl FinalPath {
    /// Resolve an existing path. `None` when it does not exist, is not
    /// accessible, or the OS cannot produce a final name.
    pub fn resolve(path: &Path) -> Option<Self> {
        std::fs::canonicalize(path).ok().map(Self)
    }

    pub fn as_path(&self) -> &Path {
        &self.0
    }

    /// Whether two OS-resolved paths name the same file.
    ///
    /// Both sides already went through the resolver, so a normalized,
    /// ASCII-case-insensitive comparison is sufficient. A non-Unicode path is
    /// never claimed equal.
    pub fn same_file(&self, other: &Self) -> bool {
        match (normalize_windows_path(&self.0), normalize_windows_path(&other.0)) {
            (Some(left), Some(right)) => left.eq_ignore_ascii_case(&right),
            _ => false,
        }
    }
}

/// The observed executable path, resolved or explicitly not.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ExecutableObservation {
    /// Proven final path from [`FinalPath::resolve`].
    Final(FinalPath),
    /// Raw path as reported by the process. Never treated as a match.
    Unresolved(PathBuf),
}

impl ExecutableObservation {
    /// Resolve one observed path. Failure keeps the raw string labelled
    /// unresolved instead of promoting it to a known path.
    pub fn resolve(path: &Path) -> Self {
        match FinalPath::resolve(path) {
            Some(final_path) => Self::Final(final_path),
            None => Self::Unresolved(path.to_path_buf()),
        }
    }
}

/// What an owned launcher recorded about the process it created.
///
/// The fields are exactly the identity-bearing parts of the `Read-OwnedServer`
/// contract: `pid`, `startUtc`, the launcher executable and the config binding.
/// A display name, a port or a model name is not identity and has no field.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct OwnershipReceipt {
    pub identity: ProcessIdentity,
    /// Final executable path, with junctions and short names resolved.
    pub canonical_executable: FinalPath,
    /// The supported flag and exact value that identify the owned config.
    pub config: OwnedConfig,
}

impl OwnershipReceipt {
    pub fn new(identity: ProcessIdentity, canonical_executable: FinalPath, config: OwnedConfig) -> Self {
        Self { identity, canonical_executable, config }
    }

    /// Classify one fresh observation against this receipt.
    ///
    /// Only [`Ownership::Occupied`] positively identifies the recorded
    /// process. Everything else is preserved, never acted on.
    pub fn classify(&self, observation: &ProcessObservation) -> Ownership {
        if self.identity.pid == 0 || self.config.token.is_empty() {
            return Ownership::Unknown(UnknownReason::IncompleteReceipt);
        }
        match observation {
            ProcessObservation::Absent => Ownership::Retired,
            ProcessObservation::Exited(identity) => self.classify_identity(identity),
            ProcessObservation::Present(snapshot) => self.classify_present(snapshot),
            ProcessObservation::Unavailable(reason) => {
                Ownership::Unknown(UnknownReason::ObservationUnavailable(reason.clone()))
            }
        }
    }

    fn classify_identity(&self, identity: &ProcessIdentity) -> Ownership {
        if identity.pid != self.identity.pid {
            Ownership::Unknown(UnknownReason::InconsistentSnapshot)
        } else if identity.created_100ns != self.identity.created_100ns {
            // Windows cannot reuse a pid while the original process exists,
            // so a different creation time proves the receipt process is gone.
            Ownership::Reused
        } else {
            Ownership::Retired
        }
    }

    fn classify_present(&self, snapshot: &ProcessSnapshot) -> Ownership {
        if snapshot.identity.pid != self.identity.pid {
            return Ownership::Unknown(UnknownReason::InconsistentSnapshot);
        }
        if snapshot.identity.created_100ns != self.identity.created_100ns {
            // Windows cannot reuse a pid while the original process exists,
            // so a different creation time proves the receipt process is gone.
            return Ownership::Reused;
        }
        match &snapshot.executable {
            ExecutableObservation::Final(observed) if observed.same_file(&self.canonical_executable) => {}
            // A different final path is not the recorded image, and an
            // unresolved raw string is not proof of anything.
            ExecutableObservation::Final(_) | ExecutableObservation::Unresolved(_) => {
                return Ownership::Unknown(UnknownReason::ExecutableUnverified)
            }
        }
        match &snapshot.arguments {
            None => Ownership::Unknown(UnknownReason::CommandLineUnavailable),
            Some(arguments) if !arguments.binds_config_exactly(&self.config) => {
                Ownership::Unknown(UnknownReason::ConfigNotProven)
            }
            Some(_) => Ownership::Occupied,
        }
    }
}

/// One observed argument vector, kept opaque on purpose.
///
/// Ownership needs one exact-binding question only, and a command line can
/// carry arbitrary data. This type has no accessor that returns its elements
/// and its [`fmt::Debug`] output is redacted, so an adapter cannot accidentally
/// log a credential passed on a command line.
#[derive(Clone, PartialEq, Eq)]
pub struct Arguments(Vec<String>);

impl Arguments {
    pub fn new(arguments: Vec<String>) -> Self {
        Self(arguments)
    }

    /// Whether these arguments bind exactly one supported config flag, it is
    /// `expected.flag`, and its value is exactly `expected.token`.
    ///
    /// Rejected on purpose:
    /// - the token as a bare argument or under an unrelated flag;
    /// - the token under the other supported flag;
    /// - duplicate bindings of the same flag or a second supported flag;
    /// - the inline `--catalog=<value>` / `--config=<value>` representation;
    /// - any further occurrence of the token outside its one binding.
    pub fn binds_config_exactly(&self, expected: &OwnedConfig) -> bool {
        if expected.token.is_empty() {
            return false;
        }
        let mut bound = false;
        let mut index = 0;
        while index < self.0.len() {
            let argument = self.0[index].as_str();
            if argument == "--" {
                // After the terminator nothing is a binding. Any config
                // representation or repeated token there is ambiguous.
                return bound
                    && !self.0[index + 1..].iter().any(|value| {
                        value.contains(&expected.token)
                            || ConfigFlag::from_token(value).is_some()
                            || ConfigFlag::inline(value).is_some()
                    });
            }
            if let Some(flag) = ConfigFlag::from_token(argument) {
                if bound || flag != expected.flag {
                    return false;
                }
                match self.0.get(index + 1) {
                    Some(value) if value == &expected.token => bound = true,
                    _ => return false,
                }
                index += 2;
                continue;
            }
            if ConfigFlag::inline(argument).is_some() {
                return false;
            }
            // The token may appear only as the one value consumed above;
            // anywhere else it is a duplicate or conflicting representation.
            if argument.contains(&expected.token) {
                return false;
            }
            index += 1;
        }
        bound
    }
}

impl fmt::Debug for Arguments {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(formatter, "Arguments(<{} redacted>)", self.0.len())
    }
}

/// Which controller launch is being validated.
///
/// The phase is explicit so a pre-stop check cannot quietly accept a flag that
/// the post-Serve replacement proof must refuse.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LaunchPhase {
    /// The current controller checked before Stop. The caller requires unloaded
    /// status. Its launcher may have appended one trailing `--initial-model
    /// VALUE` to select a model without loading it.
    ConfirmedOwner,
    /// A candidate observed after Serve. Its command line must match the plain
    /// unloaded launch on both sides of the authenticated status read.
    Replacement,
}

/// Validate the exact owned controller launch from observed argv.
///
/// The one reviewed launch shape (see `start_runtime.py`) is:
///
/// `[python image, -B, -u, trusted script, --catalog CATALOG, (--initial-model VALUE)?]`
///
/// The optional trailing pair is accepted only for
/// [`LaunchPhase::ConfirmedOwner`]; a [`LaunchPhase::Replacement`] carrying it
/// is refused even when every other token is exact.
///
/// Every element must be accounted for: a missing, duplicated, reordered or
/// foreign token is refused, and the catalog binding is checked by
/// [`Arguments::binds_config_exactly`], the same classifier ownership uses.
/// The image and script are compared by Windows path normalization, never as
/// raw substrings. No token is echoed in a refusal.
pub fn controller_command(
    arguments: &Arguments,
    python_image: &FinalPath,
    trusted_script: &FinalPath,
    catalog: &str,
    phase: LaunchPhase,
) -> Result<(), String> {
    let tokens = &arguments.0;
    if tokens.len() < 6 {
        return Err("the controller launch has fewer arguments than the owned launch".into());
    }
    let same = |observed: &str, expected: &Path| match (
        normalize_windows_path(Path::new(observed)),
        normalize_windows_path(expected),
    ) {
        (Some(left), Some(right)) => left.eq_ignore_ascii_case(&right),
        _ => false,
    };
    if !same(&tokens[0], python_image.as_path()) {
        return Err("the controller launch does not start the installed Python image".into());
    }
    if tokens[1] != "-B" || tokens[2] != "-u" {
        return Err("the controller launch is not the owned unbuffered invocation".into());
    }
    if !same(&tokens[3], trusted_script.as_path()) {
        return Err("the controller launch does not run the trusted controller script".into());
    }
    let rest = &tokens[4..];
    if rest[0] != "--catalog" {
        return Err("the controller launch does not bind --catalog".into());
    }
    match (&rest[2..], phase) {
        ([], _) => {}
        ([flag, model], LaunchPhase::ConfirmedOwner)
            if flag == "--initial-model" && !model.is_empty() && !model.starts_with('-') => {}
        (_, LaunchPhase::Replacement) => {
            return Err(
                "the post-Serve launch must end after the catalog value; --initial-model and other trailing arguments are not allowed"
                    .into(),
            );
        }
        (_, LaunchPhase::ConfirmedOwner) => {
            return Err("the controller launch has an unexpected argument".into());
        }
    }
    if !arguments.binds_config_exactly(&OwnedConfig::new(ConfigFlag::Catalog, catalog)) {
        return Err("the controller launch does not bind the expected catalog exactly once".into());
    }
    Ok(())
}

/// Observed facts about a running process that holds a pid.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ProcessSnapshot {
    pub identity: ProcessIdentity,
    /// Executable path as observed, resolved or explicitly unresolved.
    pub executable: ExecutableObservation,
    /// Full argv when positively observed; `None` when it cannot be read.
    pub arguments: Option<Arguments>,
}

/// One fresh observation of a pid.
///
/// A snapshot is a single moment. Re-probe immediately before any stop or
/// start decision; never reuse an earlier observation.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ProcessObservation {
    /// Positively no process object exists for the pid (not an empty or
    /// filtered enumeration, and not a timeout).
    Absent,
    /// The process object exists and is running, with these observed fields.
    Present(ProcessSnapshot),
    /// The process object exists but has exited.
    Exited(ProcessIdentity),
    /// The pid could not be observed: access denied, unsupported or failed.
    Unavailable(String),
}

/// Positive ownership classification of one receipt against one observation.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Ownership {
    /// The exact recorded process is alive: pid, creation time, final
    /// executable path and one exact config binding all match.
    Occupied,
    /// The pid now names a different process. The recorded process is gone
    /// and the pid must never be touched.
    Reused,
    /// The recorded process does not exist or has exited.
    ///
    /// This is process retirement only. It says nothing about freed RAM, VRAM
    /// or committed pages.
    Retired,
    /// The evidence is incomplete or contradictory; make no claim.
    Unknown(UnknownReason),
}

impl Ownership {
    /// Whether the recorded process itself is positively gone.
    ///
    /// [`Ownership::Reused`] also proves this: Windows cannot reuse a pid while
    /// the original process exists.
    ///
    /// This never proves memory release; see [`Ownership::proves_memory_release`].
    pub fn proves_process_retired(&self) -> bool {
        matches!(self, Self::Retired | Self::Reused)
    }

    /// Always false.
    ///
    /// Process monitoring cannot prove that the engine's memory was released.
    /// The method exists so an adapter must write an explicit, separate memory
    /// check instead of treating retirement as availability.
    pub fn proves_memory_release(&self) -> bool {
        false
    }
}

/// Why ownership could not be decided.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum UnknownReason {
    /// The receipt cannot identify anything: pid 0 or an empty config token.
    IncompleteReceipt,
    /// The observation was denied, unsupported or failed.
    ObservationUnavailable(String),
    /// The snapshot's pid does not match the receipt.
    InconsistentSnapshot,
    /// The executable is a different final path, or the observed path was
    /// never resolved. An unresolved raw string is never "known".
    ExecutableUnverified,
    /// The argument vector was not observed, so the config binding is unproven.
    CommandLineUnavailable,
    /// No single supported flag binds the recorded token exactly.
    ConfigNotProven,
}

/// Normalize one Windows path for comparison.
///
/// Removes the verbatim prefix (`\\?\` and `\\?\UNC\`), maps `/` to `\` and
/// removes trailing separators. It does not touch case, resolve reparse points,
/// expand 8.3 names or collapse `.`/`..`: those require the filesystem, which
/// [`FinalPath`] owns. This is a string helper only, never proof of identity.
fn normalize_windows_path(path: &Path) -> Option<String> {
    let text = path.to_str()?;
    let mut normalized = text.replace('/', "\\");
    if let Some(rest) = normalized.strip_prefix(r"\\?\UNC\") {
        normalized = format!(r"\\{rest}");
    } else if let Some(rest) = normalized.strip_prefix(r"\\?\") {
        normalized = rest.to_string();
    }
    while normalized.len() > 3 && normalized.ends_with('\\') {
        normalized.pop();
    }
    Some(normalized)
}

/// Read-only observation of one Windows process.
///
/// Opens the process with `PROCESS_QUERY_LIMITED_INFORMATION` only: no
/// terminate, no memory read, no handle inheritance, no launch. It returns the
/// pid, creation time, executable path and running/exited state.
///
/// This probe is deliberately partial. `PROCESS_QUERY_LIMITED_INFORMATION`
/// cannot read another process's command line, so a live matching process is
/// returned with `arguments: None` and classifies as
/// [`UnknownReason::CommandLineUnavailable`], never [`Ownership::Occupied`].
/// The adapter must add the exact argument vector from its own launcher record.
/// Tests never execute this function.
#[cfg(windows)]
pub fn probe_process(pid: u32) -> ProcessObservation {
    if pid == 0 {
        return ProcessObservation::Unavailable("pid 0 is not a process".into());
    }
    win32::probe(pid)
}

/// Non-Windows stub: owning a Windows engine is unsupported rather than guessed.
#[cfg(not(windows))]
pub fn probe_process(_pid: u32) -> ProcessObservation {
    ProcessObservation::Unavailable("process probing is implemented for Windows only".into())
}

/// Read one live process's exact argument vector.
///
/// This uses `NtQueryInformationProcess(ProcessCommandLineInformation)` with
/// `PROCESS_QUERY_LIMITED_INFORMATION` only: no memory read, no write, no
/// terminate and no launch. The command line is bounded; a longer, empty or
/// malformed answer is an error rather than a truncated vector. The caller must
/// bracket this read with process identity samples: a pid can be reused.
///
/// The text is the OS command line, split with the same Windows parser the
/// ownership helper uses. It is not a re-read of the process's own C runtime
/// vector, so a pathological quoting form is an observation limit.
#[cfg(windows)]
pub fn probe_arguments(pid: u32) -> Result<Arguments, String> {
    if pid == 0 {
        return Err("pid 0 is not a process".into());
    }
    win32::command_line(pid)
}

#[cfg(not(windows))]
pub fn probe_arguments(_pid: u32) -> Result<Arguments, String> {
    Err("command-line probing is implemented for Windows only".into())
}

/// Upper bound on one controller command line.
const MAX_COMMAND_LINE_BYTES: usize = 64 * 1024;

/// Extract the UTF-16 command line text from one `ProcessCommandLineInformation`
/// response: a `UNICODE_STRING` header whose `Buffer` points inside the same
/// allocation, followed by the string.
fn command_line_text(bytes: &[u8]) -> Result<String, String> {
    let pointer_size = std::mem::size_of::<usize>();
    // UNICODE_STRING { USHORT Length; USHORT MaximumLength; PWSTR Buffer; }
    let pointer_offset: usize = if pointer_size == 8 { 8 } else { 4 };
    let header = pointer_offset
        .checked_add(pointer_size)
        .ok_or("the command line response header overflows")?;
    if bytes.len() < header {
        return Err("the command line response is shorter than its header".into());
    }
    let length = u16::from_ne_bytes(bytes[0..2].try_into().expect("two bytes")) as usize;
    if length == 0 || length % 2 != 0 || length > MAX_COMMAND_LINE_BYTES {
        return Err("the command line length is empty, malformed or over the bound".into());
    }
    let base = bytes.as_ptr() as usize;
    let buffer = usize::from_ne_bytes(
        bytes[pointer_offset..header].try_into().expect("pointer bytes"),
    );
    let end = buffer.checked_add(length).ok_or("the command line pointer overflows")?;
    if buffer < base || end > base + bytes.len() {
        return Err("the command line points outside its response".into());
    }
    let start = buffer - base;
    let units: Vec<u16> = bytes[start..start + length]
        .chunks_exact(2)
        .map(|pair| u16::from_ne_bytes([pair[0], pair[1]]))
        .collect();
    let text = String::from_utf16(&units)
        .map_err(|_| "the command line is not valid UTF-16".to_string())?;
    if text.is_empty() {
        return Err("the command line is empty".into());
    }
    Ok(text)
}

/// One observation of the Windows TCP listener table for a fixed local endpoint.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ListenerObservation {
    /// No TCP listener row exists on the port (IPv4 or IPv6).
    Absent,
    /// The only listener on the port binds the exact IPv4 address and has an owner.
    Bound(u32),
    /// A wildcard, different address, missing PID or competing listener on the port.
    Ambiguous,
    /// The table could not be read or was malformed; make no claim.
    Unknown(String),
}

/// Read the OS's listener PID without connecting or starting a process.
/// A wildcard or IPv6 listener cannot prove ownership of a specific IPv4 bind.
#[cfg(windows)]
pub fn probe_listener(address: SocketAddr) -> ListenerObservation {
    let SocketAddr::V4(address) = address else {
        return ListenerObservation::Unknown("the controller needs an exact IPv4 address".into());
    };
    if address.ip().is_unspecified() || address.port() == 0 {
        return ListenerObservation::Unknown("the controller needs an exact address and port".into());
    }
    let observe = || {
        let v4 = win32::listener_table(AddressFamily::Ipv4)?;
        let v6 = win32::listener_table(AddressFamily::Ipv6)?;
        classify_listener(address, &v4, &v6).map_err(str::to_string)
    };
    observe().unwrap_or_else(ListenerObservation::Unknown)
}

#[cfg(not(windows))]
pub fn probe_listener(_address: SocketAddr) -> ListenerObservation {
    ListenerObservation::Unknown("TCP listener ownership is implemented for Windows only".into())
}

#[cfg(any(windows, test))]
#[derive(Clone, Copy)]
#[repr(u32)]
enum AddressFamily {
    Ipv4 = 2,
    Ipv6 = 23,
}

#[cfg(any(windows, test))]
fn classify_listener(
    address: SocketAddrV4,
    v4: &[u8],
    v6: &[u8],
) -> Result<ListenerObservation, &'static str> {
    let mut v4 = listeners_on_port(v4, AddressFamily::Ipv4, address.port())?;
    let mut v6 = listeners_on_port(v6, AddressFamily::Ipv6, address.port())?;
    match (v4.next(), v4.next(), v6.next()) {
        (None, None, None) => Ok(ListenerObservation::Absent),
        (Some(row), None, None) if row[4..8] == address.ip().octets() => {
            let state = u32::from_le_bytes(row[..4].try_into().expect("IPv4 state field"));
            let pid = u32::from_le_bytes(row[20..24].try_into().expect("IPv4 owner PID field"));
            if state == 2 && pid != 0 {
                Ok(ListenerObservation::Bound(pid))
            } else {
                Ok(ListenerObservation::Ambiguous)
            }
        }
        _ => Ok(ListenerObservation::Ambiguous),
    }
}

/// `tcpmib.h`: a DWORD count, then MIB_TCPROW_OWNER_PID or MIB_TCP6ROW_OWNER_PID
/// records. The local port occupies the first two bytes of its DWORD in
/// network byte order; ignore the upper two bytes as documented.
#[cfg(any(windows, test))]
fn listeners_on_port(
    table: &[u8],
    family: AddressFamily,
    port: u16,
) -> Result<impl Iterator<Item = &[u8]>, &'static str> {
    let (stride, port_offset) = match family {
        AddressFamily::Ipv4 => (24, 8),
        AddressFamily::Ipv6 => (56, 20),
    };
    let count = table.first_chunk::<4>().ok_or("the TCP listener table has no header")?;
    let end = (u32::from_le_bytes(*count) as usize)
        .checked_mul(stride)
        .and_then(|rows| rows.checked_add(4))
        .ok_or("the TCP listener table row count overflows")?;
    let rows = table.get(4..end).ok_or("the TCP listener table is truncated")?;
    Ok(rows.chunks_exact(stride).filter(move |row| {
        row[port_offset..port_offset + 2] == port.to_be_bytes()
    }))
}

#[cfg(windows)]
mod win32 {
    use super::{
        AddressFamily, Arguments, ExecutableObservation, ProcessIdentity, ProcessObservation,
        ProcessSnapshot,
    };
    use std::ffi::{c_void, OsString};
    use std::os::windows::ffi::OsStringExt;
    use std::path::PathBuf;

    type Handle = *mut c_void;

    const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;
    const ERROR_ACCESS_DENIED: u32 = 5;
    const ERROR_INVALID_PARAMETER: u32 = 87;

    /// Exact Win32 `FILETIME` layout (two 32-bit halves, 4-byte aligned).
    #[repr(C)]
    #[derive(Default)]
    struct FileTime {
        low: u32,
        high: u32,
    }

    impl FileTime {
        fn ticks(&self) -> u64 {
            (u64::from(self.high) << 32) | u64::from(self.low)
        }
    }

    /// Closes the process handle exactly once, including on an early return.
    struct ProcessHandle(Handle);

    impl Drop for ProcessHandle {
        fn drop(&mut self) {
            if self.0.is_null() {
                return;
            }
            // SAFETY: the handle came from OpenProcess and is owned by this
            // guard; it is closed once.
            unsafe { CloseHandle(self.0) };
        }
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn OpenProcess(desired_access: u32, inherit_handle: i32, process_id: u32) -> Handle;
        fn CloseHandle(object: Handle) -> i32;
        fn GetProcessTimes(
            process: Handle,
            creation: *mut FileTime,
            exit: *mut FileTime,
            kernel: *mut FileTime,
            user: *mut FileTime,
        ) -> i32;
        fn QueryFullProcessImageNameW(
            process: Handle,
            flags: u32,
            name: *mut u16,
            size: *mut u32,
        ) -> i32;
        fn GetLastError() -> u32;
        fn LocalFree(memory: *mut u8) -> *mut u8;
    }

    #[link(name = "ntdll")]
    extern "system" {
        fn NtQueryInformationProcess(
            process: Handle,
            class: u32,
            information: *mut c_void,
            length: u32,
            returned: *mut u32,
        ) -> i32;
    }

    #[link(name = "shell32")]
    extern "system" {
        fn CommandLineToArgvW(command_line: *const u16, argument_count: *mut i32) -> *mut *mut u16;
    }

    const PROCESS_COMMAND_LINE_INFORMATION: u32 = 60;
    const STATUS_INFO_LENGTH_MISMATCH: i32 = 0xC000_0004u32 as i32;

    /// Read the command line through the kernel's bounded query, then split it
    /// with `CommandLineToArgvW`, the parser the ownership helper also uses.
    pub(super) fn command_line(pid: u32) -> Result<Arguments, String> {
        // SAFETY: OpenProcess is read-only here and the returned handle is
        // owned by the guard; only limited query access is requested.
        let process = ProcessHandle(unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) });
        if process.0.is_null() {
            return Err("the controller process could not be opened for its command line".into());
        }
        let mut size = 0u32;
        // SAFETY: a null buffer with a valid size pointer is the documented way
        // to ask for the required length; nothing is written.
        let status = unsafe {
            NtQueryInformationProcess(
                process.0,
                PROCESS_COMMAND_LINE_INFORMATION,
                std::ptr::null_mut(),
                0,
                &mut size,
            )
        };
        if status != STATUS_INFO_LENGTH_MISMATCH || size == 0 {
            return Err("the controller command line could not be sized".into());
        }
        if size as usize > super::MAX_COMMAND_LINE_BYTES {
            return Err("the controller command line exceeds the read bound".into());
        }
        let mut buffer = vec![0u32; (size as usize).div_ceil(4)];
        // SAFETY: the buffer is DWORD-aligned and has at least `size` bytes.
        let status = unsafe {
            NtQueryInformationProcess(
                process.0,
                PROCESS_COMMAND_LINE_INFORMATION,
                buffer.as_mut_ptr().cast(),
                size,
                &mut size,
            )
        };
        if status < 0 || size as usize > buffer.len() * 4 {
            return Err(format!("the controller command line query failed with NTSTATUS {status:#010x}"));
        }
        // SAFETY: the API initialized `size` bytes of the buffer it was given.
        let bytes = unsafe {
            std::slice::from_raw_parts(buffer.as_ptr().cast::<u8>(), size as usize)
        };
        let text = super::command_line_text(bytes)?;
        split_command_line(&text)
    }

    fn split_command_line(text: &str) -> Result<Arguments, String> {
        let wide: Vec<u16> = text.encode_utf16().chain(std::iter::once(0)).collect();
        let mut count = 0i32;
        // SAFETY: the input is NUL-terminated and count is a valid out pointer.
        let argv = unsafe { CommandLineToArgvW(wide.as_ptr(), &mut count) };
        if argv.is_null() || count <= 0 {
            return Err("the controller command line could not be parsed".into());
        }
        let mut arguments = Vec::with_capacity(count as usize);
        // SAFETY: argv holds `count` valid NUL-terminated strings until LocalFree.
        unsafe {
            for index in 0..count as usize {
                let entry = *argv.add(index);
                if entry.is_null() {
                    LocalFree(argv.cast());
                    return Err("the controller command line has an empty entry".into());
                }
                let mut length = 0usize;
                while *entry.add(length) != 0 {
                    length += 1;
                }
                match String::from_utf16(std::slice::from_raw_parts(entry, length)) {
                    Ok(value) => arguments.push(value),
                    Err(_) => {
                        LocalFree(argv.cast());
                        return Err("the controller command line is not valid UTF-16".into());
                    }
                }
            }
            LocalFree(argv.cast());
        }
        Ok(Arguments::new(arguments))
    }

    pub(super) fn probe(pid: u32) -> ProcessObservation {
        // SAFETY: all pointers below are valid locals or an owned buffer, the
        // handle is guarded, and every call is a read-only process query.
        unsafe {
            let process = ProcessHandle(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid));
            if process.0.is_null() {
                return match GetLastError() {
                    ERROR_INVALID_PARAMETER => ProcessObservation::Absent,
                    ERROR_ACCESS_DENIED => ProcessObservation::Unavailable("access denied".into()),
                    code => {
                        ProcessObservation::Unavailable(format!("OpenProcess failed: Win32 error {code}"))
                    }
                };
            }

            let mut created = FileTime::default();
            let mut exited = FileTime::default();
            let mut kernel = FileTime::default();
            let mut user = FileTime::default();
            if GetProcessTimes(process.0, &mut created, &mut exited, &mut kernel, &mut user) == 0 {
                return ProcessObservation::Unavailable(format!(
                    "GetProcessTimes failed: Win32 error {}",
                    GetLastError()
                ));
            }
            let identity = ProcessIdentity::new(pid, created.ticks());

            // The exit timestamp, not GetExitCodeProcess: a process may
            // legally exit with STILL_ACTIVE (259) and still be exited.
            if exited.ticks() != 0 {
                return ProcessObservation::Exited(identity);
            }

            let mut name = vec![0u16; 32_768];
            let mut length = name.len() as u32;
            if QueryFullProcessImageNameW(process.0, 0, name.as_mut_ptr(), &mut length) == 0 {
                return ProcessObservation::Unavailable(format!(
                    "QueryFullProcessImageNameW failed: Win32 error {}",
                    GetLastError()
                ));
            }
            name.truncate(length as usize);
            let executable = PathBuf::from(OsString::from_wide(&name));
            ProcessObservation::Present(ProcessSnapshot {
                identity,
                // Resolution is a read-only filesystem query; failure stays
                // explicitly unresolved and can never become Occupied.
                executable: ExecutableObservation::resolve(&executable),
                // Reading the command line needs process-memory access this
                // module never requests.
                arguments: None,
            })
        }
    }

    #[link(name = "iphlpapi")]
    extern "system" {
        fn GetExtendedTcpTable(
            table: *mut c_void,
            size: *mut u32,
            order: i32,
            family: u32,
            class: u32,
            reserved: u32,
        ) -> u32;
    }

    /// One owner-pid listener table read for one address family.
    pub(super) fn listener_table(family: AddressFamily) -> Result<Vec<u8>, String> {
        const ERROR_INSUFFICIENT_BUFFER: u32 = 122;
        const TCP_TABLE_OWNER_PID_LISTENER: u32 = 3;
        let mut size = 0u32;
        // SAFETY: a null probe with a valid size pointer is the documented way
        // to ask for the required buffer size; nothing is written.
        let first = unsafe {
            GetExtendedTcpTable(
                std::ptr::null_mut(),
                &mut size,
                0,
                family as u32,
                TCP_TABLE_OWNER_PID_LISTENER,
                0,
            )
        };
        if first != ERROR_INSUFFICIENT_BUFFER {
            return Err(format!("GetExtendedTcpTable sizing returned Win32 error {first}"));
        }
        if size < 4 || size as usize > 8 * 1024 * 1024 {
            return Err("the TCP listener table size is not plausible".into());
        }
        // The API writes DWORD fields, so use DWORD-aligned storage.
        let mut table = vec![0u32; (size as usize).div_ceil(4)];
        let capacity = size;
        // SAFETY: the aligned buffer has at least `size` initialized bytes.
        let result = unsafe {
            GetExtendedTcpTable(
                table.as_mut_ptr().cast(),
                &mut size,
                0,
                family as u32,
                TCP_TABLE_OWNER_PID_LISTENER,
                0,
            )
        };
        if result != 0 {
            return Err(format!("GetExtendedTcpTable returned Win32 error {result}"));
        }
        if size > capacity {
            return Err("the TCP listener table exceeded the supplied buffer".into());
        }
        // SAFETY: `size` stays within the initialized storage just read by Windows.
        let bytes = unsafe { std::slice::from_raw_parts(table.as_ptr().cast::<u8>(), size as usize) };
        Ok(bytes.to_vec())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const PID: u32 = 4321;
    const CREATED: u64 = 133_700_000_000_000_000;
    const CONFIG: &str = r"D:\Codex\strata\models.json";

    fn executable() -> FinalPath {
        FinalPath::resolve(&std::env::current_exe().expect("test executable path"))
            .expect("the running test executable resolves")
    }

    fn other_executable() -> FinalPath {
        FinalPath::resolve(&std::env::temp_dir()).expect("the temp directory resolves")
    }

    fn ownership_config() -> OwnedConfig {
        OwnedConfig::new(ConfigFlag::Catalog, CONFIG)
    }

    fn receipt() -> OwnershipReceipt {
        OwnershipReceipt::new(
            ProcessIdentity::new(PID, CREATED),
            executable(),
            ownership_config(),
        )
    }

    fn arguments(values: &[&str]) -> Arguments {
        Arguments::new(values.iter().map(|value| value.to_string()).collect())
    }

    fn snapshot(executable: ExecutableObservation, argv: &[&str]) -> ProcessObservation {
        ProcessObservation::Present(ProcessSnapshot {
            identity: ProcessIdentity::new(PID, CREATED),
            executable,
            arguments: Some(arguments(argv)),
        })
    }

    fn resolved() -> ExecutableObservation {
        ExecutableObservation::Final(executable())
    }

    fn catalog_argv() -> Vec<&'static str> {
        vec!["python.exe", "-B", "start_runtime.py", "--catalog", CONFIG]
    }

    #[test]
    fn occupied_requires_every_recorded_field() {
        assert_eq!(
            receipt().classify(&snapshot(resolved(), &catalog_argv())),
            Ownership::Occupied
        );

        let config_receipt = OwnershipReceipt::new(
            ProcessIdentity::new(PID, CREATED),
            executable(),
            OwnedConfig::new(ConfigFlag::Config, CONFIG),
        );
        let config_argv = ["python.exe", "-B", "model_controller.py", "--config", CONFIG];
        assert_eq!(
            config_receipt.classify(&snapshot(resolved(), &config_argv)),
            Ownership::Occupied
        );
    }

    #[test]
    fn pid_reuse_is_never_occupied() {
        let mut identity = ProcessIdentity::new(PID, CREATED);
        identity.created_100ns += 1;
        let observed = ProcessObservation::Present(ProcessSnapshot {
            identity,
            executable: resolved(),
            arguments: Some(arguments(&catalog_argv())),
        });
        let ownership = receipt().classify(&observed);
        assert_eq!(ownership, Ownership::Reused);
        assert!(ownership.proves_process_retired());
        assert!(!ownership.proves_memory_release());

        assert_eq!(
            receipt().classify(&ProcessObservation::Exited(identity)),
            Ownership::Reused
        );
    }

    #[test]
    fn absent_or_exited_is_process_retirement_only() {
        for observation in [
            ProcessObservation::Absent,
            ProcessObservation::Exited(receipt().identity),
        ] {
            let ownership = receipt().classify(&observation);
            assert_eq!(ownership, Ownership::Retired);
            assert!(ownership.proves_process_retired());
            assert!(!ownership.proves_memory_release());
        }
        assert!(!Ownership::Occupied.proves_process_retired());
        assert!(!Ownership::Unknown(UnknownReason::IncompleteReceipt).proves_process_retired());
    }

    #[test]
    fn unavailable_observation_is_unknown_not_retired() {
        assert_eq!(
            receipt().classify(&ProcessObservation::Unavailable("access denied".into())),
            Ownership::Unknown(UnknownReason::ObservationUnavailable("access denied".into()))
        );
    }

    #[test]
    fn a_live_process_without_a_command_line_is_unknown() {
        let observed = ProcessObservation::Present(ProcessSnapshot {
            identity: ProcessIdentity::new(PID, CREATED),
            executable: resolved(),
            arguments: None,
        });
        assert_eq!(
            receipt().classify(&observed),
            Ownership::Unknown(UnknownReason::CommandLineUnavailable)
        );
    }

    #[test]
    fn token_under_an_unrelated_flag_or_no_flag_is_not_ownership() {
        for argv in [
            vec!["python.exe", "--model", CONFIG],
            vec!["python.exe", CONFIG],
            vec!["python.exe", "prefix", CONFIG],
        ] {
            assert_eq!(
                receipt().classify(&snapshot(resolved(), &argv)),
                Ownership::Unknown(UnknownReason::ConfigNotProven),
                "argv {argv:?} must not satisfy ownership"
            );
        }
    }

    #[test]
    fn a_foreign_supported_flag_is_rejected_even_with_the_same_path() {
        let argv = ["python.exe", "--config", CONFIG];
        assert_eq!(
            receipt().classify(&snapshot(resolved(), &argv)),
            Ownership::Unknown(UnknownReason::ConfigNotProven)
        );

        let catalog_only = OwnershipReceipt::new(
            ProcessIdentity::new(PID, CREATED),
            executable(),
            OwnedConfig::new(ConfigFlag::Config, CONFIG),
        );
        let argv = ["python.exe", "--catalog", CONFIG];
        assert_eq!(
            catalog_only.classify(&snapshot(resolved(), &argv)),
            Ownership::Unknown(UnknownReason::ConfigNotProven)
        );
    }

    #[test]
    fn duplicate_other_and_inline_config_bindings_are_rejected() {
        let cases: Vec<Vec<&str>> = vec![
            vec!["--catalog", CONFIG, "--catalog", CONFIG],
            vec!["--catalog", CONFIG, "--config", CONFIG],
            vec!["--catalog", CONFIG, CONFIG],
            vec!["--catalog", CONFIG, "--catalog", r"D:\Codex\strata\other.json"],
            vec!["--catalog=D:\\Codex\\strata\\models.json"],
            vec!["--catalog", CONFIG, "--", CONFIG],
            vec!["--catalog", CONFIG, r"--model=D:\Codex\strata\models.json.backup"],
        ];
        for argv in cases {
            assert_eq!(
                receipt().classify(&snapshot(resolved(), &argv)),
                Ownership::Unknown(UnknownReason::ConfigNotProven),
                "argv {argv:?} must not satisfy ownership"
            );
        }
    }

    #[test]
    fn a_flag_without_its_exact_value_is_rejected() {
        for argv in [
            vec!["--catalog"],
            vec!["--catalog", r"D:\Codex\strata\models.json.bak"],
            vec!["--catalog", r"D:\Codex\strata\model"],
        ] {
            assert_eq!(
                receipt().classify(&snapshot(resolved(), &argv)),
                Ownership::Unknown(UnknownReason::ConfigNotProven)
            );
        }
    }

    #[test]
    fn same_file_name_at_another_path_is_not_occupied() {
        let observed = snapshot(
            ExecutableObservation::Final(other_executable()),
            &catalog_argv(),
        );
        assert_eq!(
            receipt().classify(&observed),
            Ownership::Unknown(UnknownReason::ExecutableUnverified)
        );
    }

    #[test]
    fn unresolved_executable_is_unknown_never_known() {
        let missing = std::env::current_exe()
            .expect("test executable path")
            .join("not-a-directory");
        let observed = snapshot(ExecutableObservation::resolve(&missing), &catalog_argv());
        assert!(matches!(
            observed,
            ProcessObservation::Present(ProcessSnapshot {
                executable: ExecutableObservation::Unresolved(_),
                ..
            })
        ));
        assert_eq!(
            receipt().classify(&observed),
            Ownership::Unknown(UnknownReason::ExecutableUnverified)
        );
    }

    #[test]
    fn final_path_resolution_is_the_only_constructor_and_failure_is_explicit() {
        let executable = std::env::current_exe().expect("test executable path");
        let first = FinalPath::resolve(&executable).expect("the running test executable resolves");
        let second = FinalPath::resolve(&executable).expect("resolves again");
        assert_eq!(first, second);
        assert!(first.same_file(&second));

        // The parent is a file, so this child cannot resolve.
        let impossible = executable.join("not-a-directory");
        assert_eq!(FinalPath::resolve(&impossible), None);
        assert_eq!(
            ExecutableObservation::resolve(&impossible),
            ExecutableObservation::Unresolved(impossible)
        );
    }

    #[test]
    fn a_snapshot_for_another_pid_is_inconsistent() {
        let observed = ProcessObservation::Present(ProcessSnapshot {
            identity: ProcessIdentity::new(PID + 1, CREATED),
            executable: resolved(),
            arguments: Some(arguments(&catalog_argv())),
        });
        assert_eq!(
            receipt().classify(&observed),
            Ownership::Unknown(UnknownReason::InconsistentSnapshot)
        );
    }

    #[test]
    fn an_incomplete_receipt_never_matches() {
        let observed = snapshot(resolved(), &catalog_argv());
        for incomplete in [
            OwnershipReceipt::new(
                ProcessIdentity::new(0, CREATED),
                executable(),
                ownership_config(),
            ),
            OwnershipReceipt::new(
                ProcessIdentity::new(PID, CREATED),
                executable(),
                OwnedConfig::new(ConfigFlag::Catalog, ""),
            ),
        ] {
            assert_eq!(
                incomplete.classify(&observed),
                Ownership::Unknown(UnknownReason::IncompleteReceipt)
            );
        }
    }

    #[test]
    fn verbatim_unc_and_separator_paths_are_normalized() {
        assert_eq!(
            normalize_windows_path(Path::new(r"\\?\UNC\server\share\python.exe")),
            Some(r"\\server\share\python.exe".into())
        );
        assert_eq!(
            normalize_windows_path(Path::new(r"C:\Codex\strata\")),
            Some(r"C:\Codex\strata".into())
        );
        assert!(normalize_windows_path(Path::new(r"C:\Codex\strata"))
            .expect("unicode")
            .eq_ignore_ascii_case(
                &normalize_windows_path(Path::new(r"c:/codex/strata")).expect("unicode")
            ));
    }

    #[test]
    fn dot_dot_is_never_collapsed_lexically() {
        // With a junction, `a\..` resolves through the junction target, not
        // back to the parent of `a`.
        assert_ne!(
            normalize_windows_path(Path::new(r"C:\a\..\python.exe")),
            normalize_windows_path(Path::new(r"C:\python.exe"))
        );
    }

    #[cfg(windows)]
    #[test]
    fn a_non_unicode_path_cannot_be_compared() {
        use std::ffi::OsString;
        use std::os::windows::ffi::OsStringExt;

        // A lone surrogate is representable in a Windows OsString but is not
        // valid UTF-8, so no safe case-insensitive comparison is possible.
        let invalid = PathBuf::from(OsString::from_wide(&[0xD800]));
        assert_eq!(normalize_windows_path(&invalid), None);
    }

    #[test]
    fn argument_debug_output_is_redacted() {
        let debug = format!("{:?}", arguments(&["--config", "secret-value"]));
        assert_eq!(debug, "Arguments(<2 redacted>)");
        assert!(!debug.contains("secret-value"));
    }

    fn v4_row(addr: [u8; 4], port: u16, pid: u32) -> [u8; 24] {
        let mut row = [0; 24];
        row[..4].copy_from_slice(&2u32.to_le_bytes()); // state: listening
        row[4..8].copy_from_slice(&addr);
        row[8..10].copy_from_slice(&port.to_be_bytes());
        row[20..24].copy_from_slice(&pid.to_le_bytes());
        row
    }

    fn v6_row(port: u16) -> [u8; 56] {
        let mut row = [0; 56];
        row[20..22].copy_from_slice(&port.to_be_bytes());
        row[48..52].copy_from_slice(&2u32.to_le_bytes());
        row[52..56].copy_from_slice(&333u32.to_le_bytes());
        row
    }

    fn tcp_table<const N: usize>(rows: &[[u8; N]]) -> Vec<u8> {
        let mut bytes = (rows.len() as u32).to_le_bytes().to_vec();
        for row in rows {
            bytes.extend_from_slice(row);
        }
        bytes
    }

    #[test]
    fn listener_owner_needs_the_exact_address_and_a_single_binding() {
        let ip = [192, 0, 2, 4];
        let target = SocketAddrV4::new(ip.into(), 8082);
        let owned = v4_row(ip, 8082, 111);
        let unrelated = v4_row(ip, 9999, 222);
        let empty = 0u32.to_le_bytes();
        assert_eq!(
            classify_listener(target, &tcp_table(&[unrelated, owned]), &empty).unwrap(),
            ListenerObservation::Bound(111)
        );
        assert_eq!(
            classify_listener(target, &tcp_table(&[unrelated]), &empty).unwrap(),
            ListenerObservation::Absent
        );

        for rows in [
            vec![v4_row([127, 0, 0, 1], 8082, 111)],
            vec![v4_row([0; 4], 8082, 111)],
            vec![v4_row(ip, 8082, 0)],
            vec![owned, v4_row(ip, 8082, 222)],
        ] {
            assert_eq!(
                classify_listener(target, &tcp_table(&rows), &empty).unwrap(),
                ListenerObservation::Ambiguous
            );
        }
        let v6 = tcp_table(&[v6_row(9999), v6_row(8082)]);
        assert_eq!(
            classify_listener(target, &tcp_table(&[owned]), &v6).unwrap(),
            ListenerObservation::Ambiguous
        );
    }

    #[test]
    fn an_incomplete_listener_table_is_not_proof_of_a_binding_or_absence() {
        let target = SocketAddrV4::new([192, 0, 2, 4].into(), 8082);
        let empty = 0u32.to_le_bytes();
        let truncated = 1u32.to_le_bytes();
        assert!(classify_listener(target, &[], &empty).is_err());
        assert!(classify_listener(target, &truncated, &empty).is_err());
        assert!(classify_listener(target, &empty, &truncated).is_err());
    }

    fn controller_image() -> FinalPath {
        FinalPath::resolve(&std::env::current_exe().expect("test executable"))
            .expect("the test executable resolves")
    }

    fn controller_script() -> FinalPath {
        FinalPath::resolve(&Path::new(env!("CARGO_MANIFEST_DIR")).join("Cargo.toml"))
            .expect("the fixture script resolves")
    }

    const CATALOG: &str = r"D:\Codex\strata\models.json";

    fn launch_tokens() -> (String, String) {
        (
            controller_image().as_path().to_string_lossy().into_owned(),
            controller_script().as_path().to_string_lossy().into_owned(),
        )
    }

    fn launch(extra: &[&str]) -> Arguments {
        let (image, script) = launch_tokens();
        let mut tokens =
            vec![image, "-B".into(), "-u".into(), script, "--catalog".into(), CATALOG.into()];
        tokens.extend(extra.iter().map(|token| token.to_string()));
        Arguments::new(tokens)
    }

    #[test]
    fn the_controller_launch_shape_is_exact() {
        let (image, script) = launch_tokens();
        let check = |arguments: &Arguments, phase: LaunchPhase| {
            controller_command(arguments, &controller_image(), &controller_script(), CATALOG, phase)
        };
        assert!(check(&launch(&[]), LaunchPhase::ConfirmedOwner).is_ok());
        assert!(check(&launch(&[]), LaunchPhase::Replacement).is_ok());
        // The old controller may carry the launcher's trailing initial-model
        // pair before Stop; the post-Serve replacement never may.
        assert!(check(&launch(&["--initial-model", "model-a"]), LaunchPhase::ConfirmedOwner).is_ok());
        assert!(check(&launch(&["--initial-model", "model-a"]), LaunchPhase::Replacement).is_err());
        let tokens = |values: &[&str]| Arguments::new(values.iter().map(|value| value.to_string()).collect());
        let cases: Vec<(&str, Arguments)> = vec![
            ("short", tokens(&["python.exe"])),
            ("wrong image", tokens(&[&script, "-B", "-u", &script, "--catalog", CATALOG])),
            ("missing -B", tokens(&[&image, "-u", &script, "--initial-model", "m", "--catalog", CATALOG])),
            ("missing -u", tokens(&[&image, "-B", &script, "--initial-model", "m", "--catalog", CATALOG])),
            ("wrong script", tokens(&[&image, "-B", "-u", &image, "--catalog", CATALOG])),
            ("wrong catalog", tokens(&[&image, "-B", "-u", &script, "--catalog", r"D:\Codex\strata\other.json"])),
            ("duplicate catalog", tokens(&[&image, "-B", "-u", &script, "--catalog", CATALOG, "--catalog", CATALOG])),
            ("config flag", tokens(&[&image, "-B", "-u", &script, "--config", CATALOG])),
            ("inline catalog", tokens(&[&image, "-B", "-u", &script, &format!("--catalog={CATALOG}")])),
            ("unexpected flag", tokens(&[&image, "-B", "-u", &script, "--catalog", CATALOG, "--other", "value"])),
            ("initial model before catalog", tokens(&[&image, "-B", "-u", &script, "--initial-model", "m", "--catalog", CATALOG])),
            ("empty initial model", launch(&["--initial-model", ""])),
            ("flag as initial model", launch(&["--initial-model", "--catalog"])),
        ];
        for (label, arguments) in cases {
            for phase in [LaunchPhase::ConfirmedOwner, LaunchPhase::Replacement] {
                assert!(check(&arguments, phase).is_err(), "{label} must be refused ({phase:?})");
            }
        }
    }

    fn command_line_response(text: &str) -> Vec<u8> {
        let units: Vec<u16> = text.encode_utf16().collect();
        let length = (units.len() * 2) as u16;
        let pointer_size = std::mem::size_of::<usize>();
        let pointer_offset: usize = if pointer_size == 8 { 8 } else { 4 };
        let header = pointer_offset + pointer_size;
        let mut bytes = vec![0u8; header + units.len() * 2];
        bytes[0..2].copy_from_slice(&length.to_ne_bytes());
        bytes[2..4].copy_from_slice(&length.to_ne_bytes());
        let pointer = bytes.as_ptr() as usize + header;
        bytes[pointer_offset..header].copy_from_slice(&pointer.to_ne_bytes());
        for (index, unit) in units.iter().enumerate() {
            bytes[header + index * 2..header + index * 2 + 2]
                .copy_from_slice(&unit.to_ne_bytes());
        }
        bytes
    }

    #[test]
    fn a_command_line_response_needs_a_complete_bounded_string() {
        let text = "python.exe -B -u script.py --catalog catalog.json";
        assert_eq!(command_line_text(&command_line_response(text)).unwrap(), text);
        let pointer_offset: usize = if std::mem::size_of::<usize>() == 8 { 8 } else { 4 };
        let header = pointer_offset + std::mem::size_of::<usize>();
        let mut empty = command_line_response("x");
        empty[0..2].copy_from_slice(&0u16.to_ne_bytes());
        assert!(command_line_text(&empty).is_err());
        let mut odd = command_line_response("x");
        odd[0..2].copy_from_slice(&1u16.to_ne_bytes());
        assert!(command_line_text(&odd).is_err());
        let mut outside = command_line_response("x");
        outside[pointer_offset..header].copy_from_slice(&usize::MAX.to_ne_bytes());
        assert!(command_line_text(&outside).is_err());
        assert!(command_line_text(&[]).is_err());
        let mut invalid = command_line_response("ab");
        invalid[header..header + 2].copy_from_slice(&0xD800u16.to_ne_bytes());
        assert!(command_line_text(&invalid).is_err());
    }
}
