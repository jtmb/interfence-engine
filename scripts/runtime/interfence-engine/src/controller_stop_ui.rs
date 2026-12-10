//! Owner-confirmed Stop and unloaded Restart for the shared controller.
//!
//! This is the app-side integration of the reviewed
//! [`ControllerStop`](crate::controller_engine::ControllerStop) adapter. Stop
//! has no follow-up action. Separately confirmed Restart can use the existing
//! unloaded Serve path once, after exact retirement.
//!
//! The Engines Stop control is enabled only while all of these hold together:
//!
//! - the authenticated controller status is exactly the shared controller
//!   (`service: "strata"`, `controller: 1`) and explicitly declares
//!   `strict_retirement: 1`;
//! - that status explicitly reports no transition, no retirement in progress
//!   and zero in-flight or queued work (a missing field is unknown, not idle);
//! - the installed Stop helper is byte-identical to the reviewed source,
//!   checked by [`ControllerStop::validate`] without running anything;
//! - the fixed ownership receipt (`<root>/runtime/owner.json`) is a strict,
//!   closed document that names this installation's exact controller process,
//!   canonical Python image and canonical configuration.
//!
//! Anything else is shown as unavailable or conditional. The app never claims
//! that the current installation supports Stop, and it never mutates the
//! controller through a weaker route. The confirmation dialog is bound to the
//! immutable receipt identity; the worker below re-reads the status document
//! and the receipt and refuses on any difference before the reviewed helper can
//! be invoked. After the helper runs, a fresh observation of the controller
//! endpoint, the private backend port 19082 and the recorded process decides
//! what is reported. Memory release is never claimed: it needs its own
//! measurement.
//! Restart uses the Windows listener table, the live process command line and
//! process creation time to tie the owner receipt to the exact 8082 address on
//! both sides of a fresh authenticated status read. It also requires 19082 and
//! 8083 to refuse after Serve. Only the original unloaded controller may have
//! a trailing `--initial-model` selection; the replacement must match the
//! plain unloaded launch. These are separate readings; they cannot reserve
//! ports, rule out changes between readings, or attribute a concurrent launch
//! to this app.
//!
//! Residual limits, recorded instead of hidden:
//!
//! - The receipt is read from its fixed owned path; a concurrent writer can
//!   change it between the confirmation and the worker's fresh read. The
//!   worker compares the fresh value to the confirmed one and refuses on a
//!   change, and the helper independently verifies the live process.
//! - The recorded process start time comes from the receipt (WMI microsecond
//!   precision). The post-run check therefore allows the documented
//!   sub-millisecond gap the helper also allows; anything further apart is a
//!   reused pid and proves the recorded process is gone.
//! - The live command line is the OS command line split with
//!   `CommandLineToArgvW`, not the process's own parsed vector. The owned launch
//!   is simple enough that they agree; an unusual quoting form is refused
//!   rather than guessed.
//! - The controller source manifest's SHA-256 digests are not recomputed here.
//!   The reviewed Serve helper verifies them before starting the controller;
//!   this app binds the observed argv to the manifest's declared script path.
//! - Endpoint absence and process exit do not prove that Windows released RAM,
//!   VRAM or committed pages. [`MemoryState::Unproven`] is the only honest
//!   default.

use super::*;
use crate::controller_engine::{
    ConfigFlag, ControllerStop, EndpointState, MemoryState, ProcessState, RetirementObservation,
    StopContract, StopOutcome, StopRunner,
};
use crate::engine_ownership::{
    controller_command, Arguments, FinalPath, LaunchPhase, ListenerObservation, OwnedConfig,
    Ownership, OwnershipReceipt, ProcessIdentity, ProcessObservation, ProcessSnapshot,
};
use std::cell::RefCell;
use std::io::Read;
use std::path::{Component, Path, PathBuf};

/// The documented WMI-to-FILETIME precision gap the helper itself allows.
const START_TOLERANCE_TICKS: u64 = 10_000;

/// The fixed ownership receipt, relative to the trusted installation root.
const RECEIPT_COMPONENTS: [&str; 2] = ["runtime", "owner.json"];

/// The fixed deployed controller source manifest.
const SOURCE_MANIFEST_COMPONENTS: [&str; 2] = ["runtime", "controller-source.json"];
const SOURCE_MANIFEST_OWNER: &str = "CyberTiel managed OpenCode integration";

/// Upper bound on the receipt read. The real receipt is a few hundred bytes.
const MAX_RECEIPT_BYTES: u64 = 64 * 1024;

/// The exact closed field set the launched controller writes.
const RECEIPT_FIELDS: [&str; 7] =
    ["pid", "startUtc", "catalog", "config", "version", "consumer", "endCondition"];

/// A second of 10,000,000 FILETIME ticks, and the day offset between the
/// FILETIME epoch (1601-01-01) and the Unix epoch used by the civil-date
/// arithmetic.
const TICKS_PER_SECOND: i128 = 10_000_000;
const SECONDS_PER_DAY: i128 = 86_400;
const DAYS_1601_TO_1970: i128 = 134_774;

/// The exact controller process identity the owner confirmed.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct Identity {
    pub(super) pid: u32,
    pub(super) start_utc: String,
    /// The receipt start time as FILETIME ticks (100 ns since 1601-01-01 UTC).
    pub(super) created_100ns: u64,
    /// OS-resolved controller Python image.
    pub(super) executable: PathBuf,
    pub(super) config_flag: ConfigFlag,
    /// The OS-resolved value bound by `config_flag`. For the installed
    /// launcher this is the controller catalog (`models.json`), not the
    /// backend `config` file the receipt also records.
    pub(super) config: PathBuf,
}

impl Identity {
    /// Display lines that name exactly what was confirmed. They carry no
    /// command line, environment or receipt dump.
    pub(super) fn lines(&self) -> Vec<String> {
        vec![
            format!("Process ID: {}", self.pid),
            format!("Process start: {}", self.start_utc),
            format!("Python image: {}", self.executable.display()),
            format!("Controller config: {} {}", self.config_flag.argument(), self.config.display()),
        ]
    }

    /// The catalog path as the launcher bound it: the OS-resolved path without
    /// the verbatim prefix. Exact argv comparison never guesses another form.
    pub(super) fn config_token(&self) -> Option<String> {
        let text = self.config.to_str()?;
        if let Some(rest) = text.strip_prefix(r"\\?\UNC\") {
            Some(format!(r"\\{rest}"))
        } else {
            Some(text.strip_prefix(r"\\?\").unwrap_or(text).to_string())
        }
    }
}

/// The exact controller state the confirmation was made under. A later status
/// that differs in any of these fields refuses the stop.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct StatusWitness {
    loaded: bool,
    loaded_model: Option<String>,
    retiring: bool,
    in_flight: u64,
}

impl StatusWitness {
    pub(super) fn summary(&self) -> String {
        let model = match (&self.loaded_model, self.loaded) {
            (Some(model), _) => format!("{model} loaded"),
            (None, true) => "load state reported without a model name".to_string(),
            (None, false) => "no model loaded".to_string(),
        };
        format!(
            "{model}, {} in-flight or queued, {}",
            self.in_flight,
            if self.retiring { "retirement in progress" } else { "not retiring" }
        )
    }
}

/// The one action a confirmation authorizes. Stop and Restart are separate,
/// immutable confirmations: a Stop never chains into a Restart.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum ConfirmedAction {
    Stop,
    Restart,
}

/// One explicit, immutable confirmation: the receipt identity plus the
/// controller state it was shown under and the single action it authorizes.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct Confirmation {
    pub(super) identity: Identity,
    pub(super) witness: StatusWitness,
    pub(super) action: ConfirmedAction,
}

/// What the Engines Stop control may say right now.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) enum Availability {
    Ready(Confirmation),
    /// The capability cannot be established (helper or receipt not verified).
    Conditional(String),
    /// The controller status does not permit a stop.
    Unavailable(String),
}

enum CheckSource {
    /// The real installation: the fixed helper and the fixed receipt.
    Installed,
    /// A test fixture. No disk, process, socket or API is touched.
    Injected {
        helper: Result<(), String>,
        receipt: Result<Identity, String>,
        ownership: Result<(), String>,
    },
}

/// Stop state owned by the app. It holds no process handle and no credential.
pub(super) struct State {
    source: CheckSource,
    /// The identity the owner is being asked to confirm, if the dialog is open.
    pub(super) confirm: Option<Confirmation>,
}

impl Default for State {
    fn default() -> Self {
        Self { source: CheckSource::Installed, confirm: None }
    }
}

impl State {
    #[cfg(test)]
    pub(super) fn injected(
        helper: Result<(), String>,
        receipt: Result<Identity, String>,
    ) -> Self {
        Self {
            source: CheckSource::Injected { helper, receipt, ownership: Ok(()) },
            confirm: None,
        }
    }

    /// The capability for the current status.
    ///
    /// The helper and receipt are checked on every call, never remembered: a
    /// file that changes between frames cannot keep an old "ready" answer. The
    /// reviewed adapter validates the helper again immediately before it
    /// builds any command, and the worker compares a fresh receipt to the
    /// confirmed identity, so a race can only refuse, never mutate.
    pub(super) fn availability(&mut self, status: &Value, online: bool) -> Availability {
        let witness = match status_witness(status, online) {
            Ok(witness) => witness,
            Err(reason) => return Availability::Unavailable(reason),
        };
        let (helper, receipt) = match &self.source {
            CheckSource::Installed => installed_check(Path::new(ROOT)),
            CheckSource::Injected { helper, receipt, .. } => (helper.clone(), receipt.clone()),
        };
        match (helper, receipt) {
            (Err(reason), _) => Availability::Conditional(format!(
                "Conditional: the installed Stop helper could not be verified ({reason}). The app will not stop the controller until it matches the reviewed source."
            )),
            (_, Err(reason)) => Availability::Conditional(format!(
                "Conditional: the controller ownership receipt could not be validated ({reason}). The app will not stop the controller without it."
            )),
            (Ok(()), Ok(identity)) => Availability::Ready(Confirmation {
                identity,
                witness,
                action: ConfirmedAction::Stop,
            }),
        }
    }

    /// Derive the Restart capability from the same verified Stop capability.
    ///
    /// Restart is offered only for an already unloaded controller whose exact
    /// live process and 8082 listener ownership can be positively observed
    /// *before* anything destructive runs. A loaded controller is stopped, never
    /// restarted. If the Windows ownership observation is unavailable or
    /// ambiguous, the control stays unavailable instead of stopping first and
    /// failing afterwards.
    pub(super) fn restart_availability(&self, stop: &Availability) -> Availability {
        match stop {
            Availability::Ready(confirmation) if !confirmation.witness.loaded => {
                match self.ownership_preflight(&confirmation.identity) {
                    Ok(()) => Availability::Ready(Confirmation {
                        identity: confirmation.identity.clone(),
                        witness: confirmation.witness.clone(),
                        action: ConfirmedAction::Restart,
                    }),
                    Err(reason) => {
                        Availability::Unavailable(format!("Restart is unavailable: {reason}"))
                    }
                }
            }
            Availability::Ready(_) => Availability::Unavailable(
                "The controller has a model loaded. Restart is only offered for an already unloaded controller; nothing is unloaded automatically."
                    .into(),
            ),
            Availability::Conditional(reason) => Availability::Conditional(reason.clone()),
            Availability::Unavailable(reason) => Availability::Unavailable(reason.clone()),
        }
    }

    /// Prove, read-only, that the exact recorded process owns the 8082
    /// listener right now. This is the mechanism check that must pass before a
    /// Restart is offered; the post-start proof repeats it.
    fn ownership_preflight(&self, identity: &Identity) -> Result<(), String> {
        match &self.source {
            CheckSource::Injected { ownership, .. } => ownership.clone(),
            CheckSource::Installed => {
                let before = engine_ownership::probe_process(identity.pid);
                let arguments = engine_ownership::probe_arguments(identity.pid);
                let after = engine_ownership::probe_process(identity.pid);
                let script = trusted_controller_script(Path::new(ROOT))?;
                verified_owner(
                    identity,
                    engine_ownership::probe_listener(controller_address()),
                    before,
                    after,
                    arguments,
                    script,
                    LaunchPhase::ConfirmedOwner,
                )
                .map(|_| ())
            }
        }
    }
}

/// The non-executing helper check plus the strict receipt read.
fn installed_check(root: &Path) -> (Result<(), String>, Result<Identity, String>) {
    let helper = ControllerStop::new(root).validate().map_err(|refusal| refusal.reason().to_string());
    let receipt = read_owner_receipt(root);
    (helper, receipt)
}

/// Derive the exact controller state, or say why it is not usable.
///
/// `online` is the app's freshness-and-identity check for the authenticated
/// status document. A missing field is an unknown state, never a default.
pub(super) fn status_witness(status: &Value, online: bool) -> Result<StatusWitness, String> {
    if !online {
        return Err("The controller status is not current. Refresh before stopping.".into());
    }
    if status["service"].as_str() != Some("strata") || status["controller"].as_u64() != Some(1) {
        return Err("The status is not the authenticated shared controller.".into());
    }
    let declared = matches!(
        status.get("strict_retirement"),
        Some(Value::Number(number)) if number.as_u64() == Some(1)
    );
    if !declared {
        return Err("The controller has not declared strict retirement support (strict_retirement: 1). A legacy stop is never used.".into());
    }
    let loaded = status
        .get("loaded")
        .and_then(Value::as_bool)
        .ok_or("The controller status has no explicit loaded flag.")?;
    let loaded_model = match status.get("loaded_model") {
        Some(Value::Null) => None,
        Some(Value::String(model)) if !model.is_empty() => Some(model.clone()),
        _ => return Err("The controller status has no explicit loaded model.".into()),
    };
    if loaded != loaded_model.is_some() {
        return Err("The controller loaded state and model name disagree.".into());
    }
    match status.get("transition") {
        Some(Value::Null) => {}
        Some(Value::String(name)) => {
            return Err(format!("The controller is transitioning ({name}). Stop waits for idle."))
        }
        _ => return Err("The controller transition state is unknown.".into()),
    }
    let retiring = status
        .get("retiring")
        .and_then(Value::as_bool)
        .ok_or("The controller status has no explicit retiring flag.")?;
    if retiring {
        return Err("The controller is already retiring. Stop waits for it to finish.".into());
    }
    let in_flight = status
        .pointer("/activity/in_flight")
        .and_then(Value::as_u64)
        .ok_or("The controller activity is unknown.")?;
    if in_flight != 0 {
        return Err(format!(
            "The controller has {in_flight} in-flight or queued request(s). Stop waits for idle."
        ));
    }
    Ok(StatusWitness { loaded, loaded_model, retiring, in_flight })
}

/// Read the fixed owned receipt with a strict, closed schema.
///
/// Only the documented fields are accepted, every path must be absolute and
/// canonicalize to this installation, and the Python image comes from the
/// receipt's own declared version. Nothing from the file is echoed in errors.
pub(super) fn read_owner_receipt(root: &Path) -> Result<Identity, String> {
    let canonical_root = real_directory(root)?;
    let mut receipt_file = root.to_path_buf();
    for component in RECEIPT_COMPONENTS {
        receipt_file.push(component);
    }
    let bytes = read_bounded(&receipt_file, MAX_RECEIPT_BYTES, "ownership receipt")?;
    let bytes = bytes.strip_prefix(&[0xEF, 0xBB, 0xBF]).unwrap_or(&bytes);
    let text = std::str::from_utf8(bytes)
        .map_err(|_| "The ownership receipt is not valid UTF-8.".to_string())?;
    let document: Value = serde_json::from_str(text)
        .map_err(|_| "The ownership receipt is not valid JSON.".to_string())?;
    let object = document
        .as_object()
        .ok_or("The ownership receipt is not a JSON object.".to_string())?;
    if object.len() != RECEIPT_FIELDS.len() {
        return Err("The ownership receipt does not have exactly the documented fields.".into());
    }
    for field in RECEIPT_FIELDS {
        if !object.contains_key(field) {
            return Err(format!("The ownership receipt is missing {field}."));
        }
    }
    let pid = object["pid"]
        .as_u64()
        .filter(|pid| *pid > 0 && *pid <= i32::MAX as u64)
        .ok_or("The ownership receipt PID is not a positive process id.")? as u32;
    let start_utc = object["startUtc"]
        .as_str()
        .ok_or("The ownership receipt start time is not a string.")?;
    let created_100ns = receipt_ticks(start_utc)?;
    let catalog = receipt_path(&object["catalog"], "catalog")?;
    let config = receipt_path(&object["config"], "config")?;
    let version = object["version"]
        .as_str()
        .filter(|version| dotted_version(version))
        .ok_or("The ownership receipt version is not a dotted numeric version.")?;
    for field in ["consumer", "endCondition"] {
        object[field]
            .as_str()
            .filter(|value| !value.is_empty() && value.len() <= 1024)
            .ok_or_else(|| format!("The ownership receipt {field} is not a bounded non-empty string."))?;
    }
    let installed_catalog =
        resolve_expected(&canonical_root.join("models.json"), &canonical_root, "controller catalog")?;
    let installed_config = resolve_expected(
        &canonical_root.join("strata-coder-uncensored-latest.json"),
        &canonical_root,
        "controller configuration",
    )?;
    let catalog = resolve_expected(&catalog, &canonical_root, "receipt catalog")?;
    if !catalog.same_file(&installed_catalog) {
        return Err("The ownership receipt catalog is not the installed controller catalog.".into());
    }
    let config = resolve_expected(&config, &canonical_root, "receipt configuration")?;
    if !config.same_file(&installed_config) {
        return Err(
            "The ownership receipt config is not the installed controller configuration.".into(),
        );
    }
    let python = canonical_root
        .join(format!("candidate-{version}"))
        .join("control")
        .join("python")
        .join("python.exe");
    let executable = resolve_expected(&python, &canonical_root, "controller Python image")?;
    // The installed launcher starts the controller as
    // `python.exe -B start_runtime.py`, and `start_runtime.py` binds
    // `--catalog <root>/models.json`; the launcher's owner receipt records that
    // as `catalog`, while `config` is the backend configuration the controller
    // reads later. The contract therefore binds `catalog` with
    // `ConfigFlag::Catalog`; a controller started with `--config` is refused by
    // the helper's exact argument-binding check.
    Ok(Identity {
        pid,
        start_utc: start_utc.to_string(),
        created_100ns,
        executable: executable.as_path().to_path_buf(),
        config_flag: ConfigFlag::Catalog,
        config: catalog.as_path().to_path_buf(),
    })
}

/// The trusted controller script the owned launcher runs.
///
/// Read from the fixed deployed source manifest, whose owner, absolute
/// directory, containment in the owned runtime and `model_controller.py`
/// digest entry are required. The script path must resolve to a real file
/// inside that directory.
///
/// Limit: this app does not recompute the manifest's SHA-256 digests (it has no
/// hashing dependency). The reviewed Serve helper verifies every digest before
/// it starts the controller; this check binds the observed argv to the same
/// declared script path.
fn trusted_controller_script(root: &Path) -> Result<FinalPath, String> {
    let canonical_root = real_directory(root)?;
    let runtime = canonical_root.join("runtime");
    let mut manifest_path = root.to_path_buf();
    for component in SOURCE_MANIFEST_COMPONENTS {
        manifest_path.push(component);
    }
    let bytes = read_bounded(&manifest_path, MAX_RECEIPT_BYTES, "controller source manifest")?;
    let bytes = bytes.strip_prefix(&[0xEF, 0xBB, 0xBF]).unwrap_or(&bytes);
    let text = std::str::from_utf8(bytes)
        .map_err(|_| "The controller source manifest is not valid UTF-8.".to_string())?;
    let document: Value = serde_json::from_str(text)
        .map_err(|_| "The controller source manifest is not valid JSON.".to_string())?;
    let object = document
        .as_object()
        .ok_or("The controller source manifest is not a JSON object.")?;
    if object.get("owner").and_then(Value::as_str) != Some(SOURCE_MANIFEST_OWNER) {
        return Err("The controller source manifest owner is not the reviewed owner.".into());
    }
    let declared = object
        .get("directory")
        .and_then(Value::as_str)
        .map(PathBuf::from)
        .ok_or("The controller source manifest has no directory.")?;
    if !declared.is_absolute()
        || declared.components().any(|component| matches!(component, Component::ParentDir))
    {
        return Err(
            "The controller source directory is not an absolute path without parent components."
                .into(),
        );
    }
    let directory = FinalPath::resolve(&declared)
        .ok_or("The controller source directory cannot be resolved.")?;
    if !directory.as_path().starts_with(&runtime) {
        return Err("The controller source directory is outside the owned runtime.".into());
    }
    let digest = object
        .get("files")
        .and_then(Value::as_object)
        .and_then(|files| files.get("model_controller.py"))
        .and_then(Value::as_str)
        .ok_or("The controller source manifest does not pin model_controller.py.")?;
    if digest.len() != 64 || !digest.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        return Err("The controller source manifest digest is not a SHA-256 value.".into());
    }
    let script = FinalPath::resolve(&directory.as_path().join("model_controller.py"))
        .ok_or("The deployed controller script cannot be resolved.")?;
    if !script.as_path().starts_with(directory.as_path()) {
        return Err("The deployed controller script resolves outside its source directory.".into());
    }
    Ok(script)
}

/// A real, owned installation directory.
fn real_directory(root: &Path) -> Result<PathBuf, String> {
    if !root.is_absolute()
        || root.components().any(|component| matches!(component, Component::ParentDir))
    {
        return Err("The trusted root is not an absolute path without parent components.".into());
    }
    let metadata = fs::symlink_metadata(root)
        .map_err(|_| "The trusted root cannot be inspected.".to_string())?;
    if metadata.file_type().is_symlink() || !metadata.is_dir() {
        return Err("The trusted root is not a real directory.".into());
    }
    fs::canonicalize(root).map_err(|_| "The trusted root cannot be resolved.".to_string())
}

/// One bounded regular-file read: at most `maximum` bytes, no device, no pipe.
fn read_bounded(path: &Path, maximum: u64, label: &str) -> Result<Vec<u8>, String> {
    let metadata =
        fs::symlink_metadata(path).map_err(|_| format!("The {label} is missing."))?;
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        return Err(format!("The {label} is not a regular file."));
    }
    if metadata.len() > maximum {
        return Err(format!("The {label} exceeds the read bound."));
    }
    let file =
        fs::File::open(path).map_err(|_| format!("The {label} cannot be opened."))?;
    let mut bytes = Vec::new();
    file.take(maximum + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| format!("The {label} cannot be read."))?;
    if bytes.len() as u64 > maximum {
        return Err(format!("The {label} exceeds the read bound."));
    }
    Ok(bytes)
}

/// One absolute receipt path: no parent component, no empty value.
fn receipt_path(value: &Value, label: &str) -> Result<PathBuf, String> {
    let text = value
        .as_str()
        .ok_or_else(|| format!("The ownership receipt {label} is not a string."))?;
    let path = Path::new(text);
    if text.is_empty()
        || !path.is_absolute()
        || path.components().any(|component| matches!(component, Component::ParentDir))
    {
        return Err(format!(
            "The ownership receipt {label} is not an absolute path without parent components."
        ));
    }
    Ok(path.to_path_buf())
}

/// A canonical path that exists and stays inside the owned root.
fn resolve_expected(path: &Path, root: &Path, label: &str) -> Result<FinalPath, String> {
    let resolved = FinalPath::resolve(path)
        .ok_or_else(|| format!("The installed {label} cannot be resolved."))?;
    if !resolved.as_path().starts_with(root) {
        return Err(format!("The installed {label} resolves outside the owned root."));
    }
    Ok(resolved)
}

/// A dotted numeric version, safe to join into one path component.
fn dotted_version(version: &str) -> bool {
    let parts: Vec<&str> = version.split('.').collect();
    (2..=4).contains(&parts.len())
        && parts.iter().all(|part| {
            !part.is_empty() && part.len() <= 3 && part.bytes().all(|byte| byte.is_ascii_digit())
        })
}

/// Convert the receipt's round-trip UTC timestamp to FILETIME ticks.
///
/// Exact integer arithmetic: no local time, no rounding, no lossy float.
pub(super) fn receipt_ticks(text: &str) -> Result<u64, String> {
    let bytes = text.as_bytes();
    if bytes.len() != 28 {
        return Err("The ownership receipt start time is not a round-trip UTC timestamp.".into());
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
            Some(punctuation) if *byte != punctuation => {
                return Err("The ownership receipt start time is not a round-trip UTC timestamp.".into())
            }
            Some(_) => {}
            None if !byte.is_ascii_digit() => {
                return Err("The ownership receipt start time is not a round-trip UTC timestamp.".into())
            }
            None => {}
        }
    }
    let number = |range: std::ops::Range<usize>| -> Result<i128, String> {
        text[range]
            .parse::<i128>()
            .map_err(|_| "The ownership receipt start time is not a round-trip UTC timestamp.".to_string())
    };
    let (year, month, day) = (number(0..4)?, number(5..7)?, number(8..10)?);
    let (hour, minute, second) = (number(11..13)?, number(14..16)?, number(17..19)?);
    let fraction = number(20..27)?;
    if !(1..=9999).contains(&year)
        || !(1..=12).contains(&month)
        || day < 1
        || day > days_in_month(year, month)
        || hour > 23
        || minute > 59
        || second > 59
    {
        return Err("The ownership receipt start time is not a real UTC timestamp.".into());
    }
    let days = days_from_civil(year, month, day) + DAYS_1601_TO_1970;
    if days < 0 {
        return Err("The ownership receipt start time predates the Windows epoch.".into());
    }
    let ticks = (days * SECONDS_PER_DAY + hour * 3600 + minute * 60 + second) * TICKS_PER_SECOND
        + fraction;
    u64::try_from(ticks)
        .map_err(|_| "The ownership receipt start time is out of range.".to_string())
}

fn days_in_month(year: i128, month: i128) -> i128 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 if is_leap(year) => 29,
        2 => 28,
        _ => 0,
    }
}

fn is_leap(year: i128) -> bool {
    (year % 4 == 0 && year % 100 != 0) || year % 400 == 0
}

/// Days since 1970-01-01 for a proleptic Gregorian date (Howard Hinnant's
/// `days_from_civil`). Pure integer arithmetic, valid for every year.
fn days_from_civil(year: i128, month: i128, day: i128) -> i128 {
    let year = if month <= 2 { year - 1 } else { year };
    let era = if year >= 0 { year } else { year - 399 } / 400;
    let year_of_era = year - era * 400;
    let month_prime = (month + 9) % 12;
    let day_of_year = (153 * month_prime + 2) / 5 + day - 1;
    let day_of_era = year_of_era * 365 + year_of_era / 4 - year_of_era / 100 + day_of_year;
    era * 146_097 + day_of_era - 719_468
}

/// One process observation, reduced to what retirement needs.
#[derive(Clone, Debug, PartialEq, Eq)]
enum Probe {
    /// Positively no process object exists for the pid.
    Absent,
    /// The process object exists but has exited.
    Exited,
    /// A live process object with this FILETIME creation time.
    Present(u64),
    /// The pid could not be observed.
    Unavailable(String),
}

/// Classify a probe against the receipt. Only a positive answer permits a
/// retirement claim; an unobservable process stays unknown.
fn classify_probe(receipt_ticks: u64, probe: Probe) -> ProcessState {
    match probe {
        Probe::Absent | Probe::Exited => ProcessState::Retired,
        // A pid names one process at a time: a creation time outside the
        // documented precision gap is a different process, so the recorded one
        // is gone. That pid is never touched.
        Probe::Present(created) if created.abs_diff(receipt_ticks) > START_TOLERANCE_TICKS => {
            ProcessState::Retired
        }
        Probe::Present(_) => ProcessState::Alive("the recorded process is still running".into()),
        Probe::Unavailable(reason) => ProcessState::Unknown(reason),
    }
}

/// Bind the exact listener to one live process, its real argv and the receipt.
///
/// Returns the kernel's unrounded creation time so repeated samples must agree
/// exactly. The reviewed [`OwnershipReceipt`] classifier makes the final
/// decision: it can answer `Occupied` only when the pid, creation time, final
/// image and one exact catalog binding all match.
fn verified_owner(
    identity: &Identity,
    listener: ListenerObservation,
    before: ProcessObservation,
    after: ProcessObservation,
    arguments: Result<Arguments, String>,
    trusted_script: FinalPath,
    phase: LaunchPhase,
) -> Result<ProcessIdentity, String> {
    match listener {
        ListenerObservation::Bound(pid) if pid == identity.pid => {}
        ListenerObservation::Bound(_) => return Err("a different process owns port 8082".into()),
        ListenerObservation::Absent => return Err("port 8082 has no local listener".into()),
        ListenerObservation::Ambiguous => {
            return Err("port 8082 does not have a single listener at the controller address".into());
        }
        ListenerObservation::Unknown(reason) => {
            return Err(format!("Windows could not verify the port 8082 listener ({reason})"));
        }
    }
    let (before, _after) = match (before, after) {
        // Equal identity means the argv read in between belongs to this process.
        (ProcessObservation::Present(before), ProcessObservation::Present(after))
            if before.identity == after.identity =>
        {
            (before, after)
        }
        (ProcessObservation::Present(_), ProcessObservation::Present(_)) => {
            return Err("the controller process changed while its command line was read".into());
        }
        (ProcessObservation::Absent | ProcessObservation::Exited(_), _)
        | (_, ProcessObservation::Absent | ProcessObservation::Exited(_)) => {
            return Err("the recorded controller process is not running".into());
        }
        (ProcessObservation::Unavailable(reason), _)
        | (_, ProcessObservation::Unavailable(reason)) => {
            return Err(format!(
                "Windows could not inspect the recorded controller process ({reason})"
            ));
        }
    };
    let observed = before.identity;
    // The existing helper allows this gap between WMI's receipt and FILETIME.
    if observed.pid != identity.pid
        || observed.created_100ns == 0
        || observed.created_100ns.abs_diff(identity.created_100ns) > START_TOLERANCE_TICKS
    {
        return Err("the live process ID or creation time does not match the receipt".into());
    }
    let arguments = arguments
        .map_err(|reason| format!("the controller command line could not be trusted ({reason})"))?;
    let catalog = identity
        .config_token()
        .ok_or("the recorded catalog is not a Unicode path")?;
    let image = FinalPath::resolve(&identity.executable)
        .ok_or("the recorded controller image cannot be resolved")?;
    controller_command(&arguments, &image, &trusted_script, &catalog, phase)?;
    let receipt = OwnershipReceipt::new(
        before.identity,
        image,
        OwnedConfig::new(crate::engine_ownership::ConfigFlag::Catalog, catalog),
    );
    let snapshot = ProcessSnapshot {
        identity: before.identity,
        executable: before.executable,
        arguments: Some(arguments),
    };
    match receipt.classify(&ProcessObservation::Present(snapshot)) {
        Ownership::Occupied => Ok(observed),
        _ => Err("the reviewed ownership classifier did not confirm this controller".into()),
    }
}

/// One fresh post-run observation: both ports, the exact process, no memory
/// claim.
pub(super) fn observe_retirement(identity: &Identity) -> RetirementObservation {
    RetirementObservation {
        endpoint: compose_endpoint(socket_state(controller_address()), socket_state(backend_address())),
        process: classify_probe(
            identity.created_100ns,
            probe_of(crate::engine_ownership::probe_process(identity.pid)),
        ),
        memory: MemoryState::Unproven,
    }
}

/// Reduce the reviewed process observation to what retirement needs.
fn probe_of(observation: ProcessObservation) -> Probe {
    match observation {
        ProcessObservation::Absent => Probe::Absent,
        ProcessObservation::Exited(_) => Probe::Exited,
        ProcessObservation::Present(snapshot) => Probe::Present(snapshot.identity.created_100ns),
        ProcessObservation::Unavailable(reason) => Probe::Unavailable(reason),
    }
}

/// The endpoint is proven retired only when both ports positively refuse.
fn compose_endpoint(controller: SocketState, backend: SocketState) -> EndpointState {
    match (controller, backend) {
        (SocketState::Refused, SocketState::Refused) => EndpointState::Refused,
        (SocketState::Listening, _) | (_, SocketState::Listening) => EndpointState::Answering(
            "a listener answered on the controller or private backend port".into(),
        ),
        _ => EndpointState::Unknown(
            "the controller or private backend port could not be observed".into(),
        ),
    }
}

/// The reviewed adapter behind one narrow seam so tests never touch a real
/// helper, process or filesystem.
pub(super) trait StopAdapter {
    fn validate(&self) -> Result<(), String>;
    fn stop<R: StopRunner, O: FnMut() -> RetirementObservation>(
        &self,
        contract: &StopContract,
        runner: &mut R,
        observe: O,
    ) -> StopOutcome;
}

impl StopAdapter for ControllerStop {
    fn validate(&self) -> Result<(), String> {
        ControllerStop::validate(self).map_err(|refusal| refusal.reason().to_string())
    }

    fn stop<R: StopRunner, O: FnMut() -> RetirementObservation>(
        &self,
        contract: &StopContract,
        runner: &mut R,
        observe: O,
    ) -> StopOutcome {
        ControllerStop::stop(self, contract, runner, observe)
    }
}

/// Compare fresh reads against the immutable confirmation. Returns the exact
/// receipt only when both the status and the receipt still agree.
fn check_fresh(
    confirmed: &Confirmation,
    fresh_status: Result<Value, String>,
    fresh_receipt: Result<Identity, String>,
) -> Result<Identity, String> {
    let label = match confirmed.action {
        ConfirmedAction::Stop => "Stop",
        ConfirmedAction::Restart => "Restart",
    };
    let fresh_status = fresh_status
        .map_err(|reason| format!("{label} refused: the controller status could not be read again ({reason}). Nothing was run."))?;
    let fresh_witness = status_witness(&fresh_status, true)
        .map_err(|reason| format!("{label} refused: {reason} Nothing was run."))?;
    if fresh_witness != confirmed.witness {
        return Err(format!("{label} refused: the controller status changed after you confirmed. Nothing was run."));
    }
    let fresh_receipt = fresh_receipt.map_err(|reason| {
        format!("{label} refused: the controller ownership receipt could not be read again ({reason}). Nothing was run.")
    })?;
    if fresh_receipt != confirmed.identity {
        return Err(format!("{label} refused: the controller ownership receipt changed after you confirmed. Nothing was run."));
    }
    Ok(fresh_receipt)
}

/// Re-read the status and the receipt, require both to still equal the
/// confirmed values, validate the helper without running it, and build the one
/// exact contract. Every failure happens before any helper invocation.
fn fresh_contract<S, R, A>(
    confirmed: &Confirmation,
    status: &mut S,
    receipt: &mut R,
    adapter: &mut A,
) -> Result<StopContract, String>
where
    S: FnMut() -> Result<Value, String>,
    R: FnMut() -> Result<Identity, String>,
    A: StopAdapter,
{
    let fresh_status = status();
    let fresh_receipt = receipt();
    let fresh_receipt = check_fresh(confirmed, fresh_status, fresh_receipt)?;
    adapter.validate().map_err(|reason| format!("Stop refused before anything ran: {reason}"))?;
    StopContract::new(
        fresh_receipt.pid,
        fresh_receipt.start_utc.clone(),
        fresh_receipt.executable.clone(),
        fresh_receipt.config_flag,
        fresh_receipt.config.clone(),
    )
    .map_err(|refusal| {
        format!("Stop refused: the confirmed identity is not a valid Stop contract: {}", refusal.reason())
    })
}

/// Run one confirmed stop with fresh reads and exactly one helper attempt.
///
/// The order is the safety property: a fresh status document and a fresh
/// receipt must both still equal what the owner confirmed, and the reviewed
/// adapter must validate without running anything, before the helper is
/// invoked. Nothing is retried and nothing is started afterwards.
pub(super) fn execute<S, R, A, N, O>(
    confirmed: &Confirmation,
    status: &mut S,
    receipt: &mut R,
    adapter: &mut A,
    runner: &mut N,
    observe: &mut O,
) -> Result<String, String>
where
    S: FnMut() -> Result<Value, String>,
    R: FnMut() -> Result<Identity, String>,
    A: StopAdapter,
    N: StopRunner,
    O: FnMut() -> RetirementObservation,
{
    if confirmed.action != ConfirmedAction::Stop {
        return Err("Stop refused: this confirmation authorizes a different action.".into());
    }
    let contract = fresh_contract(confirmed, status, receipt, adapter)?;
    let observed = RefCell::new(None);
    let mut observe_once = || {
        let observation = observe();
        *observed.borrow_mut() = Some(observation.clone());
        observation
    };
    let outcome = adapter.stop(&contract, runner, &mut observe_once);
    Ok(describe_outcome(outcome, observed.into_inner()))
}

/// The production wiring. Only this function touches the installed helper,
/// the fixed receipt, the authenticated endpoint or the recorded process.
pub(super) fn execute_installed(confirmed: &Confirmation) -> Result<String, String> {
    let root = PathBuf::from(ROOT);
    let mut status = || api("GET", "/v1/status", None).map_err(|error| error.message);
    let mut receipt = || read_owner_receipt(&root);
    let mut adapter = ControllerStop::new(&root);
    let mut runner = crate::controller_engine::ProcessRunner;
    let mut observe = || observe_retirement(&confirmed.identity);
    execute(confirmed, &mut status, &mut receipt, &mut adapter, &mut runner, &mut observe)
}

/// The side-effecting steps of one confirmed Restart, behind one seam so tests
/// never touch a real helper, controller, port or process.
pub(super) trait RestartPorts {
    fn status(&mut self) -> Result<Value, String>;
    fn receipt(&mut self) -> Result<Identity, String>;
    fn helper(&mut self) -> Result<(), String>;
    fn stop(
        &mut self,
        contract: &StopContract,
        identity: &Identity,
    ) -> (StopOutcome, Option<RetirementObservation>);
    fn serve(&mut self) -> Result<(), String>;
    fn process(&mut self, pid: u32) -> ProcessObservation;
    fn arguments(&mut self, pid: u32) -> Result<Arguments, String>;
    fn trusted_script(&mut self) -> Result<FinalPath, String>;
    fn listener(&mut self, address: SocketAddr) -> ListenerObservation;
    fn socket(&mut self, address: SocketAddr) -> SocketState;
}

/// The real installation: one reviewed helper, the fixed receipt, the
/// authenticated controller and the existing guarded Serve.
struct InstalledRestart {
    root: PathBuf,
}

impl RestartPorts for InstalledRestart {
    fn status(&mut self) -> Result<Value, String> {
        api("GET", "/v1/status", None)
            .map_err(|_| "the authenticated status could not be read".into())
    }

    fn receipt(&mut self) -> Result<Identity, String> {
        read_owner_receipt(&self.root)
    }

    fn helper(&mut self) -> Result<(), String> {
        ControllerStop::new(&self.root)
            .validate()
            .map_err(|refusal| refusal.reason().to_string())
    }

    fn stop(
        &mut self,
        contract: &StopContract,
        identity: &Identity,
    ) -> (StopOutcome, Option<RetirementObservation>) {
        let observed = RefCell::new(None);
        let mut observe = || {
            let observation = observe_retirement(identity);
            *observed.borrow_mut() = Some(observation.clone());
            observation
        };
        let mut runner = crate::controller_engine::ProcessRunner;
        let outcome = ControllerStop::new(&self.root).stop(contract, &mut runner, &mut observe);
        (outcome, observed.into_inner())
    }

    fn serve(&mut self) -> Result<(), String> {
        ensure_controller()
    }

    fn process(&mut self, pid: u32) -> ProcessObservation {
        engine_ownership::probe_process(pid)
    }

    fn arguments(&mut self, pid: u32) -> Result<Arguments, String> {
        engine_ownership::probe_arguments(pid)
    }

    fn trusted_script(&mut self) -> Result<FinalPath, String> {
        trusted_controller_script(&self.root)
    }

    fn listener(&mut self, address: SocketAddr) -> ListenerObservation {
        engine_ownership::probe_listener(address)
    }

    fn socket(&mut self, address: SocketAddr) -> SocketState {
        socket_state(address)
    }
}

fn observe_owner(
    ports: &mut impl RestartPorts,
    identity: &Identity,
    phase: LaunchPhase,
) -> Result<ProcessIdentity, String> {
    let listener = ports.listener(controller_address());
    let before = ports.process(identity.pid);
    let arguments = ports.arguments(identity.pid);
    let after = ports.process(identity.pid);
    let script = ports.trusted_script()?;
    verified_owner(identity, listener, before, after, arguments, script, phase)
}

fn require_refused(ports: &mut impl RestartPorts, addresses: &[SocketAddr]) -> Result<(), String> {
    for &address in addresses {
        let port = address.port();
        match ports.socket(address) {
            SocketState::Refused => {}
            SocketState::Listening => return Err(format!("port {port} accepted a connection")),
            SocketState::Unknown => return Err(format!("port {port} did not positively refuse a connection")),
        }
    }
    Ok(())
}

/// Run one confirmed Restart: the same verified Stop, then one explicit
/// unloaded Serve, then verify the replacement. Separate process and socket
/// reads do not reserve ports or prove that no change occurred between reads.
pub(super) fn execute_restart<P: RestartPorts>(
    confirmed: &Confirmation,
    ports: &mut P,
) -> Result<String, String> {
    if confirmed.action != ConfirmedAction::Restart {
        return Err("Restart refused: this confirmation authorizes a different action.".into());
    }
    if confirmed.witness.loaded {
        return Err(
            "Restart refused: the controller has a model loaded. It is never restarted loaded."
                .into(),
        );
    }
    let refused = |reason| format!("Restart refused before Stop: {reason}.");
    let official_address = official::BASE
        .strip_prefix("http://")
        .and_then(|address| address.parse::<SocketAddr>().ok())
        .filter(|address| address.ip().is_loopback())
        .ok_or_else(|| refused("the official engine address is unknown".into()))?;
    let peers = [backend_address(), official_address];
    ports.helper().map_err(refused)?;
    require_refused(ports, &peers).map_err(refused)?;

    // Prove the mechanism works on the confirmed owner before allowing a Stop.
    let original =
        observe_owner(ports, &confirmed.identity, LaunchPhase::ConfirmedOwner).map_err(refused)?;
    let fresh_status = ports.status();
    let fresh_receipt = check_fresh(confirmed, fresh_status, ports.receipt())?;
    if observe_owner(ports, &fresh_receipt, LaunchPhase::ConfirmedOwner).map_err(refused)?
        != original
    {
        return Err(refused("the controller process changed during the status read".into()));
    }
    let contract = StopContract::new(
        fresh_receipt.pid,
        fresh_receipt.start_utc.clone(),
        fresh_receipt.executable.clone(),
        fresh_receipt.config_flag,
        fresh_receipt.config.clone(),
    )
    .map_err(|refusal| {
        format!("Restart refused: the confirmed identity is not a valid Stop contract: {}", refusal.reason())
    })?;
    let (outcome, observation) = ports.stop(&contract, &fresh_receipt);
    if !matches!(outcome, StopOutcome::Stopped { .. })
        || !observation.as_ref().is_some_and(RetirementObservation::proves_retired)
    {
        return Err(describe_outcome(outcome, observation));
    }

    let not_started = |reason| format!("The controller stopped. Restart did not attempt Serve: {reason}.");
    ports.helper().map_err(not_started)?;
    require_refused(ports, &[peers[0], peers[1], controller_address()]).map_err(not_started)?;
    if ports.listener(controller_address()) != ListenerObservation::Absent {
        return Err(not_started("Windows could not prove port 8082 was free".into()));
    }

    ports.serve().map_err(|reason| format!("Restart was not verified after Serve: {reason}"))?;
    let replacement = verify_replacement(ports, confirmed, original, &peers)
        .map_err(|reason| format!("Serve returned, but restart was not verified: {reason}."))?;
    Ok(format!(
        "New verified unloaded controller observed on 8082 (process {}). Its receipt is exact and newer, and ports 19082 and 8083 refused when checked. This is an observation after Serve, not proof that this action launched it; the checks do not reserve ports or measure memory release.",
        replacement.pid
    ))
}

fn verify_replacement(
    ports: &mut impl RestartPorts,
    confirmed: &Confirmation,
    original: ProcessIdentity,
    peers: &[SocketAddr],
) -> Result<ProcessIdentity, String> {
    let receipt = ports.receipt()?;
    let previous = &confirmed.identity;
    if receipt.executable != previous.executable
        || receipt.config_flag != previous.config_flag
        || receipt.config != previous.config
    {
        return Err("the new receipt names a different controller installation".into());
    }
    if receipt.created_100ns <= previous.created_100ns {
        return Err("the receipt does not name a newly created controller".into());
    }

    let before = observe_owner(ports, &receipt, LaunchPhase::Replacement)?;
    if before.created_100ns <= original.created_100ns {
        return Err("Windows did not observe a newer controller process".into());
    }
    let witness = status_witness(&ports.status()?, true)?;
    if witness != confirmed.witness {
        return Err("the authenticated status differs from the confirmed unloaded state".into());
    }
    require_refused(ports, peers)?;
    let after = observe_owner(ports, &receipt, LaunchPhase::Replacement)?;
    if before != after || ports.receipt()? != receipt {
        return Err("the controller listener or receipt changed during verification".into());
    }
    Ok(after)
}

/// Production Restart wiring.
pub(super) fn execute_restart_installed(confirmed: &Confirmation) -> Result<String, String> {
    execute_restart(confirmed, &mut InstalledRestart { root: PathBuf::from(ROOT) })
}

fn describe_outcome(outcome: StopOutcome, observed: Option<RetirementObservation>) -> String {
    match outcome {
        StopOutcome::Stopped { memory } => {
            let evidence = match observed {
                Some(observation) if observation.proves_retired() => {
                    describe_observation(&observation)
                }
                _ => {
                    return "The Stop adapter reported success without a fresh retirement observation. Nothing is claimed stopped.".into()
                }
            };
            match memory {
                MemoryState::Released => format!("Shared controller stopped: {evidence}."),
                MemoryState::Unproven => format!(
                    "Shared controller stopped: {evidence}. Memory release is not proven by process exit."
                ),
                MemoryState::Held(reason) => {
                    format!("Shared controller stopped: {evidence}. Memory is still held: {reason}.")
                }
            }
        }
        StopOutcome::RetirementNotProven(observation) => format!(
            "The Stop helper ran, but retirement is not proven: {}. Nothing is claimed stopped and no engine is restarted.",
            describe_observation(&observation)
        ),
        StopOutcome::Refused(refusal) => {
            format!("Stop refused before anything ran: {}", refusal.reason())
        }
        StopOutcome::HelperFailed(exit) => format!(
            "The Stop helper refused or failed ({}): {}",
            exit.code.map(|code| format!("exit {code}")).unwrap_or_else(|| "no exit code".into()),
            exit.detail
        ),
        StopOutcome::RunFailed(reason) => format!("The Stop helper could not be run: {reason}"),
    }
}

fn describe_observation(observation: &RetirementObservation) -> String {
    let endpoint = match &observation.endpoint {
        EndpointState::Refused => "the controller endpoint is refused".to_string(),
        EndpointState::Answering(description) => {
            format!("the endpoint still answers ({description})")
        }
        EndpointState::Unknown(reason) => format!("the endpoint could not be observed ({reason})"),
    };
    let process = match &observation.process {
        ProcessState::Retired => "the recorded process is retired".to_string(),
        ProcessState::Alive(reason) => format!("the recorded process is still alive ({reason})"),
        ProcessState::Unknown(reason) => {
            format!("the recorded process could not be observed ({reason})")
        }
    };
    let memory = match &observation.memory {
        MemoryState::Released => "memory release was measured".to_string(),
        MemoryState::Unproven => "memory release is not proven".to_string(),
        MemoryState::Held(reason) => format!("memory is still held ({reason})"),
    };
    format!("{endpoint}; {process}; {memory}")
}

impl App {
    /// The controller card's Stop and Restart controls. They are separate
    /// actions: Stop never restarts, and Restart is only offered for an
    /// already unloaded controller.
    pub(super) fn controller_stop_controls(&mut self, ui: &mut egui::Ui, online: bool) {
        let stop = self.controller_stop.availability(&self.snap.status, online);
        let restart = self.controller_stop.restart_availability(&stop);
        ui.horizontal(|ui| {
            self.stop_action_button(
                ui,
                "Stop controller…",
                &stop,
                "Retires only the exact recorded controller process and its private backend, after an identity-bound confirmation. Nothing is restarted.",
            );
            self.stop_action_button(
                ui,
                "Restart controller…",
                &restart,
                "Stops the exact unloaded controller and starts it again through the guarded Serve path, after a separate identity-bound confirmation. It never loads a model or switches engines.",
            );
        });
        if let Availability::Conditional(reason) = &stop {
            ui.label(RichText::new("Stop capability: conditional").weak()).on_hover_text(reason);
        }
    }

    fn stop_action_button(
        &mut self,
        ui: &mut egui::Ui,
        title: &str,
        availability: &Availability,
        hint: &str,
    ) {
        let ready = matches!(availability, Availability::Ready(_));
        let button = ui.add_enabled(ready && !self.busy, egui::Button::new(title));
        let button = match availability {
            Availability::Ready(_) => button.on_hover_text(hint),
            Availability::Conditional(reason) | Availability::Unavailable(reason) => {
                button.on_disabled_hover_text(reason)
            }
        };
        if button.clicked() {
            if let Availability::Ready(confirmation) = availability {
                self.controller_stop.confirm = Some(confirmation.clone());
            }
        }
    }

    /// The identity-bound confirmation dialog for one separate action. It
    /// starts nothing until the owner presses the action button, and it
    /// refuses locally if the status changed.
    pub(super) fn controller_stop_dialog(&mut self, ctx: &egui::Context, online: bool) {
        let Some(confirmation) = self.controller_stop.confirm.clone() else {
            return;
        };
        if ctx.input_mut(|input| input.consume_key(egui::Modifiers::NONE, egui::Key::Escape)) {
            self.controller_stop.confirm = None;
            return;
        }
        let restart = confirmation.action == ConfirmedAction::Restart;
        let label = if restart { "Restart" } else { "Stop" };
        let current = status_witness(&self.snap.status, online).ok();
        let changed = current.as_ref() != Some(&confirmation.witness);
        let mut cancel = false;
        let mut accept = false;
        egui::Window::new(if restart { "Restart shared controller" } else { "Stop shared controller" })
            .order(egui::Order::Foreground)
            .collapsible(false)
            .resizable(false)
            .default_width(520.)
            .show(ctx, |ui| {
                ui.add_space(6.);
                if restart {
                    ui.label(
                        "This stops the shared controller on 192.168.0.13:8082 and its private backend on 127.0.0.1:19082 through the reviewed owner helper, then starts the controller again through the existing guarded Serve path without loading a model.",
                    );
                    ui.label(
                        "It never switches engines and never starts the official engine. It is a separate action: Stop never restarts anything.",
                    );
                    ui.label(
                        "The process and ports are checked separately. A restart does not reserve ports or measure memory release.",
                    );
                } else {
                    ui.label(
                        "This retires the shared controller on 192.168.0.13:8082 and its private backend on 127.0.0.1:19082 through the reviewed owner helper.",
                    );
                    ui.label("It never restarts an engine and never starts another one.");
                    ui.label(
                        "Memory release is not proven by stopping a process; it is reported separately only when measured.",
                    );
                }
                ui.add_space(8.);
                ui.label(RichText::new("Confirmed identity").strong());
                for line in confirmation.identity.lines() {
                    ui.monospace(line);
                }
                ui.add_space(6.);
                ui.label(format!("Controller state at confirmation: {}", confirmation.witness.summary()));
                if changed {
                    ui.add_space(6.);
                    ui.label(
                        RichText::new(format!(
                            "The controller status changed since this confirmation. {label} is refused; cancel and re-verify.",
                        ))
                        .color(Color32::from_rgb(224, 186, 128)),
                    );
                }
                ui.add_space(12.);
                ui.horizontal(|ui| {
                    if ui.button("Cancel").clicked() {
                        cancel = true;
                    }
                    if ui
                        .add_enabled(
                            !self.busy && !changed,
                            egui::Button::new(format!("{label} controller")),
                        )
                        .clicked()
                    {
                        accept = true;
                    }
                });
            });
        if cancel {
            self.controller_stop.confirm = None;
            return;
        }
        if !accept || self.busy {
            return;
        }
        let current = self.controller_stop.availability(&self.snap.status, online);
        let current = if restart {
            self.controller_stop.restart_availability(&current)
        } else {
            current
        };
        match current {
            Availability::Ready(current) if current == confirmation => {
                self.controller_stop.confirm = None;
                self.start_controller_action(ctx, confirmation);
            }
            _ => {
                self.controller_stop.confirm = None;
                self.action_error = true;
                self.message = format!(
                    "{label} not confirmed: the controller status or ownership receipt changed. Nothing was run."
                );
            }
        }
    }

    fn start_controller_action(&mut self, ctx: &egui::Context, confirmation: Confirmation) {
        let restart = confirmation.action == ConfirmedAction::Restart;
        self.busy = true;
        self.action_error = false;
        self.message = if restart {
            "Restarting the unloaded shared controller: one verified Stop, then one guarded Serve. No model is loaded and no engine is switched."
        } else {
            "Stopping the shared controller through its reviewed helper. No engine is restarted."
        }
        .into();
        let tx = self.tx.clone();
        let refresh = self.refresh_tx.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let result = if restart {
                execute_restart_installed(&confirmation)
            } else {
                execute_installed(&confirmation)
            };
            let _ = tx.send(Event::ControllerStop(result));
            let _ = refresh.send(());
            ctx.request_repaint();
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::controller_engine::{CommandExit, Refusal};
    use std::cell::Cell;
    use std::process::Command;

    const START: &str = "2026-12-08T06:33:23.5030000Z";
    const PID: u32 = 4321;

    fn identity() -> Identity {
        Identity {
            pid: PID,
            start_utc: START.into(),
            created_100ns: receipt_ticks(START).expect("ticks"),
            executable: PathBuf::from(r"D:\Codex\strata\candidate-0.1.75.2\control\python\python.exe"),
            config_flag: ConfigFlag::Catalog,
            config: PathBuf::from(r"D:\Codex\strata\models.json"),
        }
    }

    fn status() -> Value {
        json!({
            "service": "strata", "controller": 1, "strict_retirement": 1,
            "loaded": false, "loaded_model": null, "transition": null,
            "retiring": false, "activity": {"in_flight": 0}
        })
    }

    fn confirmation() -> Confirmation {
        Confirmation {
            identity: identity(),
            witness: status_witness(&status(), true).expect("witness"),
            action: ConfirmedAction::Stop,
        }
    }

    fn retired() -> RetirementObservation {
        RetirementObservation {
            endpoint: EndpointState::Refused,
            process: ProcessState::Retired,
            memory: MemoryState::Unproven,
        }
    }

    struct FakeAdapter {
        validate: Result<(), String>,
        outcome: RefCell<Option<StopOutcome>>,
        calls: Cell<usize>,
        contract: RefCell<Option<StopContract>>,
    }

    impl FakeAdapter {
        fn new(outcome: StopOutcome) -> Self {
            Self {
                validate: Ok(()),
                outcome: RefCell::new(Some(outcome)),
                calls: Cell::new(0),
                contract: RefCell::new(None),
            }
        }
    }

    impl StopAdapter for FakeAdapter {
        fn validate(&self) -> Result<(), String> {
            self.validate.clone()
        }

        fn stop<R: StopRunner, O: FnMut() -> RetirementObservation>(
            &self,
            contract: &StopContract,
            _runner: &mut R,
            mut observe: O,
        ) -> StopOutcome {
            self.calls.set(self.calls.get() + 1);
            *self.contract.borrow_mut() = Some(contract.clone());
            let outcome = self.outcome.borrow_mut().take().expect("at most one stop");
            if matches!(outcome, StopOutcome::Stopped { .. }) {
                let _ = observe();
            }
            outcome
        }
    }

    struct NeverRunner;

    impl StopRunner for NeverRunner {
        fn run(&mut self, _command: &mut Command) -> Result<CommandExit, String> {
            panic!("a fixture adapter must never run a command")
        }
    }

    fn run(
        confirmed: &Confirmation,
        fresh_status: Value,
        fresh_receipt: Result<Identity, String>,
        adapter: &mut FakeAdapter,
        observation: RetirementObservation,
    ) -> Result<String, String> {
        let mut status_calls = 0;
        execute(
            confirmed,
            &mut || {
                status_calls += 1;
                Ok(fresh_status.clone())
            },
            &mut || fresh_receipt.clone(),
            adapter,
            &mut NeverRunner,
            &mut || observation.clone(),
        )
    }

    #[test]
    fn a_matching_fresh_status_and_receipt_runs_the_exact_contract_once() {
        let confirmed = confirmation();
        let mut adapter = FakeAdapter::new(StopOutcome::Stopped { memory: MemoryState::Unproven });
        let message = run(&confirmed, status(), Ok(identity()), &mut adapter, retired()).expect("stop");
        assert!(message.starts_with("Shared controller stopped"), "{message}");
        assert!(message.contains("memory release is not proven"), "{message}");
        assert_eq!(adapter.calls.get(), 1);
        let contract = adapter.contract.borrow();
        let contract = contract.as_ref().expect("the exact contract was passed");
        assert_eq!(contract.pid(), PID);
        assert_eq!(contract.start_utc(), START);
        assert_eq!(contract.executable(), identity().executable);
        assert_eq!(contract.config(), identity().config);
        assert_eq!(contract.config_flag(), ConfigFlag::Catalog);
    }

    #[test]
    fn an_old_or_changed_status_never_reaches_the_adapter() {
        for changed in [
            json!({"service":"strata","controller":1,"strict_retirement":1,"loaded":true,"loaded_model":"other","transition":null,"retiring":false,"activity":{"in_flight":0}}),
            json!({"service":"strata","controller":1,"strict_retirement":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":2}}),
            json!({"service":"strata","controller":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":0}}),
            json!({"service":"other","controller":1,"strict_retirement":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":0}}),
        ] {
            let mut adapter = FakeAdapter::new(StopOutcome::Stopped { memory: MemoryState::Unproven });
            let error = run(&confirmation(), changed, Ok(identity()), &mut adapter, retired()).unwrap_err();
            assert!(error.contains("Stop refused"), "{error}");
            assert_eq!(adapter.calls.get(), 0, "no helper may run: {error}");
            assert!(adapter.contract.borrow().is_none());
        }
    }

    #[test]
    fn a_changed_or_unreadable_receipt_never_reaches_the_adapter() {
        for receipt in [
            Err("The ownership receipt is missing.".to_string()),
            Ok(Identity { pid: 9999, ..identity() }),
            Ok(Identity { start_utc: "2026-12-08T06:33:24.5030000Z".into(), ..identity() }),
            Ok(Identity { config: PathBuf::from(r"D:\Codex\strata\other.json"), ..identity() }),
        ] {
            let mut adapter = FakeAdapter::new(StopOutcome::Stopped { memory: MemoryState::Unproven });
            let error = run(&confirmation(), status(), receipt, &mut adapter, retired()).unwrap_err();
            assert!(error.contains("Stop refused"), "{error}");
            assert_eq!(adapter.calls.get(), 0);
        }
    }

    #[test]
    fn a_helper_that_does_not_validate_refuses_before_any_invocation() {
        let mut adapter = FakeAdapter::new(StopOutcome::Stopped { memory: MemoryState::Unproven });
        adapter.validate = Err("the installed helper is not the reviewed source".into());
        let error = run(&confirmation(), status(), Ok(identity()), &mut adapter, retired()).unwrap_err();
        assert!(error.contains("refused before anything ran"), "{error}");
        assert_eq!(adapter.calls.get(), 0);
    }

    #[test]
    fn unproven_retirement_is_never_reported_as_stopped() {
        let observation = RetirementObservation {
            endpoint: EndpointState::Answering("a listener answered".into()),
            process: ProcessState::Unknown("access denied".into()),
            memory: MemoryState::Unproven,
        };
        let mut adapter = FakeAdapter::new(StopOutcome::RetirementNotProven(observation.clone()));
        let message = run(&confirmation(), status(), Ok(identity()), &mut adapter, observation).expect("outcome");
        assert!(!message.starts_with("Shared controller stopped"), "{message}");
        assert!(message.contains("not proven"), "{message}");
        assert!(message.contains("no engine is restarted"), "{message}");
        assert_eq!(adapter.calls.get(), 1, "exactly one attempt, never a retry");
    }

    #[test]
    fn an_unreadable_fresh_status_never_reaches_the_adapter() {
        let mut adapter = FakeAdapter::new(StopOutcome::Stopped { memory: MemoryState::Unproven });
        let error = execute(
            &confirmation(),
            &mut || Err("Controller HTTP 401: API key required".to_string()),
            &mut || Ok(identity()),
            &mut adapter,
            &mut NeverRunner,
            &mut retired,
        )
        .unwrap_err();
        assert!(error.contains("could not be read again"), "{error}");
        assert_eq!(adapter.calls.get(), 0);
    }

    #[test]
    fn a_helper_failure_is_reported_without_a_stopped_claim() {
        let mut adapter = FakeAdapter::new(StopOutcome::HelperFailed(CommandExit {
            success: false,
            code: Some(1),
            detail: "The ownership receipt PID changed; preserved.".into(),
        }));
        let message = run(&confirmation(), status(), Ok(identity()), &mut adapter, retired()).expect("outcome");
        assert!(message.contains("refused or failed"), "{message}");
        assert!(!message.starts_with("Shared controller stopped"), "{message}");
        assert_eq!(adapter.calls.get(), 1);
    }

    #[test]
    fn a_success_without_a_fresh_observation_is_not_a_stop() {
        // A claimed success with no recorded observation is never reported as
        // a stop, even if the adapter says it succeeded.
        let message = describe_outcome(StopOutcome::Stopped { memory: MemoryState::Unproven }, None);
        assert!(message.contains("Nothing is claimed stopped"), "{message}");
    }

    #[test]
    fn the_status_gate_requires_the_exact_declaration_and_an_explicit_idle_state() {
        assert!(status_witness(&status(), true).is_ok());
        for missing in ["strict_retirement", "loaded", "loaded_model", "transition", "retiring", "activity"] {
            let mut value = status();
            value.as_object_mut().unwrap().remove(missing);
            assert!(status_witness(&value, true).is_err(), "missing {missing} must be unknown");
        }
        for declared in [json!(true), json!(2), json!(1.5), json!("1"), Value::Null] {
            let mut value = status();
            value["strict_retirement"] = declared.clone();
            assert!(status_witness(&value, true).is_err(), "strict_retirement {declared} must not enable");
        }
        for (field, value) in [
            ("transition", json!("loading")),
            ("retiring", json!(true)),
            ("activity", json!({"in_flight": 3})),
            ("loaded", json!(true)),
            ("loaded_model", json!("without-loaded")),
        ] {
            let mut changed = status();
            changed[field] = value;
            assert!(status_witness(&changed, true).is_err(), "{field} must refuse");
        }
        assert!(status_witness(&status(), false).is_err(), "stale status must refuse");
        assert!(status_witness(&json!({"service":"other","controller":1}), true).is_err());
    }

    #[test]
    fn the_endpoint_is_retired_only_when_both_ports_refuse() {
        assert_eq!(compose_endpoint(SocketState::Refused, SocketState::Refused), EndpointState::Refused);
        for (controller, backend) in [
            (SocketState::Refused, SocketState::Listening),
            (SocketState::Listening, SocketState::Refused),
            (SocketState::Refused, SocketState::Unknown),
            (SocketState::Unknown, SocketState::Refused),
        ] {
            assert_ne!(compose_endpoint(controller, backend), EndpointState::Refused);
        }
    }

    #[test]
    fn the_process_is_retired_only_by_exact_identity() {
        let ticks = 100_000;
        assert_eq!(classify_probe(ticks, Probe::Absent), ProcessState::Retired);
        assert_eq!(classify_probe(ticks, Probe::Exited), ProcessState::Retired);
        // Within the documented WMI precision gap: the same live process.
        for created in [ticks, ticks + START_TOLERANCE_TICKS, ticks - START_TOLERANCE_TICKS] {
            assert!(matches!(classify_probe(ticks, Probe::Present(created)), ProcessState::Alive(_)));
        }
        // A different creation time is a reused pid: the recorded process is gone.
        assert_eq!(classify_probe(ticks, Probe::Present(ticks + START_TOLERANCE_TICKS + 1)), ProcessState::Retired);
        assert!(matches!(classify_probe(ticks, Probe::Unavailable("denied".into())), ProcessState::Unknown(_)));
    }

    #[test]
    fn the_utc_conversion_is_exact_integer_arithmetic() {
        // Cross-checked against [DateTimeOffset]::UtcTicks minus the
        // 1601 offset (504911232000000000 ticks).
        assert_eq!(receipt_ticks("2026-12-08T06:33:23.5030000Z").unwrap(), 134_411_852_035_030_000);
        assert_eq!(receipt_ticks("2026-12-07T04:38:06.1061660Z").unwrap(), 134_410_918_861_061_660);
        assert_eq!(receipt_ticks("1601-01-01T00:00:00.0000000Z").unwrap(), 0);
        assert_eq!(receipt_ticks("1970-01-01T00:00:00.0000000Z").unwrap(), 116_444_736_000_000_000);
        assert_eq!(receipt_ticks("2000-02-29T00:00:00.0000000Z").unwrap(), 125_962_560_000_000_000);
        for invalid in [
            "",
            "2026-12-08",
            "2026-12-08T06:33:23Z",
            "2026-12-08T06:33:23.5030000+00:00",
            "2026-12-08 06:33:23.5030000Z",
            "2026-02-30T00:00:00.0000000Z",
            "2026-13-01T00:00:00.0000000Z",
            "2026-12-08T24:00:00.0000000Z",
            "2026-12-08T06:33:60.0000000Z",
            "2026-12-08T06:33:23.503000Z",
            "2026-12-08T06:33:23.5030000z",
            "1600-12-31T23:59:59.0000000Z",
        ] {
            assert!(receipt_ticks(invalid).is_err(), "{invalid:?} must be refused");
        }
        // Leap day in a leap century.
        assert!(receipt_ticks("2000-02-29T00:00:00.0000000Z").is_ok());
        assert!(receipt_ticks("1900-02-29T00:00:00.0000000Z").is_err());
    }

    /// Self-cleaning scratch directory under the OS temp directory.
    struct Scratch(PathBuf);

    impl Scratch {
        fn new(name: &str) -> Self {
            let path = std::env::temp_dir()
                .join(format!("interfence-controller-stop-ui-{}-{name}", std::process::id()));
            let _ = fs::remove_dir_all(&path);
            fs::create_dir_all(&path).expect("scratch");
            Self(path)
        }

        fn root(&self) -> &Path {
            &self.0
        }

        fn install(&self) {
            fs::write(self.root().join("models.json"), b"{}").expect("catalog");
            fs::write(self.root().join("strata-coder-uncensored-latest.json"), b"{}").expect("config");
            let python = self
                .root()
                .join("candidate-0.1.75.2")
                .join("control")
                .join("python");
            fs::create_dir_all(&python).expect("python directory");
            fs::write(python.join("python.exe"), b"fixture").expect("python");
            fs::create_dir_all(self.root().join("runtime")).expect("runtime");
            self.write_receipt(valid_receipt());
        }

        fn write_receipt(&self, value: Value) {
            fs::write(
                self.root().join("runtime").join("owner.json"),
                serde_json::to_vec_pretty(&value).expect("receipt json"),
            )
            .expect("receipt");
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn valid_receipt() -> Value {
        json!({
            "pid": PID, "startUtc": START,
            "catalog": r"D:\Codex\strata\models.json",
            "config": r"D:\Codex\strata\strata-coder-uncensored-latest.json",
            "version": "0.1.75.2", "consumer": "User Strata coding service",
            "endCondition": "Stop/unload through strata-latest.ps1; runtime package retained while used"
        })
    }

    #[test]
    fn the_receipt_is_strict_closed_and_names_this_installation() {
        let scratch = Scratch::new("receipt");
        scratch.install();
        // The receipt names the fixed root; the fixture root is different, so
        // rewrite it to the scratch installation.
        let mut receipt = valid_receipt();
        receipt["catalog"] = json!(scratch.root().join("models.json").to_string_lossy());
        receipt["config"] = json!(scratch.root().join("strata-coder-uncensored-latest.json").to_string_lossy());
        scratch.write_receipt(receipt);
        let identity = read_owner_receipt(scratch.root()).expect("valid receipt");
        assert_eq!(identity.pid, PID);
        assert_eq!(identity.start_utc, START);
        assert_eq!(identity.config_flag, ConfigFlag::Catalog);
        assert!(identity.executable.ends_with("python.exe"));
        assert!(identity.config.ends_with("models.json"));

        // A UTF-8 BOM is what Windows PowerShell writes; it is accepted.
        let bytes = fs::read(scratch.root().join("runtime").join("owner.json")).unwrap();
        let mut with_bom = vec![0xEF, 0xBB, 0xBF];
        with_bom.extend(bytes);
        fs::write(scratch.root().join("runtime").join("owner.json"), with_bom).unwrap();
        assert!(read_owner_receipt(scratch.root()).is_ok());
    }

    #[test]
    fn the_contract_binds_the_validated_catalog_not_the_recorded_backend_config() {
        let scratch = Scratch::new("catalog-binding");
        scratch.install();
        let catalog = scratch.root().join("models.json");
        let config = scratch.root().join("strata-coder-uncensored-latest.json");
        // The two receipt fields name different real files; only `catalog` is
        // the value the installed launcher binds.
        let mut receipt = valid_receipt();
        receipt["catalog"] = json!(catalog.to_string_lossy());
        receipt["config"] = json!(config.to_string_lossy());
        scratch.write_receipt(receipt);
        let identity = read_owner_receipt(scratch.root()).expect("a valid receipt");
        assert_eq!(identity.pid, PID);
        assert_eq!(identity.start_utc, START);
        assert_eq!(identity.created_100ns, receipt_ticks(START).unwrap());
        assert_eq!(identity.config_flag, ConfigFlag::Catalog);
        assert!(identity.executable.ends_with("python.exe"));
        let catalog_final = FinalPath::resolve(&catalog).expect("catalog resolves");
        let config_final = FinalPath::resolve(&config).expect("config resolves");
        assert_ne!(catalog_final.as_path(), config_final.as_path());
        assert_eq!(identity.config.as_path(), catalog_final.as_path());
        let contract = StopContract::new(
            identity.pid,
            identity.start_utc.clone(),
            identity.executable.clone(),
            identity.config_flag,
            identity.config.clone(),
        )
        .expect("a valid contract");
        assert_eq!(contract.config_flag(), ConfigFlag::Catalog);
        assert_eq!(contract.config(), catalog_final.as_path());
        assert_ne!(contract.config(), config_final.as_path());
    }

    #[test]
    fn the_owned_launcher_binds_the_catalog_to_models_json() {
        let runtime = Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join("..").join("runtime");
        let launcher = fs::read_to_string(runtime.join("strata-latest.ps1"))
            .expect("the owned launcher source");
        assert!(launcher.contains("$strataCatalogPath=Join-Path $strataRoot 'models.json'"));
        // The receipt records both paths; the bound one is the catalog.
        assert!(launcher.contains("catalog=$strataCatalogPath;config=$strataConfigPath"));
        let start = fs::read_to_string(runtime.join("start_runtime.py"))
            .expect("the owned controller start source");
        assert!(start.contains("'--catalog'"));
    }

    #[test]
    fn the_receipt_refuses_every_non_exact_shape_without_echoing_it() {
        let scratch = Scratch::new("strict");
        scratch.install();
        let cases: Vec<(&str, Value)> = vec![
            ("extra field", json!({"extra": 1})),
            ("missing field", json!({"remove": "consumer"})),
            ("missing catalog", json!({"remove": "catalog"})),
            ("missing config", json!({"remove": "config"})),
            ("zero pid", json!({"pid": 0})),
            ("huge pid", json!({"pid": 2147483648_u64})),
            ("float pid", json!({"pid": 1.5})),
            ("string pid", json!({"pid": "4321"})),
            ("bad start", json!({"startUtc": "2026-12-08T06:33:23Z"})),
            ("relative catalog", json!({"catalog": r"models.json"})),
            ("parent config", json!({"config": r"D:\Codex\strata\..\models.json"})),
            ("foreign catalog", json!({"catalog": r"D:\Foreign\models.json"})),
            ("foreign config", json!({"config": r"D:\Foreign\strata.json"})),
            ("bad version", json!({"version": "../0.1.75.2"})),
            ("empty consumer", json!({"consumer": ""})),
            ("numeric end condition", json!({"endCondition": 7})),
        ];
        for (label, patch) in cases {
            let mut receipt = valid_receipt();
            receipt["catalog"] = json!(scratch.root().join("models.json").to_string_lossy());
            receipt["config"] = json!(scratch.root().join("strata-coder-uncensored-latest.json").to_string_lossy());
            for (key, value) in patch.as_object().unwrap() {
                if key == "remove" {
                    receipt.as_object_mut().unwrap().remove(value.as_str().unwrap());
                } else {
                    receipt[key] = value.clone();
                }
            }
            scratch.write_receipt(receipt);
            let error = read_owner_receipt(scratch.root()).unwrap_err();
            assert!(!error.is_empty(), "{label}");
            assert!(!error.contains("D:\\"), "{label} must not echo the receipt: {error}");
        }
        // A missing receipt and an oversized one are refused too.
        fs::remove_file(scratch.root().join("runtime").join("owner.json")).unwrap();
        assert!(read_owner_receipt(scratch.root()).is_err());
        let oversized = vec![b' '; MAX_RECEIPT_BYTES as usize + 1];
        fs::write(scratch.root().join("runtime").join("owner.json"), oversized).unwrap();
        assert!(read_owner_receipt(scratch.root()).is_err());
    }

    #[test]
    fn the_capability_is_conditional_without_a_verified_helper_or_receipt() {
        let mut state = State::injected(Err("bytes differ".into()), Ok(identity()));
        match state.availability(&status(), true) {
            Availability::Conditional(reason) => assert!(reason.starts_with("Conditional:"), "{reason}"),
            other => panic!("unexpected {other:?}"),
        }
        let mut state = State::injected(Ok(()), Err("receipt missing".into()));
        assert!(matches!(state.availability(&status(), true), Availability::Conditional(_)));
        let mut state = State::injected(Ok(()), Ok(identity()));
        assert!(matches!(state.availability(&status(), true), Availability::Ready(_)));
        // An undeclared controller is unavailable even with a perfect helper.
        let mut state = State::injected(Ok(()), Ok(identity()));
        let mut undeclared = status();
        undeclared.as_object_mut().unwrap().remove("strict_retirement");
        assert!(matches!(state.availability(&undeclared, true), Availability::Unavailable(_)));
    }

    /// A real file that always exists, so a `FinalPath` can be built in a test
    /// without touching any process or engine path.
    fn live_executable() -> PathBuf {
        FinalPath::resolve(&std::env::current_exe().expect("test executable"))
            .expect("the test executable resolves")
            .as_path()
            .to_path_buf()
    }

    fn trusted_script() -> FinalPath {
        FinalPath::resolve(&Path::new(env!("CARGO_MANIFEST_DIR")).join("Cargo.toml"))
            .expect("the fixture script resolves")
    }

    fn live_identity() -> Identity {
        Identity { executable: live_executable(), ..identity() }
    }

    fn controller_argv(identity: &Identity) -> Arguments {
        controller_argv_with(identity, None)
    }

    fn controller_argv_with(identity: &Identity, initial: Option<&str>) -> Arguments {
        let mut tokens = vec![
            identity.executable.to_string_lossy().into_owned(),
            "-B".into(),
            "-u".into(),
            trusted_script().as_path().to_string_lossy().into_owned(),
            "--catalog".into(),
            identity.config_token().expect("a Unicode catalog"),
        ];
        if let Some(model) = initial {
            tokens.extend(["--initial-model".into(), model.into()]);
        }
        Arguments::new(tokens)
    }

    /// The new owner a successful restart proves: same installation, new pid
    /// and creation time.
    fn restarted_identity() -> Identity {
        Identity {
            pid: PID + 1,
            start_utc: "2026-12-08T06:40:00.0000000Z".into(),
            created_100ns: receipt_ticks("2026-12-08T06:40:00.0000000Z").unwrap(),
            ..live_identity()
        }
    }

    fn present(identity: &Identity) -> ProcessObservation {
        ProcessObservation::Present(crate::engine_ownership::ProcessSnapshot {
            identity: crate::engine_ownership::ProcessIdentity::new(
                identity.pid,
                identity.created_100ns,
            ),
            executable: crate::engine_ownership::ExecutableObservation::Final(
                FinalPath::resolve(&identity.executable).expect("the fixture executable resolves"),
            ),
            arguments: None,
        })
    }

    fn restart_confirmation() -> Confirmation {
        Confirmation {
            identity: live_identity(),
            witness: status_witness(&status(), true).expect("witness"),
            action: ConfirmedAction::Restart,
        }
    }

    /// Records every port call in order and never touches a real service.
    struct FakeRestart {
        status: Result<Value, String>,
        receipt: Result<Identity, String>,
        helper: Result<(), String>,
        stop_outcome: StopOutcome,
        stop_observation: Option<RetirementObservation>,
        original_listener: ListenerObservation,
        before_serve: [SocketState; 3], // controller, backend, official
        serve: Result<(), String>,
        status_after: Result<Value, String>,
        receipt_after: [Result<Identity, String>; 2],
        listener_after: [ListenerObservation; 2],
        process_after: [ProcessObservation; 4],
        arguments: Result<Arguments, String>,
        arguments_after: [Result<Arguments, String>; 2],
        trusted_script: Result<FinalPath, String>,
        peers_after: [SocketState; 2], // backend, official
        calls: Vec<&'static str>,
    }

    impl FakeRestart {
        fn ready() -> Self {
            let replacement = restarted_identity();
            Self {
                status: Ok(status()),
                receipt: Ok(live_identity()),
                helper: Ok(()),
                stop_outcome: StopOutcome::Stopped { memory: MemoryState::Unproven },
                stop_observation: Some(retired()),
                original_listener: ListenerObservation::Bound(PID),
                before_serve: [SocketState::Refused; 3],
                serve: Ok(()),
                status_after: Ok(status()),
                receipt_after: [Ok(replacement.clone()), Ok(replacement.clone())],
                listener_after: std::array::from_fn(|_| ListenerObservation::Bound(replacement.pid)),
                process_after: std::array::from_fn(|_| present(&replacement)),
                arguments: Ok(controller_argv(&live_identity())),
                arguments_after: std::array::from_fn(|_| Ok(controller_argv(&replacement))),
                trusted_script: Ok(trusted_script()),
                peers_after: [SocketState::Refused; 2],
                calls: Vec::new(),
            }
        }

        fn count(&self, wanted: &str) -> usize {
            self.calls.iter().filter(|call| **call == wanted).count()
        }
    }

    impl RestartPorts for FakeRestart {
        fn status(&mut self) -> Result<Value, String> {
            if self.calls.contains(&"serve") {
                self.calls.push("status after Serve");
                return self.status_after.clone();
            }
            self.calls.push("status");
            self.status.clone()
        }

        fn receipt(&mut self) -> Result<Identity, String> {
            if self.calls.contains(&"serve") {
                let index = self.count("receipt after Serve");
                self.calls.push("receipt after Serve");
                return self.receipt_after[index].clone();
            }
            self.calls.push("receipt");
            self.receipt.clone()
        }

        fn helper(&mut self) -> Result<(), String> {
            self.calls.push("helper");
            self.helper.clone()
        }

        fn stop(
            &mut self,
            contract: &StopContract,
            identity: &Identity,
        ) -> (StopOutcome, Option<RetirementObservation>) {
            assert_eq!(contract.pid(), identity.pid);
            assert_eq!(contract.start_utc(), identity.start_utc);
            self.calls.push("stop");
            (self.stop_outcome.clone(), self.stop_observation.clone())
        }

        fn serve(&mut self) -> Result<(), String> {
            self.calls.push("serve");
            self.serve.clone()
        }

        fn process(&mut self, pid: u32) -> ProcessObservation {
            if self.calls.contains(&"serve") {
                assert_eq!(pid, PID + 1);
                let index = self.count("process after Serve");
                self.calls.push("process after Serve");
                return self.process_after[index].clone();
            }
            assert_eq!(pid, PID);
            self.calls.push("original process");
            present(&live_identity())
        }

        fn arguments(&mut self, pid: u32) -> Result<Arguments, String> {
            if self.calls.contains(&"serve") {
                assert_eq!(pid, PID + 1);
                let index = self.count("arguments after Serve");
                self.calls.push("arguments after Serve");
                return self.arguments_after[index].clone();
            }
            assert_eq!(pid, PID);
            self.calls.push("original arguments");
            self.arguments.clone()
        }

        fn trusted_script(&mut self) -> Result<FinalPath, String> {
            self.calls.push("trusted script");
            self.trusted_script.clone()
        }

        fn listener(&mut self, address: SocketAddr) -> ListenerObservation {
            assert_eq!(address, controller_address());
            if self.calls.contains(&"serve") {
                let index = self.count("listener after Serve");
                self.calls.push("listener after Serve");
                return self.listener_after[index].clone();
            }
            if self.calls.contains(&"stop") {
                self.calls.push("vacant listener");
                return ListenerObservation::Absent;
            }
            self.calls.push("original listener");
            self.original_listener.clone()
        }

        fn socket(&mut self, address: SocketAddr) -> SocketState {
            let (index, name, post_name) = match address.port() {
                8082 => (0, "8082 before Serve", None),
                19082 => (1, "19082 before Serve", Some("19082 after Serve")),
                8083 => (2, "8083 before Serve", Some("8083 after Serve")),
                _ => panic!("unexpected probe address {address}"),
            };
            if self.calls.contains(&"serve") {
                self.calls.push(post_name.expect("only peers are probed after Serve"));
                return self.peers_after[index - 1];
            }
            self.calls.push(name);
            if self.calls.contains(&"stop") {
                self.before_serve[index]
            } else {
                assert_ne!(index, 0, "8082 is still owned before Stop");
                SocketState::Refused
            }
        }
    }

    #[test]
    fn restart_is_a_separate_action_and_is_never_offered_for_a_loaded_controller() {
        let mut state = State::injected(Ok(()), Ok(identity()));
        let unloaded = state.availability(&status(), true);
        assert!(matches!(
            state.restart_availability(&unloaded),
            Availability::Ready(confirmation) if confirmation.action == ConfirmedAction::Restart
        ));
        // Every non-settled status propagates as unavailable, never as Ready.
        for changed in [
            json!({"loaded": true, "loaded_model": "requested-id"}),
            json!({"activity": {"in_flight": 2}}),
            json!({"transition": "loading"}),
            json!({"retiring": true}),
        ] {
            let mut value = status();
            for (key, field) in changed.as_object().unwrap() {
                value[key] = field.clone();
            }
            let stop = state.availability(&value, true);
            assert!(!matches!(state.restart_availability(&stop), Availability::Ready(_)), "{changed}");
        }
        // A Stop confirmation never authorizes a Restart.
        let mut ports = FakeRestart::ready();
        assert!(execute_restart(&confirmation(), &mut ports).is_err());
        assert!(ports.calls.is_empty());
    }

    #[test]
    fn restart_refuses_a_stale_identity_before_the_helper() {
        for (label, ports) in [
            ("a changed receipt", {
                let mut ports = FakeRestart::ready();
                ports.receipt = Ok(Identity { pid: 9999, ..live_identity() });
                ports
            }),
            ("a changed status", {
                let mut ports = FakeRestart::ready();
                ports.status = Ok(json!({"service":"strata","controller":1,"strict_retirement":1,
                    "loaded":false,"loaded_model":null,"transition":null,"retiring":false,
                    "activity":{"in_flight":1}}));
                ports
            }),
        ] {
            let mut ports = ports;
            let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(error.contains("Restart refused"), "{label}: {error}");
            assert_eq!(ports.count("stop"), 0, "{label}");
            assert_eq!(ports.count("serve"), 0, "{label}");
        }
    }

    #[test]
    fn restart_runs_exactly_one_explicit_serve_after_a_proven_stop() {
        let mut ports = FakeRestart::ready();
        let message = execute_restart(&restart_confirmation(), &mut ports).expect("restart");
        // Observed facts only: the app cannot prove which actor launched it.
        assert!(message.starts_with("New verified unloaded controller observed"), "{message}");
        assert!(message.contains("not proof that this action launched it"), "{message}");
        assert!(!message.contains("Shared controller restarted"), "{message}");
        assert!(message.contains("do not reserve ports or measure memory release"), "{message}");
        assert_eq!(ports.count("serve"), 1);
        assert_eq!(ports.count("stop"), 1);
        assert_eq!(ports.count("receipt after Serve"), 2);
        assert_eq!(ports.count("listener after Serve"), 2);
        assert_eq!(ports.count("process after Serve"), 4);
        assert_eq!(ports.count("arguments after Serve"), 2);
        assert_eq!(ports.count("trusted script"), 4);
        assert_eq!(ports.count("status after Serve"), 1);
    }

    #[test]
    fn restart_never_serves_after_a_stop_that_was_refused_failed_or_unproven() {
        let outcomes = [
            StopOutcome::Refused(Refusal::Contract("bad contract".into())),
            StopOutcome::HelperFailed(CommandExit {
                success: false,
                code: Some(1),
                detail: "the receipt changed; preserved".into(),
            }),
            StopOutcome::RetirementNotProven(RetirementObservation {
                endpoint: EndpointState::Answering("still there".into()),
                process: ProcessState::Retired,
                memory: MemoryState::Unproven,
            }),
            StopOutcome::RunFailed("could not spawn".into()),
        ];
        for outcome in outcomes {
            let mut ports = FakeRestart::ready();
            ports.stop_outcome = outcome.clone();
            let message = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(!message.starts_with("New verified unloaded controller observed"), "{message}");
            assert_eq!(ports.count("serve"), 0, "{outcome:?} must not serve");
            assert_eq!(ports.count("stop"), 1, "exactly one stop attempt");
            assert_eq!(ports.calls.last(), Some(&"stop"), "no checks toward Serve after failed Stop");
        }
        // A stop that reports success without a fresh observation is not a restart either.
        let mut ports = FakeRestart::ready();
        ports.stop_observation = None;
        let message = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
        assert!(message.contains("without a fresh retirement observation"), "{message}");
        assert_eq!(ports.count("serve"), 0);
    }

    #[test]
    fn restart_refuses_to_serve_when_a_port_or_the_official_peer_is_not_settled() {
        for (label, ports) in [
            ("a controller port", {
                let mut ports = FakeRestart::ready();
                ports.before_serve[0] = SocketState::Listening;
                ports
            }),
            ("an official peer", {
                let mut ports = FakeRestart::ready();
                ports.before_serve[2] = SocketState::Listening;
                ports
            }),
        ] {
            let mut ports = ports;
            let message = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(message.contains("did not attempt Serve"), "{label}: {message}");
            assert_eq!(ports.count("serve"), 0, "{label}");
        }
    }

    #[test]
    fn restart_is_never_reported_when_the_new_owner_or_status_is_not_proven() {
        let cases: [(&str, fn(&mut FakeRestart)); 5] = [
            ("still the old owner", |ports| ports.receipt_after[0] = Ok(live_identity())),
            ("a foreign owner", |ports| {
                ports.receipt_after[0] = Ok(Identity {
                    config: PathBuf::from(r"D:\Codex\strata\other.json"),
                    ..restarted_identity()
                })
            }),
            ("a loaded status", |ports| {
                ports.status_after = Ok(json!({"service":"strata","controller":1,"strict_retirement":1,
                    "loaded":true,"loaded_model":"requested-id","transition":null,"retiring":false,
                    "activity":{"in_flight":0}}))
            }),
            ("an incomplete status", |ports| {
                ports.status_after = Ok(json!({"service":"strata","controller":1}))
            }),
            ("an unreadable receipt", |ports| ports.receipt_after[0] = Err("missing".into())),
        ];
        for (label, change) in cases {
            let mut ports = FakeRestart::ready();
            change(&mut ports);
            let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(!error.contains("Shared controller restarted"), "{label}: {error}");
            assert!(error.contains("restart was not verified"), "{label}: {error}");
            assert_eq!(ports.count("serve"), 1, "{label}: the start already happened once");
        }
        // A failed Serve is never a restart either.
        let mut ports = FakeRestart::ready();
        ports.serve = Err("the launcher refused".into());
        let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
        assert!(error.contains("Restart was not verified"), "{error}");
        assert_eq!(ports.count("serve"), 1);
    }

    #[test]
    fn inaccessible_listener_ownership_disables_restart_and_refuses_before_stop() {
        let mut state = State::injected(Ok(()), Ok(identity()));
        if let CheckSource::Injected { ownership, .. } = &mut state.source {
            *ownership = Err("Windows TCP listener ownership is unavailable".into());
        }
        let stop = state.availability(&status(), true);
        assert!(matches!(
            state.restart_availability(&stop),
            Availability::Unavailable(reason) if reason.contains("ownership is unavailable")
        ));
        assert!(matches!(stop, Availability::Ready(_)));

        // Access can vanish after the UI offered Restart.
        let mut ports = FakeRestart::ready();
        ports.original_listener = ListenerObservation::Unknown("access denied".into());
        let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
        assert!(error.contains("refused before Stop"), "{error}");
        assert!(!ports.calls.contains(&"stop"));
        assert!(!ports.calls.contains(&"serve"));
    }

    #[test]
    fn a_receipt_and_valid_status_cannot_substitute_for_the_live_listener_owner() {
        let replacement = restarted_identity();
        let wrong_pid = present(&Identity { pid: replacement.pid + 1, ..replacement.clone() });
        let reused_pid = present(&Identity {
            created_100ns: replacement.created_100ns + START_TOLERANCE_TICKS + 1,
            ..replacement.clone()
        });
        let shifted_ticks = present(&Identity {
            created_100ns: replacement.created_100ns + 1,
            ..replacement.clone()
        });
        let cases: Vec<(&str, Box<dyn Fn(&mut FakeRestart)>, &str)> = vec![
            (
                "absent pid",
                Box::new(|ports| ports.process_after[0] = ProcessObservation::Absent),
                "not running",
            ),
            (
                "wrong pid",
                Box::new(move |ports| {
                    ports.process_after[0] = wrong_pid.clone();
                    ports.process_after[1] = wrong_pid.clone();
                }),
                "ID or creation time",
            ),
            (
                "reused pid",
                Box::new(move |ports| {
                    ports.process_after[0] = reused_pid.clone();
                    ports.process_after[1] = reused_pid.clone();
                }),
                "ID or creation time",
            ),
            (
                "foreign listener",
                Box::new(|ports| ports.listener_after[0] = ListenerObservation::Bound(PID + 9)),
                "a different process owns port 8082",
            ),
            (
                "ambiguous listener",
                Box::new(|ports| ports.listener_after[0] = ListenerObservation::Ambiguous),
                "single listener",
            ),
            (
                "changed between brackets, inside the receipt tolerance",
                Box::new(move |ports| {
                    ports.process_after[2] = shifted_ticks.clone();
                    ports.process_after[3] = shifted_ticks.clone();
                }),
                "changed during verification",
            ),
        ];
        for (label, change, reason) in cases {
            let mut ports = FakeRestart::ready();
            change(&mut ports);
            let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(error.contains(reason), "{label}: {error}");
            assert_eq!(ports.count("serve"), 1, "{label}");
        }
    }

    #[test]
    fn a_missing_wrong_or_duplicate_launch_binding_is_never_a_restart() {
        let tokens = vec![
            live_identity().executable.to_string_lossy().into_owned(),
            "-B".into(),
            "-u".into(),
            trusted_script().as_path().to_string_lossy().into_owned(),
            "--catalog".into(),
            live_identity().config_token().expect("a Unicode catalog"),
        ];
        let with = |change: fn(&mut Vec<String>)| {
            let mut value = tokens.clone();
            change(&mut value);
            Arguments::new(value)
        };
        let variants: Vec<(&str, Arguments)> = vec![
            ("missing catalog", Arguments::new(tokens[..4].to_vec())),
            ("wrong catalog", with(|value| value[5] = r"D:\Codex\strata\other.json".into())),
            ("duplicate catalog", with(|value| value.extend(["--catalog".into(), value[5].clone()]))),
            ("config flag instead", with(|value| value[4] = "--config".into())),
            ("missing unbuffered flag", with(|value| { value.remove(1); })),
        ];
        for (label, arguments) in variants {
            // Before Stop: the ownership proof must refuse, so no helper runs.
            let mut ports = FakeRestart::ready();
            ports.arguments = Ok(arguments.clone());
            let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(error.contains("refused before Stop"), "{label}: {error}");
            assert!(!ports.calls.contains(&"stop"), "{label} must not stop");
            assert!(!ports.calls.contains(&"serve"), "{label} must not serve");

            // After Serve: no restart claim even with a valid receipt and status.
            let mut ports = FakeRestart::ready();
            ports.arguments_after[0] = Ok(arguments);
            let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(error.contains("restart was not verified"), "{label}: {error}");
            assert_eq!(ports.count("serve"), 1, "{label}");
        }
    }

    #[test]
    fn an_unloaded_old_controller_may_carry_the_trailing_initial_model_but_its_replacement_may_not() {
        let arguments = controller_argv_with(&live_identity(), Some("model-a"));
        let mut ports = FakeRestart::ready();
        ports.arguments = Ok(arguments.clone());
        let message = execute_restart(&restart_confirmation(), &mut ports).expect("restart");
        assert!(message.starts_with("New verified unloaded controller observed"), "{message}");
        assert_eq!(ports.count("stop"), 1);

        // Both processes use the same launch paths; only the original may
        // keep the initial selection while unloaded.
        for index in 0..2 {
            let mut ports = FakeRestart::ready();
            ports.arguments = Ok(arguments.clone());
            ports.arguments_after[index] = Ok(arguments.clone());
            let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
            assert!(error.contains("restart was not verified"), "{error}");
            assert!(error.contains("--initial-model"), "{error}");
            assert_eq!(ports.count("stop"), 1);
            assert_eq!(ports.count("serve"), 1);
            assert_eq!(ports.count("status after Serve"), index);
        }
    }

    #[test]
    fn an_unreadable_command_line_keeps_restart_unavailable_before_stop() {
        let mut ports = FakeRestart::ready();
        ports.arguments = Err("access denied".into());
        let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
        assert!(error.contains("refused before Stop"), "{error}");
        assert!(error.contains("command line"), "{error}");
        assert!(!ports.calls.contains(&"stop"));
        assert!(!ports.calls.contains(&"serve"));
    }

    #[test]
    fn peers_that_appear_after_serve_prevent_a_restart_claim() {
        for (index, port) in [(0, 19082), (1, 8083)] {
            for state in [SocketState::Listening, SocketState::Unknown] {
                let mut ports = FakeRestart::ready();
                ports.peers_after[index] = state;
                let error = execute_restart(&restart_confirmation(), &mut ports).unwrap_err();
                assert!(error.contains(&format!("port {port}")), "{error}");
                assert_eq!(ports.count("serve"), 1);
                assert_eq!(ports.count(&format!("{port} before Serve")), 2);
                assert_eq!(ports.count(&format!("{port} after Serve")), 1);
            }
        }
    }
}
