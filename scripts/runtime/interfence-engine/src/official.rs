//! The official Strata engine: a second, local serve stack on port 8083.
//!
//! It is not the controller. The controller owns llama.cpp backends on 8082; this
//! engine is Strata's own `q4_lite` host and cannot be launched through it, so it
//! is presented as an explicit, separate endpoint the owner starts on purpose.

use super::*;
use std::collections::HashSet;
use std::path::Component;

pub(super) const BASE: &str = "http://127.0.0.1:8083";
const OFFICIAL_EXE: &str = "component:strata-q4-lite/strata-q4-lite";
const OFFICIAL_PORT: u64 = 8083;

/// One declared official engine family. A configuration may only start when its
/// `exe` names one of these components and a generated launcher for the same
/// component binds exactly that configuration. Adding a family is a declaration,
/// not a model-name branch: the launcher prefix, context option and model
/// argument are the engine's own contract.
struct OfficialComponent {
    exe: &'static str,
    launcher_prefixes: &'static [&'static str],
    context_flags: &'static [&'static str],
    model_flags: &'static [&'static str],
}

const OFFICIAL_COMPONENTS: &[OfficialComponent] = &[
    OfficialComponent {
        exe: OFFICIAL_EXE,
        launcher_prefixes: &["run-qwen4"],
        context_flags: &["--max-ctx"],
        model_flags: &["--model"],
    },
    // Inkling's component is its own engine (installed beside q4_lite); its
    // generated launcher and native-pack argument differ from Qwen's.
    OfficialComponent {
        exe: "component:strata-inkling",
        launcher_prefixes: &["run-inkling"],
        context_flags: &["--max-context"],
        model_flags: &["--native"],
    },
];

fn component_for(exe: &str) -> Option<&'static OfficialComponent> {
    OFFICIAL_COMPONENTS
        .iter()
        .find(|component| component.exe == exe)
}

fn is_declared_launcher(name: &str) -> bool {
    OFFICIAL_COMPONENTS.iter().any(|component| {
        name.ends_with(".bat")
            && component
                .launcher_prefixes
                .iter()
                .any(|prefix| name.starts_with(prefix))
    })
}

const BATCH_METACHARACTERS: &[char] = &['&', '|', '<', '>', '^', '%', '(', ')', '!'];
#[cfg(windows)]
const REPARSE_POINT: u32 = 0x400;

fn agent() -> ureq::Agent {
    ureq::AgentBuilder::new()
        .try_proxy_from_env(false)
        .redirects(0)
        .timeout_connect(Duration::from_secs(2))
        .timeout_read(Duration::from_secs(4))
        .build()
}

/// What was actually observed on the endpoint. Only `Refused` proves that
/// nothing is listening, and only that state may lead to a launch.
#[derive(Debug, PartialEq)]
enum Probe {
    Live(Vec<Value>),
    Refused,
    Occupied(String),
    Unknown(String),
}

fn refused(error: &ureq::Transport) -> bool {
    let mut source = std::error::Error::source(error);
    while let Some(cause) = source {
        if let Some(io) = cause.downcast_ref::<std::io::Error>() {
            return io.kind() == std::io::ErrorKind::ConnectionRefused;
        }
        source = std::error::Error::source(cause);
    }
    false
}

fn loopback_port(base: &str) -> Option<u16> {
    let rest = base.strip_prefix("http://")?;
    let (host, port) = rest.rsplit_once(':')?;
    (host == "127.0.0.1").then(|| port.parse().ok()).flatten()
}

/// `Some(true)` only for a positive refusal, `Some(false)` for a listener that
/// accepted the connection, `None` when the socket could not tell us.
/// `TcpStream::connect_timeout` maps a Windows refusal to `TimedOut`, so this
/// uses a plain loopback connect to observe the real socket error.
fn listener_observation(port: u16) -> Option<bool> {
    match std::net::TcpStream::connect(std::net::SocketAddr::from(([127, 0, 0, 1], port))) {
        Ok(_) => Some(false),
        Err(error) if error.kind() == std::io::ErrorKind::ConnectionRefused => Some(true),
        Err(_) => None,
    }
}

fn probe_at(base: &str) -> Probe {
    let response = agent()
        .request("GET", &format!("{base}/v1/models"))
        .set("Authorization", "Bearer local")
        .call();
    match response {
        Ok(response) => match response.into_json::<Value>() {
            Ok(value) => match value["data"].as_array() {
                Some(entries) => Probe::Live(entries.clone()),
                None => Probe::Occupied("it answered without a model list".into()),
            },
            Err(_) => Probe::Occupied("it answered with an unreadable model list".into()),
        },
        Err(ureq::Error::Status(code, _)) => Probe::Occupied(format!("it answered HTTP {code}")),
        Err(ureq::Error::Transport(error)) => {
            if refused(&error) {
                return Probe::Refused;
            }
            match loopback_port(base).and_then(listener_observation) {
                Some(true) => Probe::Refused,
                Some(false) => Probe::Occupied(
                    "a listener accepted a connection but the model request failed".into(),
                ),
                None => Probe::Unknown(format!("it did not answer: {error}")),
            }
        }
    }
}

fn loaded_from(entries: &[Value]) -> Option<&str> {
    entries
        .iter()
        .find(|entry| entry["status"]["value"].as_str() == Some("loaded"))
        .and_then(|entry| entry["id"].as_str())
}

pub(super) fn loaded_model(inventory: &Value) -> Option<&str> {
    loaded_from(inventory["models"].as_array()?)
}

/// `live`, `stopped`, `occupied` or `unknown`. `stopped` is claimed only after a
/// positive connection-refused observation.
pub(super) fn state(inventory: &Value) -> &str {
    inventory["state"]
        .as_str()
        .unwrap_or(if inventory.is_null() {
            "unknown"
        } else if inventory["up"].as_bool() == Some(true) {
            "live"
        } else {
            "stopped"
        })
}

pub(super) fn state_reason(inventory: &Value) -> Option<&str> {
    inventory["reason"]
        .as_str()
        .filter(|reason| !reason.is_empty())
}

/// `{"up": bool, "state": str, "models": [...], "installed": [...]}` for the UI.
/// Never an error: a stopped engine is a normal state, not a fault. Live entries
/// take precedence over an installed configuration with the same model name.
pub(super) fn inventory() -> Value {
    let installed = installed();
    match probe_at(BASE) {
        Probe::Live(models) => {
            json!({"up": true, "state": "live", "models": models, "installed": installed, "reason": null})
        }
        Probe::Refused => {
            json!({"up": false, "state": "stopped", "models": [], "installed": installed, "reason": null})
        }
        Probe::Occupied(reason) => {
            json!({"up": false, "state": "occupied", "models": [], "installed": installed, "reason": reason})
        }
        Probe::Unknown(reason) => {
            json!({"up": false, "state": "unknown", "models": [], "installed": installed, "reason": reason})
        }
    }
}

pub(super) fn models(inventory: &Value) -> Vec<Model> {
    let mut models = Vec::new();
    let mut live = HashSet::new();
    if let Some(entries) = inventory["models"].as_array() {
        for entry in entries {
            let Some(id) = entry["id"].as_str() else {
                continue;
            };
            let context = entry["max_model_len"]
                .as_u64()
                .or_else(|| entry["context_length"].as_u64())
                .unwrap_or(0);
            live.insert(id.to_string());
            models.push(model::official_model(id, context));
        }
    }
    if let Some(entries) = inventory["installed"].as_array() {
        for entry in entries {
            let Some(id) = entry["model"].as_str() else {
                continue;
            };
            if live.contains(id) {
                continue;
            }
            models.push(model::installed_official_model(entry));
        }
    }
    models
}

pub(super) fn is_official(id: &str) -> bool {
    id.starts_with("official:")
}

pub(super) fn bare(id: &str) -> &str {
    id.strip_prefix("official:").unwrap_or(id)
}

/// Why a selected official model cannot be started right now, or `None` when it
/// can. An already listening engine never gets a second process: if it holds a
/// different model the owner must stop it first.
pub(super) fn start_blocker(inventory: &Value, model: &Model) -> Option<String> {
    if !is_official(&model.id) {
        return None;
    }
    let requested = bare(&model.id);
    match state(inventory) {
        "occupied" | "unknown" => {
            return Some(format!(
                "The official engine endpoint is not verified: {}. Nothing will be started.",
                state_reason(inventory).unwrap_or("it may be occupied or unreachable")
            ))
        }
        _ => {}
    }
    if inventory["up"].as_bool() == Some(true) {
        return match loaded_model(inventory) {
            Some(loaded) if loaded == requested => None,
            Some(loaded) => Some(format!(
                "The official engine is already running with {loaded}. Stop it before starting {requested}; a second engine will not be started."
            )),
            None => Some(
                "The official engine is already listening but no model has reported Loaded. It will not be respawned; wait for it or stop it."
                    .to_string(),
            ),
        };
    }
    if model.cfg["startable"].as_bool() == Some(false) {
        return Some(
            model.cfg["unavailable"]
                .as_str()
                .filter(|reason| !reason.is_empty())
                .unwrap_or("This installed model does not map to the official engine launcher, so it cannot be started.")
                .to_string(),
        );
    }
    None
}

pub(super) enum StartDecision {
    AlreadyLoaded,
    Ready,
    Refused(String),
}

/// Synchronous preflight for the UI action. It reads the last snapshot only and
/// never touches the controller or the official engine.
pub(super) fn start_decision(inventory: &Value, model: &Model) -> StartDecision {
    if !is_official(&model.id) {
        return StartDecision::Ready;
    }
    if inventory["up"].as_bool() == Some(true) && loaded_model(inventory) == Some(bare(&model.id)) {
        return StartDecision::AlreadyLoaded;
    }
    match start_blocker(inventory, model) {
        Some(reason) => StartDecision::Refused(reason),
        None => StartDecision::Ready,
    }
}

fn is_reparse(metadata: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        metadata.file_attributes() & REPARSE_POINT != 0
    }
    #[cfg(not(windows))]
    {
        let _ = metadata;
        false
    }
}

fn real_dir(path: &Path) -> bool {
    fs::symlink_metadata(path)
        .map(|metadata| {
            metadata.file_type().is_dir()
                && !metadata.file_type().is_symlink()
                && !is_reparse(&metadata)
        })
        .unwrap_or(false)
}

fn contained(path: &Path, root: &Path) -> bool {
    match (path.canonicalize(), root.canonicalize()) {
        (Ok(path), Ok(root)) => path.starts_with(root),
        _ => false,
    }
}

fn owned_dir(path: &Path, root: &Path) -> bool {
    real_dir(path) && contained(path, root)
}

/// Compare two path components the way the running platform's filesystem does:
/// ASCII case-insensitively on Windows, exactly elsewhere.
fn same_component(left: Component<'_>, right: Component<'_>) -> bool {
    fn same_name(left: &std::ffi::OsStr, right: &std::ffi::OsStr) -> bool {
        #[cfg(windows)]
        {
            left.eq_ignore_ascii_case(right)
        }
        #[cfg(not(windows))]
        {
            left == right
        }
    }
    match (left, right) {
        (Component::Prefix(left), Component::Prefix(right)) => {
            same_name(left.as_os_str(), right.as_os_str())
        }
        (Component::RootDir, Component::RootDir) => true,
        (Component::CurDir, Component::CurDir) => true,
        (Component::Normal(left), Component::Normal(right)) => same_name(left, right),
        _ => false,
    }
}

/// Whether `path` is lexically at or below the plain absolute `root`.
fn below_root(path: &Path, root: &Path) -> bool {
    if !root.is_absolute()
        || root
            .components()
            .any(|component| matches!(component, Component::ParentDir))
    {
        return false;
    }
    let mut components = path.components();
    for root_component in root.components() {
        match components.next() {
            Some(component) if same_component(component, root_component) => {}
            _ => return false,
        }
    }
    true
}

/// Every prefix of `path`, from its volume or share anchor down to `path`
/// itself, or `None` when `path` is not a plain absolute path.
///
/// The anchor is `C:\` for a drive path and `\\server\share\` for a UNC path:
/// a drive-relative `C:dir` or a rooted `\dir` has no anchor and is refused.
/// `.` and `..` components are refused instead of collapsed, and device paths
/// are refused. Verbatim (`\\?\`) spellings keep their own prefix, so they
/// never mix with the normal spelling.
fn plain_prefixes(path: &Path) -> Option<Vec<PathBuf>> {
    if !path.is_absolute() {
        return None;
    }
    let mut components = path.components();
    let mut current = PathBuf::new();
    match components.next()? {
        Component::Prefix(prefix) => {
            #[cfg(windows)]
            {
                match prefix.kind() {
                    std::path::Prefix::Disk(_)
                    | std::path::Prefix::UNC(_, _)
                    | std::path::Prefix::VerbatimDisk(_)
                    | std::path::Prefix::VerbatimUNC(_, _) => {}
                    _ => return None,
                }
                current.push(prefix.as_os_str());
            }
            #[cfg(not(windows))]
            {
                let _ = prefix;
                return None;
            }
            match components.next()? {
                Component::RootDir => current.push(std::path::MAIN_SEPARATOR_STR),
                _ => return None,
            }
        }
        Component::RootDir => current.push(std::path::MAIN_SEPARATOR_STR),
        _ => return None,
    }
    let mut prefixes = vec![current.clone()];
    for component in components {
        let Component::Normal(name) = component else {
            return None;
        };
        current.push(name);
        prefixes.push(current.clone());
    }
    Some(prefixes)
}

/// Whether `path` is an absolute, existing, plain directory below `root`.
///
/// Every component of `path` from its volume or share anchor down is checked
/// with `is_plain` before any canonicalization: `is_plain` supplies the
/// per-component observation (a real directory: no symbolic link and no
/// reparse point). It is injectable so the ancestry rule can be tested where
/// creating links is not permitted. Canonical containment is only an
/// additional final check.
///
/// This is a point-in-time check. An ancestor can still be renamed or
/// re-pointed between it and the spawn, and there is no post-spawn working
/// directory verification.
fn owned_plain_dir_with(path: &Path, root: &Path, is_plain: &dyn Fn(&Path) -> bool) -> bool {
    if !below_root(path, root) {
        return false;
    }
    let Some(prefixes) = plain_prefixes(path) else {
        return false;
    };
    if !prefixes.iter().all(|prefix| is_plain(prefix)) {
        return false;
    }
    contained(path, root)
}

fn owned_plain_dir(path: &Path, root: &Path) -> bool {
    owned_plain_dir_with(path, root, &|candidate| real_dir(candidate))
}

fn owned_regular_file(path: &Path, root: &Path) -> bool {
    let Ok(metadata) = fs::symlink_metadata(path) else {
        return false;
    };
    if !metadata.file_type().is_file() || metadata.file_type().is_symlink() || is_reparse(&metadata)
    {
        return false;
    }
    contained(path, root)
}

/// Every declared generated launcher in `candidate-*\control\`, paired with the
/// engine component its name declares. Resolved, never hard-coded; discovery
/// reads files only and never widens the launch authority.
fn launchers_in(root: &Path) -> Vec<(PathBuf, &'static OfficialComponent)> {
    let mut found = Vec::new();
    for entry in fs::read_dir(root).into_iter().flatten().flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if !name.starts_with("candidate-") {
            continue;
        }
        let control = entry.path().join("control");
        let Ok(files) = fs::read_dir(&control) else {
            continue;
        };
        for file in files.flatten() {
            let file_name = file.file_name().to_string_lossy().to_string();
            if !is_declared_launcher(&file_name) {
                continue;
            }
            let Some(component) = OFFICIAL_COMPONENTS.iter().find(|component| {
                component
                    .launcher_prefixes
                    .iter()
                    .any(|prefix| file_name.starts_with(prefix))
            }) else {
                continue;
            };
            found.push((file.path(), component));
        }
    }
    found.sort_by(|left, right| left.0.cmp(&right.0));
    found
}

fn tokenize(line: &str) -> Option<Vec<String>> {
    let mut tokens = Vec::new();
    let mut current = String::new();
    let mut quoted = false;
    let mut started = false;
    for character in line.chars() {
        match character {
            '"' => {
                quoted = !quoted;
                started = true;
            }
            value if value.is_whitespace() && !quoted => {
                if started {
                    tokens.push(std::mem::take(&mut current));
                    started = false;
                }
            }
            value => {
                current.push(value);
                started = true;
            }
        }
    }
    if quoted {
        return None;
    }
    if started {
        tokens.push(current);
    }
    Some(tokens)
}

fn file_name_is(path: &Path, name: &str) -> bool {
    path.file_name()
        .and_then(|value| value.to_str())
        .is_some_and(|value| value.eq_ignore_ascii_case(name))
}

fn parse_server_launch(tokens: &[String], root: &Path) -> Result<PathBuf, String> {
    if tokens.len() < 2 {
        return Err("the server launch command is incomplete".into());
    }
    let executable = PathBuf::from(&tokens[0]);
    let server = PathBuf::from(&tokens[1]);
    if !executable.is_absolute() || !server.is_absolute() {
        return Err("the server launch paths must be absolute".into());
    }
    if !file_name_is(&executable, "python.exe") {
        return Err("the server launch executable is not python.exe".into());
    }
    if !file_name_is(&server, "server.py")
        || !server
            .parent()
            .and_then(Path::file_name)
            .is_some_and(|name| name.eq_ignore_ascii_case("serve"))
    {
        return Err("the server launch does not run serve\\server.py".into());
    }
    if !owned_regular_file(&executable, root) || !owned_regular_file(&server, root) {
        return Err("the server launch executable or script is not an owned regular file".into());
    }
    let arguments = &tokens[2..];
    // `--open` is a benign valueless flag the generated launcher may add; it is
    // removed before pairing options with values and grants nothing.
    let mut options: Vec<&String> = Vec::new();
    let mut opens = 0;
    for token in arguments {
        if token == "--open" {
            opens += 1;
            continue;
        }
        options.push(token);
    }
    if opens > 1 {
        return Err("the server launch repeats --open".into());
    }
    if options.len() % 2 != 0 {
        return Err("the server launch has an incomplete option".into());
    }
    let mut engine: Option<String> = None;
    let mut config: Option<PathBuf> = None;
    let mut port: Option<String> = None;
    for pair in options.chunks(2) {
        let value = &pair[1];
        match pair[0].to_ascii_lowercase().as_str() {
            "--engine" => {
                if engine.replace(value.to_string()).is_some() {
                    return Err("the server launch repeats --engine".into());
                }
            }
            "--config" => {
                if config.replace(PathBuf::from(value)).is_some() {
                    return Err("the server launch repeats --config".into());
                }
            }
            "--port" => {
                if port.replace(value.to_string()).is_some() {
                    return Err("the server launch repeats --port".into());
                }
            }
            option => {
                return Err(format!(
                    "the server launch has an unsupported option {option}"
                ))
            }
        }
    }
    if engine.as_deref() != Some("strata") {
        return Err("the server launch engine is not strata".into());
    }
    if port.as_deref().and_then(|value| value.parse::<u64>().ok()) != Some(OFFICIAL_PORT) {
        return Err(format!("the server launch port is not {OFFICIAL_PORT}"));
    }
    let config = config.ok_or_else(|| "the server launch has no --config".to_string())?;
    if !config.is_absolute() {
        return Err("the server launch --config must be absolute".into());
    }
    Ok(config)
}

/// Authenticate the documented generated batch launcher. Only its exact
/// recognized lines are allowed; every other line must be the one server launch
/// command. Echo lines, `--config` in comments or titles, role mismatches,
/// duplicate commands and unknown options are declined instead of partially
/// trusted. Nothing is executed.
fn launcher_config(text: &str, root: &Path) -> Result<PathBuf, String> {
    let mut launch = None;
    for line in text.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        // Metacharacters are checked before comment handling: cmd.exe still
        // treats `&`, `|` and the rest as command delimiters on a `rem`,
        // `@rem` or `::` line, so a comment is never trusted as inert.
        let Some(tokens) = tokenize(trimmed) else {
            return Err("a launcher line has an unbalanced quote".into());
        };
        if tokens.is_empty() {
            continue;
        }
        if tokens.iter().any(|token| {
            token
                .chars()
                .any(|character| BATCH_METACHARACTERS.contains(&character))
        }) {
            return Err("the launcher contains batch metacharacters".into());
        }
        let lower = trimmed.to_ascii_lowercase();
        if lower == "rem"
            || lower.starts_with("rem ")
            || lower.starts_with("::")
            || lower == "@rem"
            || lower.starts_with("@rem ")
        {
            continue;
        }
        let first = tokens[0].to_ascii_lowercase();
        // `cd /d` is executable, not inert: it changes the effective working
        // directory before the server starts. Only an absolute, existing,
        // owned plain directory is accepted.
        if first == "cd" && tokens.len() == 3 && tokens[1].eq_ignore_ascii_case("/d") {
            if !owned_plain_dir(Path::new(&tokens[2]), root) {
                return Err("the launcher cd /d target is not an owned plain directory".into());
            }
            continue;
        }
        if (first == "@echo" && tokens.len() == 2 && tokens[1].eq_ignore_ascii_case("off"))
            || first == "title"
            || (first == "if"
                && tokens.len() == 4
                && tokens[1].eq_ignore_ascii_case("errorlevel")
                && tokens[2] == "1"
                && tokens[3].eq_ignore_ascii_case("pause"))
        {
            continue;
        }
        if launch.is_some() {
            return Err("more than one server launch command".into());
        }
        launch = Some(parse_server_launch(&tokens, root)?);
    }
    launch.ok_or_else(|| "no supported server launch command".to_string())
}

fn same_path(left: &Path, right: &Path) -> bool {
    fn normalized(path: &Path) -> String {
        path.canonicalize()
            .unwrap_or_else(|_| path.to_path_buf())
            .to_string_lossy()
            .to_lowercase()
            .replace('/', "\\")
    }
    normalized(left) == normalized(right)
}

struct InstalledEntry {
    candidate: String,
    config: PathBuf,
    model: String,
    context: u64,
    startable: bool,
    launcher: Option<PathBuf>,
    unavailable: Option<String>,
}

/// Installed official-engine configurations read from
/// `candidate-*\control\strata-*.json`. Only a declared engine component's own
/// schema is accepted (its executable component and port), never a model name.
/// Discovery reads files only; it starts no process.
fn installed_from(root: &Path) -> Vec<Value> {
    let mut launchers: Vec<(PathBuf, &'static OfficialComponent, Result<PathBuf, String>)> =
        Vec::new();
    for (path, component) in launchers_in(root) {
        if !owned_regular_file(&path, root) {
            continue;
        }
        let Ok(text) = fs::read_to_string(&path) else {
            continue;
        };
        let binding = launcher_config(&text, root);
        launchers.push((path, component, binding));
    }
    let mut entries: Vec<InstalledEntry> = Vec::new();
    let Ok(candidates) = fs::read_dir(root) else {
        return Vec::new();
    };
    for candidate in candidates.flatten() {
        let candidate_name = candidate.file_name().to_string_lossy().to_string();
        if !candidate_name.starts_with("candidate-") {
            continue;
        }
        let candidate_path = candidate.path();
        let control = candidate_path.join("control");
        if !owned_dir(&control, root) {
            continue;
        }
        let Ok(files) = fs::read_dir(&control) else {
            continue;
        };
        for file in files.flatten() {
            let file_name = file.file_name().to_string_lossy().to_string();
            if !file_name.starts_with("strata-") || !file_name.ends_with(".json") {
                continue;
            }
            let config = file.path();
            if !owned_regular_file(&config, root) {
                continue;
            }
            let Ok(text) = fs::read_to_string(&config) else {
                continue;
            };
            let Ok(cfg) = serde_json::from_str::<Value>(&text) else {
                continue;
            };
            let Some(component) = cfg["exe"].as_str().and_then(component_for) else {
                continue;
            };
            if cfg["port"].as_u64() != Some(OFFICIAL_PORT) {
                continue;
            }
            let Some(model) = cfg["model_name"]
                .as_str()
                .map(str::trim)
                .filter(|name| !name.is_empty())
            else {
                continue;
            };
            let Some(args) = cfg["args"].as_array() else {
                continue;
            };
            let has_model_arg = args.windows(2).any(|pair| {
                pair[0]
                    .as_str()
                    .is_some_and(|flag| component.model_flags.contains(&flag))
                    && pair[1].as_str().is_some_and(|value| !value.is_empty())
            });
            if !has_model_arg {
                continue;
            }
            let context = args
                .windows(2)
                .find(|pair| {
                    pair[0]
                        .as_str()
                        .is_some_and(|flag| component.context_flags.contains(&flag))
                })
                .and_then(|pair| pair[1].as_str())
                .and_then(|value| value.parse::<u64>().ok())
                .unwrap_or(0);
            let matching: Vec<&(PathBuf, &'static OfficialComponent, Result<PathBuf, String>)> =
                launchers
                    .iter()
                    .filter(|(_, declared, _)| declared.exe == component.exe)
                    .collect();
            let exact = matching
                .iter()
                .find_map(|(path, _, binding)| match binding {
                    Ok(bound) if same_path(bound, &config) => Some(path.clone()),
                    _ => None,
                });
            let (startable, launcher, unavailable) = if let Some(path) = exact {
                (true, Some(path), None)
            } else if matching.is_empty() {
                (
                    false,
                    None,
                    Some(format!(
                        "No regular official engine launcher for {} was found in the candidate-* control folders, so this model cannot be started.",
                        component.exe
                    )),
                )
            } else if let Some(reason) = matching.iter().find_map(|(_, _, binding)| match binding {
                Err(reason) => Some(reason.clone()),
                Ok(_) => None,
            }) {
                (
                    false,
                    None,
                    Some(format!(
                        "The official engine launcher is ambiguous or unsupported ({reason}), so it cannot start this model."
                    )),
                )
            } else {
                let bound = matching
                    .iter()
                    .find_map(|(_, _, binding)| binding.as_ref().ok());
                (
                    false,
                    None,
                    Some(format!(
                        "The official engine launcher binds {}, not this configuration, so it cannot start this model.",
                        bound.map(|path| path.display().to_string()).unwrap_or_default()
                    )),
                )
            };
            entries.push(InstalledEntry {
                candidate: candidate_name.clone(),
                config,
                model: model.to_string(),
                context,
                startable,
                launcher,
                unavailable,
            });
        }
    }
    // Newest candidate first, then prefer the entry the existing launcher can
    // actually start, then keep one row per model name.
    entries.sort_by(|a, b| {
        b.candidate
            .cmp(&a.candidate)
            .then_with(|| b.config.cmp(&a.config))
    });
    entries.sort_by_key(|entry| !entry.startable);
    let mut seen = HashSet::new();
    entries
        .into_iter()
        .filter(|entry| seen.insert(entry.model.to_lowercase()))
        .map(|entry| {
            json!({
                "model": entry.model,
                "context": entry.context,
                "config": entry.config.to_string_lossy().to_string(),
                "startable": entry.startable,
                "launcher": entry.launcher.as_ref().map(|path| path.to_string_lossy().to_string()),
                "unavailable": entry.unavailable,
            })
        })
        .collect()
}

fn installed() -> Vec<Value> {
    installed_from(Path::new(ROOT))
}

/// Re-read the exact paths verified during discovery. It never selects another
/// launcher, and it refuses if the binding or the named model changed. The
/// returned `--model` value is the exact identity a launch plan carries forward.
fn verify_launch_target(
    name: &str,
    config: &Path,
    launcher: &Path,
    root: &Path,
) -> Result<String, String> {
    if !owned_regular_file(config, root) {
        return Err("The installed configuration is no longer a regular file under the owned runtime; nothing was started.".into());
    }
    if !owned_regular_file(launcher, root) {
        return Err("The verified launcher is no longer a regular file under the owned runtime; nothing was started.".into());
    }
    let text = fs::read_to_string(config).map_err(|_| {
        "The installed configuration could not be read; nothing was started.".to_string()
    })?;
    let cfg: Value = serde_json::from_str(&text).map_err(|_| {
        "The installed configuration is malformed; nothing was started.".to_string()
    })?;
    let Some(component) = cfg["exe"].as_str().and_then(component_for) else {
        return Err(
            "The installed configuration's executable component changed; nothing was started."
                .into(),
        );
    };
    if cfg["port"].as_u64() != Some(OFFICIAL_PORT) {
        return Err("The installed configuration's port changed; nothing was started.".into());
    }
    let model_arg = cfg["args"]
        .as_array()
        .and_then(|args| {
            args.windows(2).find(|pair| {
                pair[0]
                    .as_str()
                    .is_some_and(|flag| component.model_flags.contains(&flag))
            })
        })
        .and_then(|pair| pair[1].as_str())
        .filter(|value| !value.is_empty())
        .ok_or_else(|| {
            "The installed configuration no longer has its model argument; nothing was started."
                .to_string()
        })?;
    if cfg["model_name"].as_str() != Some(name) {
        return Err(format!(
            "The installed configuration no longer names {name}; nothing was started."
        ));
    }
    let launcher_text = fs::read_to_string(launcher)
        .map_err(|_| "The verified launcher could not be read; nothing was started.".to_string())?;
    let bound = launcher_config(&launcher_text, root).map_err(|reason| {
        format!(
            "The verified launcher is ambiguous or unsupported ({reason}); nothing was started."
        )
    })?;
    if !same_path(&bound, config) {
        return Err(
            "The verified launcher no longer binds this configuration; nothing was started.".into(),
        );
    }
    Ok(model_arg.to_string())
}

fn wait_loaded(name: &str, timeout: Duration, launched: bool) -> Result<(), String> {
    let started = Instant::now();
    loop {
        match probe_at(BASE) {
            Probe::Live(entries) => match loaded_from(&entries) {
                Some(loaded) if loaded == name => return Ok(()),
                Some(other) => {
                    return Err(format!(
                        "The official engine reported {other} as Loaded instead of {name}. No further launch was attempted."
                    ))
                }
                None => {}
            },
            Probe::Occupied(reason) => {
                return Err(format!(
                    "The official engine could not be verified while waiting for {name}: {reason}."
                ))
            }
            Probe::Refused | Probe::Unknown(_) => {}
        }
        if started.elapsed() >= timeout {
            return Err(if launched {
                format!(
                    "The official engine did not report {name} as Loaded within {} seconds. Check its log and the RAM guard.",
                    timeout.as_secs()
                )
            } else {
                format!(
                    "The official engine was already listening but did not report {name} as Loaded within {} seconds. No second engine was started.",
                    timeout.as_secs()
                )
            });
        }
        thread::sleep(Duration::from_secs(2));
    }
}

#[derive(Clone)]
pub(super) struct LaunchPlan {
    name: String,
    config: PathBuf,
    launcher: PathBuf,
    model_arg: String,
}

pub(super) enum FreshStart {
    AlreadyLoaded,
    Launch(LaunchPlan),
}

fn resolve_launch_plan(requested: Option<&str>, root: &Path) -> Result<LaunchPlan, String> {
    let installed = installed_from(root);
    let entry = match requested {
        Some(name) => {
            let Some(entry) = installed
                .iter()
                .find(|entry| entry["model"].as_str() == Some(name))
            else {
                return Err(format!("No installed official engine configuration for {name} was found; nothing was started."));
            };
            if entry["startable"].as_bool() != Some(true) {
                let reason = entry["unavailable"]
                    .as_str()
                    .unwrap_or("It does not map to the official engine launcher.");
                return Err(format!(
                    "Cannot start {name}: {reason} Nothing was started."
                ));
            }
            entry
        }
        None => {
            let startable: Vec<&Value> = installed
                .iter()
                .filter(|entry| entry["startable"].as_bool() == Some(true))
                .collect();
            match startable.as_slice() {
                [entry] => *entry,
                [] => return Err("No installed official engine configuration maps to the launcher; nothing was started.".to_string()),
                _ => return Err("More than one installed official engine configuration maps to the launcher; choose a specific model instead.".to_string()),
            }
        }
    };
    let name = entry["model"]
        .as_str()
        .ok_or_else(|| "The installed model name is missing; nothing was started.".to_string())?
        .to_string();
    let config = entry["config"].as_str().map(PathBuf::from).ok_or_else(|| {
        "The installed configuration path is missing; nothing was started.".to_string()
    })?;
    let launcher = entry["launcher"]
        .as_str()
        .map(PathBuf::from)
        .ok_or_else(|| "The verified launcher path is missing; nothing was started.".to_string())?;
    let model_arg = verify_launch_target(&name, &config, &launcher, root)?;
    Ok(LaunchPlan {
        name,
        config,
        launcher,
        model_arg,
    })
}

/// Fresh worker-side observation. It reads the endpoint and the exact installed
/// mapping again; only a positive refusal with a fully verified plan may lead to
/// touching the controller.
fn fresh_start_from(
    root: &Path,
    requested: Option<&str>,
    probe: Probe,
) -> Result<FreshStart, String> {
    match probe {
        Probe::Live(entries) => match loaded_from(&entries) {
            Some(loaded) if requested.is_none() || requested == Some(loaded) => Ok(FreshStart::AlreadyLoaded),
            Some(other) => Err(format!(
                "The official engine is already running with {other}. Stop it before starting {}; no second engine was started.",
                requested.unwrap_or("another model")
            )),
            None => Err("The official engine is listening but no model has reported Loaded. No controller model was unloaded and no second engine was started.".to_string()),
        },
        Probe::Occupied(reason) => Err(format!(
            "Port 8083 answered but could not be verified as the official engine: {reason}. No engine was started."
        )),
        Probe::Unknown(reason) => Err(format!("The state of port 8083 is unknown: {reason}. No engine was started.")),
        Probe::Refused => resolve_launch_plan(requested, root).map(FreshStart::Launch),
    }
}

pub(super) fn fresh_start(requested: Option<&str>) -> Result<FreshStart, String> {
    fresh_start_from(Path::new(ROOT), requested, probe_at(BASE))
}

/// Positive availability check for a caller that is about to touch the
/// controller. Only a connection-refused observation proves the official
/// endpoint is free; anything that answered, or could not be classified, is
/// refused because this app has no managed stop for the official engine.
pub(super) fn require_stopped() -> Result<(), String> {
    require_stopped_from(probe_at(BASE))
}

fn require_stopped_from(probe: Probe) -> Result<(), String> {
    match probe {
        Probe::Refused => Ok(()),
        Probe::Live(entries) => Err(format!(
            "The official engine is already serving{}. Stop it from its own owner before loading through the shared controller; it is not stopped or unloaded automatically.",
            loaded_from(&entries).map(|name| format!(" {name}")).unwrap_or_default()
        )),
        Probe::Occupied(reason) => Err(format!(
            "Port 8083 answered but could not be verified as the official engine: {reason}. Stop its owner explicitly before loading through the shared controller; nothing was stopped automatically."
        )),
        Probe::Unknown(reason) => Err(format!(
            "The state of port 8083 is unknown: {reason}. Refusing to touch the shared controller while the official engine cannot be ruled out; nothing was stopped automatically."
        )),
    }
}

/// Final immutable identity check, fresh refusal observation and spawn. The
/// plan's exact model argument must still be the one on disk.
fn verify_plan(plan: &LaunchPlan, root: &Path) -> Result<(), String> {
    verify_plan_with(plan, root, &|candidate| real_dir(candidate))
}

fn verify_plan_with(
    plan: &LaunchPlan,
    root: &Path,
    is_plain: &dyn Fn(&Path) -> bool,
) -> Result<(), String> {
    let model_arg = verify_launch_target(&plan.name, &plan.config, &plan.launcher, root)?;
    if model_arg != plan.model_arg {
        return Err("The installed configuration's --model argument changed after preflight; nothing was started.".into());
    }
    // The process starts in the launcher's directory; start_plan uses exactly
    // this expression for current_dir. A `cd /d` line is checked separately
    // when the launcher is parsed.
    let working_directory = plan.launcher.parent().unwrap_or_else(|| Path::new(ROOT));
    if !owned_plain_dir_with(working_directory, root, is_plain) {
        return Err("The official engine launcher directory is not an owned plain directory; nothing was started.".into());
    }
    Ok(())
}

pub(super) fn start_plan(plan: LaunchPlan) -> Result<String, String> {
    verify_plan(&plan, Path::new(ROOT))?;
    match probe_at(BASE) {
        Probe::Refused => {}
        Probe::Live(entries) => {
            return if loaded_from(&entries) == Some(plan.name.as_str()) {
                Ok(format!(
                    "The official engine is already running with {}.",
                    plan.name
                ))
            } else {
                Err("The official engine began answering before launch with a different model state; no second engine was started.".to_string())
            }
        }
        Probe::Occupied(reason) => {
            return Err(format!(
                "Port 8083 became occupied before launch: {reason}. No engine was started."
            ))
        }
        Probe::Unknown(reason) => {
            return Err(format!(
                "Port 8083 became uncertain before launch: {reason}. No engine was started."
            ))
        }
    }
    std::process::Command::new(r"C:\Windows\System32\cmd.exe")
        .arg("/c")
        .arg(&plan.launcher)
        .current_dir(plan.launcher.parent().unwrap_or_else(|| Path::new(ROOT)))
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .creation_flags(0x08000000)
        .spawn()
        .map_err(|_| "Could not start the official engine launcher.".to_string())?;
    wait_loaded(&plan.name, Duration::from_secs(180), true)?;
    Ok(format!(
        "Official engine started with {}. The model is ready for inference.",
        plan.name
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn write(path: &Path, value: &str) {
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).unwrap();
        }
        fs::write(path, value).unwrap();
    }

    /// The documented generated launcher: python.exe runs serve\server.py with
    /// exactly --engine strata, --config <file> and --port 8083.
    fn supported_launcher(config: &Path) -> String {
        let control = config.parent().unwrap();
        let python = control.join("python").join("python.exe");
        let server = control.join("serve").join("server.py");
        write(&python, "");
        write(&server, "");
        format!(
            "@echo off\r\ntitle Strata fixture\r\ncd /d \"{}\"\r\n\"{}\" \"{}\" \"--engine\" \"strata\" \"--config\" \"{}\" \"--port\" \"8083\"\r\nif errorlevel 1 pause\r\n",
            control.display(),
            python.display(),
            server.display(),
            config.display()
        )
    }

    /// The supported launcher with its `cd /d` line redirected to `target`.
    fn launcher_with_cd(config: &Path, target: &Path) -> String {
        let control = config.parent().unwrap();
        supported_launcher(config).replace(
            &format!("cd /d \"{}\"", control.display()),
            &format!("cd /d \"{}\"", target.display()),
        )
    }

    fn serve_once(response: &'static str) -> (String, thread::JoinHandle<()>) {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let address = listener.local_addr().unwrap();
        let handle = thread::spawn(move || {
            if let Ok((mut stream, _)) = listener.accept() {
                let mut buffer = [0_u8; 2048];
                let _ = stream.read(&mut buffer);
                let _ = stream.write_all(response.as_bytes());
            }
        });
        (format!("http://{address}"), handle)
    }

    #[test]
    fn official_ids_are_namespaced_and_reversible() {
        assert!(is_official("official:qwen4-35b-a3b-compact"));
        assert!(!is_official("qwen4"));
        assert_eq!(bare("official:qwen4"), "qwen4");
        assert_eq!(bare("qwen4"), "qwen4");
    }

    #[test]
    fn a_stopped_engine_yields_no_models_rather_than_an_error() {
        let empty = json!({"up": false, "state": "stopped", "models": [], "installed": []});
        assert!(models(&empty).is_empty());
        assert_eq!(loaded_model(&empty), None);
    }

    #[test]
    fn inventory_maps_context_and_reports_the_loaded_model() {
        let inventory = json!({"up": true, "state": "live", "models": [{
            "id": "qwen4-35b-a3b-compact",
            "max_model_len": 131072,
            "status": {"value": "loaded"}
        }], "installed": []});
        let built = models(&inventory);
        assert_eq!(built.len(), 1);
        assert_eq!(built[0].id, "official:qwen4-35b-a3b-compact");
        assert_eq!(built[0].context, "131072");
        assert_eq!(built[0].engine, "Strata engine");
        assert_eq!(loaded_model(&inventory), Some("qwen4-35b-a3b-compact"));
    }

    #[test]
    fn down_inventory_keeps_installed_rows_visible_and_live_empty_is_not_loaded() {
        let installed = json!([{
            "model": "installed-model",
            "context": 131072,
            "config": "strata-installed-model.json",
            "startable": true,
            "launcher": "run-qwen4-installed-model.bat",
            "unavailable": null
        }]);
        let down = json!({"up": false, "state": "stopped", "models": [], "installed": installed, "reason": null});
        let built = models(&down);
        assert_eq!(built.len(), 1);
        assert_eq!(built[0].id, "official:installed-model");
        assert_eq!(built[0].context, "131072");
        assert_eq!(loaded_model(&down), None);
        assert!(start_blocker(&down, &built[0]).is_none());

        // A listening engine that answers 200 with an empty list is not Loaded.
        let empty = json!({"up": true, "state": "live", "models": [], "installed": installed, "reason": null});
        assert_eq!(loaded_model(&empty), None);
        assert_eq!(models(&empty).len(), 1);

        // Live status overlays the installed row with the same model name.
        let live = json!({"up": true, "state": "live", "models": [{
            "id": "installed-model",
            "max_model_len": 131072,
            "status": {"value": "loaded"}
        }], "installed": installed, "reason": null});
        let built = models(&live);
        assert_eq!(built.len(), 1);
        assert_eq!(built[0].id, "official:installed-model");
        assert_eq!(built[0].cfg["live"].as_bool(), Some(true));
        assert_eq!(loaded_model(&live), Some("installed-model"));
        assert!(start_blocker(&live, &built[0]).is_none());

        // A different loaded model blocks a second start instead of respawning.
        let other = json!({"up": true, "state": "live", "models": [{
            "id": "other-model",
            "status": {"value": "loaded"}
        }], "installed": installed, "reason": null});
        let built = models(&other);
        let row = built
            .iter()
            .find(|model| model.id == "official:installed-model")
            .unwrap();
        assert!(start_blocker(&other, row)
            .unwrap()
            .contains("already running with other-model"));

        // An unverified endpoint is not presented as stopped and cannot start.
        let unverified = json!({"up": false, "state": "occupied", "models": [], "installed": installed, "reason": "it answered HTTP 401"});
        let built = models(&unverified);
        assert!(start_blocker(&unverified, &built[0])
            .unwrap()
            .contains("not verified"));
    }

    #[test]
    fn probe_separates_refused_from_occupied_auth_malformed_and_live_empty() {
        let closed = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let address = closed.local_addr().unwrap();
        drop(closed);
        assert_eq!(probe_at(&format!("http://{address}")), Probe::Refused);

        let (base, handle) = serve_once(
            "HTTP/1.1 401 Unauthorized\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
        );
        match probe_at(&base) {
            Probe::Occupied(reason) => assert!(reason.contains("401"), "{reason}"),
            other => panic!("expected an occupied endpoint, got {other:?}"),
        }
        handle.join().unwrap();

        let (base, handle) =
            serve_once("HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nnotjs");
        match probe_at(&base) {
            Probe::Occupied(reason) => assert!(reason.contains("unreadable"), "{reason}"),
            other => panic!("expected a malformed response to be occupied, got {other:?}"),
        }
        handle.join().unwrap();

        let (base, handle) = serve_once(
            "HTTP/1.1 200 OK\r\nContent-Length: 11\r\nConnection: close\r\n\r\n{\"data\":[]}",
        );
        assert_eq!(probe_at(&base), Probe::Live(Vec::new()));
        handle.join().unwrap();
    }

    #[test]
    fn installed_discovery_reads_only_the_official_engine_schema_and_dedupes() {
        let root = std::env::temp_dir().join(format!(
            "interfence-official-discovery-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&root);
        let first = root.join("candidate-0.1");
        let second = root.join("candidate-0.2");
        let config = first.join("control/strata-fixture-model.json");
        write(
            &config,
            &json!({
                "exe": "component:strata-q4-lite/strata-q4-lite",
                "port": 8083,
                "model_name": "fixture-model",
                "args": ["--model", "weights.strata", "--max-ctx", "4096"]
            })
            .to_string(),
        );
        write(
            &first.join("control/run-qwen4-fixture.bat"),
            &supported_launcher(&config),
        );
        // Newer duplicate without a launcher: the startable entry must win.
        write(
            &second.join("control/strata-fixture-model.json"),
            &json!({
                "exe": "component:strata-q4-lite/strata-q4-lite",
                "port": 8083,
                "model_name": "fixture-model",
                "args": ["--model", "other.strata", "--max-ctx", "8192"]
            })
            .to_string(),
        );
        // Unrelated official-family config on another port.
        write(
            &second.join("control/strata-other-port.json"),
            &json!({
                "exe": "component:strata-q4-lite/strata-q4-lite",
                "port": 8082,
                "model_name": "unrelated-model",
                "args": ["--model", "unrelated.strata", "--max-ctx", "2048"]
            })
            .to_string(),
        );
        // Wrong executable component.
        write(
            &second.join("control/strata-wrong-exe.json"),
            &json!({
                "exe": "component:other-engine/other-engine",
                "port": 8083,
                "model_name": "wrong-engine",
                "args": ["--model", "wrong.strata", "--max-ctx", "2048"]
            })
            .to_string(),
        );
        // Malformed JSON and a config without --model.
        write(&second.join("control/strata-malformed.json"), "{not json");
        write(
            &second.join("control/strata-no-model.json"),
            &json!({
                "exe": "component:strata-q4-lite/strata-q4-lite",
                "port": 8083,
                "model_name": "no-model-arg",
                "args": ["--max-ctx", "2048"]
            })
            .to_string(),
        );
        // Valid but not bound by the launcher: visible, not startable.
        write(
            &second.join("control/strata-unmapped.json"),
            &json!({
                "exe": "component:strata-q4-lite/strata-q4-lite",
                "port": 8083,
                "model_name": "unmapped-model",
                "args": ["--model", "unmapped.strata", "--max-ctx", "2048"]
            })
            .to_string(),
        );

        let installed = installed_from(&root);
        assert_eq!(installed.len(), 2);
        let mapped = installed
            .iter()
            .find(|entry| entry["model"] == "fixture-model")
            .unwrap();
        assert_eq!(mapped["startable"], true);
        assert_eq!(mapped["context"], 4096);
        assert!(mapped["config"].as_str().unwrap().contains("candidate-0.1"));
        let unmapped = installed
            .iter()
            .find(|entry| entry["model"] == "unmapped-model")
            .unwrap();
        assert_eq!(unmapped["startable"], false);
        assert!(unmapped["unavailable"].as_str().unwrap().contains("binds"));

        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn declared_inkling_component_binds_its_own_launcher_and_native_pack() {
        let root = std::env::temp_dir().join(format!(
            "interfence-official-inkling-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&root);
        let control = root.join("candidate-0.1/control");
        fs::create_dir_all(&control).unwrap();
        let config = control.join("strata-inkling-2-mini-sq-10.json");
        write(
            &config,
            &json!({
                "exe": "component:strata-inkling",
                "port": 8083,
                "model_name": "inkling-2-mini-sq-10",
                "args": ["--native", "Inkling-2-Mini-SQ-10.strata", "--max-context", "4096"]
            })
            .to_string(),
        );
        let python = control.join("python/python.exe");
        let server = control.join("serve/server.py");
        write(&python, "");
        write(&server, "");
        let launcher = format!(
            "@echo off\r\ntitle Strata inkling\r\ncd /d \"{}\"\r\n\"{}\" \"{}\" \"--engine\" \"strata\" \"--config\" \"{}\" \"--port\" \"8083\" \"--open\"\r\nif errorlevel 1 pause\r\n",
            control.display(), python.display(), server.display(), config.display()
        );
        write(&control.join("run-inkling-2-mini-sq-10.bat"), &launcher);

        // A Qwen-family config is not bound by the Inkling launcher.
        let qwen = control.join("strata-qwen-fixture.json");
        write(
            &qwen,
            &json!({
                "exe": "component:strata-q4-lite/strata-q4-lite",
                "port": 8083,
                "model_name": "qwen-fixture",
                "args": ["--model", "weights.strata", "--max-ctx", "4096"]
            })
            .to_string(),
        );

        let installed = installed_from(&root);
        assert_eq!(installed.len(), 2);
        let inkling = installed
            .iter()
            .find(|entry| entry["model"] == "inkling-2-mini-sq-10")
            .unwrap();
        assert_eq!(inkling["startable"], true);
        assert_eq!(inkling["context"], 4096);
        assert!(inkling["launcher"]
            .as_str()
            .unwrap()
            .contains("run-inkling"));
        let qwen_row = installed
            .iter()
            .find(|entry| entry["model"] == "qwen-fixture")
            .unwrap();
        assert_eq!(qwen_row["startable"], false);
        assert!(qwen_row["unavailable"]
            .as_str()
            .unwrap()
            .contains("launcher"));

        // The exact launcher revalidation carries the native pack identity.
        let model_arg = verify_launch_target(
            "inkling-2-mini-sq-10",
            &config,
            &control.join("run-inkling-2-mini-sq-10.bat"),
            &root,
        )
        .unwrap();
        assert_eq!(model_arg, "Inkling-2-Mini-SQ-10.strata");

        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn launcher_binding_authenticates_the_generated_server_command_only() {
        let base = std::env::temp_dir().join(format!(
            "interfence-official-launcher-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&base);
        let case = |name: &str, transform: &dyn Fn(String, &Path) -> String| {
            let root = base.join(name);
            let control = root.join("candidate-0.1/control");
            fs::create_dir_all(&control).unwrap();
            let config = control.join("strata-fixture.json");
            write(
                &config,
                &json!({
                    "exe": "component:strata-q4-lite/strata-q4-lite",
                    "port": 8083,
                    "model_name": name,
                    "args": ["--model", "weights.strata", "--max-ctx", "4096"]
                })
                .to_string(),
            );
            let launcher = supported_launcher(&config);
            write(
                &control.join("run-qwen4-fixture.bat"),
                &transform(launcher, &config),
            );
            let installed = installed_from(&root);
            installed[0]["startable"].clone()
        };
        assert_eq!(case("exact", &|text, _| text), true);
        // A plain comment is still skipped, but a delimiter after rem/:: is not
        // inert in cmd.exe and must be rejected before comment handling.
        assert_eq!(
            case("plain-comment", &|text, _| text.replace(
                "@echo off\r\n",
                "@echo off\r\nrem harmless comment\r\n"
            )),
            true
        );
        for comment in [
            "rem harmless & echo injected",
            ":: harmless & echo injected",
            "@rem harmless & echo injected",
        ] {
            assert_eq!(
                case("comment-delimiter", &|text, _| text.replace(
                    "@echo off\r\n",
                    &format!("@echo off\r\n{comment}\r\n")
                )),
                false,
                "{comment}"
            );
        }
        assert_eq!(
            case("echo-injection", &|text, config| {
                text.replace(
                    "if errorlevel 1 pause",
                    &format!(
                        "echo --config \"{}\"\r\nif errorlevel 1 pause",
                        config.display()
                    ),
                )
            }),
            false
        );
        assert_eq!(
            case("only-echo", &|_, config| format!(
                "@echo off\r\necho --config \"{}\"\r\n",
                config.display()
            )),
            false
        );
        assert_eq!(
            case("title-ampersand", &|text, config| {
                text.replace(
                    "title Strata fixture",
                    &format!("title Strata & echo --config \"{}\"", config.display()),
                )
            }),
            false
        );
        assert_eq!(
            case("prefix", &|text, config| text.replace(
                &config.display().to_string(),
                &format!("{}.bak", config.display())
            )),
            false
        );
        assert_eq!(
            case("twice", &|text, config| {
                text.replace(
                    &format!("\"--config\" \"{}\"", config.display()),
                    &format!(
                        "\"--config\" \"{}\" \"--config\" \"{}\"",
                        config.display(),
                        config.display()
                    ),
                )
            }),
            false
        );
        assert_eq!(
            case("flag-value", &|text, config| {
                text.replace(
                    &format!("\"--config\" \"{}\"", config.display()),
                    &format!("\"--config\" \"--port\" \"8083\" \"{}\"", config.display()),
                )
            }),
            false
        );
        assert_eq!(
            case("role-server", &|text, _| text
                .replace("server.py", "other.py")),
            false
        );
        assert_eq!(
            case("role-exe", &|text, _| text
                .replace("python.exe", "other.exe")),
            false
        );
        assert_eq!(
            case("wrong-port", &|text, _| text
                .replace("\"--port\" \"8083\"", "\"--port\" \"8082\"")),
            false
        );
        assert_eq!(
            case("wrong-engine", &|text, _| text
                .replace("\"--engine\" \"strata\"", "\"--engine\" \"other\"")),
            false
        );
        assert_eq!(
            case("unknown-option", &|text, _| text
                .replace("\"--port\"", "\"--extra\" \"x\" \"--port\"")),
            false
        );
        fs::remove_dir_all(&base).unwrap();
    }

    #[test]
    fn launch_target_revalidation_refuses_changed_config_fields_and_launcher() {
        let root =
            std::env::temp_dir().join(format!("interfence-official-verify-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let control = root.join("candidate-0.1/control");
        fs::create_dir_all(&control).unwrap();
        let config = control.join("strata-fixture.json");
        let launcher = control.join("run-qwen4-fixture.bat");
        let base = json!({
            "exe": OFFICIAL_EXE,
            "port": 8083,
            "model_name": "fixture-model",
            "args": ["--model", "weights.strata", "--max-ctx", "4096"]
        });
        write(&config, &base.to_string());
        write(&launcher, &supported_launcher(&config));
        assert!(verify_launch_target("fixture-model", &config, &launcher, &root).is_ok());
        for (field, value) in [
            ("exe", json!("component:other/other")),
            ("port", json!(8082)),
            ("model_name", json!("other-model")),
            ("args", json!(["--max-ctx", "4096"])),
        ] {
            let mut changed = base.clone();
            changed[field] = value;
            write(&config, &changed.to_string());
            assert!(
                verify_launch_target("fixture-model", &config, &launcher, &root).is_err(),
                "a changed {field} must be refused"
            );
        }
        write(&config, &base.to_string());
        let text = fs::read_to_string(&launcher)
            .unwrap()
            .replace("\"8083\"", "\"8082\"");
        write(&launcher, &text);
        assert!(verify_launch_target("fixture-model", &config, &launcher, &root).is_err());
        write(&launcher, &supported_launcher(&config));
        let other = control.join("strata-other.json");
        write(&other, &base.to_string());
        let text = fs::read_to_string(&launcher)
            .unwrap()
            .replace(&config.display().to_string(), &other.display().to_string());
        write(&launcher, &text);
        assert!(verify_launch_target("fixture-model", &config, &launcher, &root).is_err());
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn start_decision_is_already_loaded_ready_or_refused_from_the_snapshot() {
        let installed = json!([{
            "model": "installed-model",
            "context": 131072,
            "config": "strata-installed-model.json",
            "startable": true,
            "launcher": "run-qwen4-installed-model.bat",
            "unavailable": null
        }]);
        let row = model::installed_official_model(&installed[0]);
        let stopped = json!({"up": false, "state": "stopped", "models": [], "installed": installed, "reason": null});
        assert!(matches!(
            start_decision(&stopped, &row),
            StartDecision::Ready
        ));
        let occupied = json!({"up": false, "state": "occupied", "models": [], "installed": installed, "reason": "it answered HTTP 401"});
        assert!(
            matches!(start_decision(&occupied, &row), StartDecision::Refused(reason) if reason.contains("not verified"))
        );
        // Startup uses this same snapshot decision: an unknown peer is refused.
        let unknown = json!({"up": false, "state": "unknown", "models": [], "installed": installed, "reason": "it did not answer"});
        assert!(
            matches!(start_decision(&unknown, &row), StartDecision::Refused(reason) if reason.contains("not verified"))
        );
        let live = json!({"up": true, "state": "live", "models": [{
            "id": "installed-model", "status": {"value": "loaded"}
        }], "installed": [], "reason": null});
        assert!(matches!(
            start_decision(&live, &row),
            StartDecision::AlreadyLoaded
        ));
        let other = json!({"up": true, "state": "live", "models": [{
            "id": "other-model", "status": {"value": "loaded"}
        }], "installed": installed, "reason": null});
        assert!(matches!(
            start_decision(&other, &row),
            StartDecision::Refused(_)
        ));
    }

    #[test]
    fn fresh_worker_observation_refuses_occupied_and_changed_launcher_without_a_plan() {
        let root =
            std::env::temp_dir().join(format!("interfence-official-fresh-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let control = root.join("candidate-0.1/control");
        fs::create_dir_all(&control).unwrap();
        let config = control.join("strata-fixture.json");
        write(
            &config,
            &json!({
                "exe": OFFICIAL_EXE,
                "port": 8083,
                "model_name": "fixture-model",
                "args": ["--model", "weights-v1.strata", "--max-ctx", "4096"]
            })
            .to_string(),
        );
        let launcher = control.join("run-qwen4-fixture.bat");
        write(&launcher, &supported_launcher(&config));

        let plan = match fresh_start_from(&root, Some("fixture-model"), Probe::Refused).unwrap() {
            FreshStart::Launch(plan) => plan,
            FreshStart::AlreadyLoaded => panic!("expected a launch plan"),
        };
        assert_eq!(plan.model_arg, "weights-v1.strata");
        assert_eq!(plan.config, config);
        assert_eq!(plan.launcher, launcher);
        assert!(verify_plan(&plan, &root).is_ok());

        assert!(matches!(
            fresh_start_from(&root, Some("fixture-model"), Probe::Occupied("it answered HTTP 401".into())),
            Err(reason) if reason.contains("401")
        ));
        assert!(matches!(
            fresh_start_from(&root, Some("fixture-model"), Probe::Unknown("it did not answer".into())),
            Err(reason) if reason.contains("unknown")
        ));

        // A changed --model argument produces a new plan, and the old plan is
        // refused by the final identity check.
        write(
            &config,
            &json!({
                "exe": OFFICIAL_EXE,
                "port": 8083,
                "model_name": "fixture-model",
                "args": ["--model", "weights-v2.strata", "--max-ctx", "4096"]
            })
            .to_string(),
        );
        let changed = match fresh_start_from(&root, Some("fixture-model"), Probe::Refused).unwrap()
        {
            FreshStart::Launch(plan) => plan,
            FreshStart::AlreadyLoaded => panic!("expected a launch plan"),
        };
        assert_eq!(changed.model_arg, "weights-v2.strata");
        assert!(verify_plan(&plan, &root).is_err());

        // A launcher that no longer binds the config yields a refusal, never a plan.
        write(
            &launcher,
            &format!("@echo off\r\necho --config \"{}\"\r\n", config.display()),
        );
        assert!(fresh_start_from(&root, Some("fixture-model"), Probe::Refused).is_err());
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn effective_working_directory_is_validated_before_any_launch() {
        let sandbox =
            std::env::temp_dir().join(format!("interfence-official-cwd-{}", std::process::id()));
        let _ = fs::remove_dir_all(&sandbox);
        let root = sandbox.join("owned");
        let control = root.join("candidate-0.1/control");
        fs::create_dir_all(&control).unwrap();
        let config = control.join("strata-fixture.json");
        write(
            &config,
            &json!({
                "exe": OFFICIAL_EXE,
                "port": 8083,
                "model_name": "fixture-model",
                "args": ["--model", "weights.strata", "--max-ctx", "4096"]
            })
            .to_string(),
        );
        let launcher = control.join("run-qwen4-fixture.bat");

        // The supported historical shape redirects to the owned control directory.
        write(&launcher, &supported_launcher(&config));
        let plan = match fresh_start_from(&root, Some("fixture-model"), Probe::Refused).unwrap() {
            FreshStart::Launch(plan) => plan,
            FreshStart::AlreadyLoaded => panic!("expected a launch plan"),
        };
        assert!(verify_plan(&plan, &root).is_ok());

        // A launcher without `cd /d` stays supported.
        let cd_line = format!("cd /d \"{}\"\r\n", control.display());
        write(
            &launcher,
            &supported_launcher(&config).replace(&cd_line, ""),
        );
        assert!(matches!(
            fresh_start_from(&root, Some("fixture-model"), Probe::Refused),
            Ok(FreshStart::Launch(_))
        ));

        // An ordinary harmless directory outside the owned root, but inside this
        // test's own sandbox, is not an owned working directory. A file that
        // exists under the root is not a directory; a missing directory and a
        // relative path are not supported targets either.
        let outside = sandbox.join("outside");
        fs::create_dir_all(&outside).unwrap();
        let file = control.join("strata-fixture.json");
        let missing = control.join("missing-directory");
        let relative = Path::new("relative-directory");
        for target in [
            outside.as_path(),
            file.as_path(),
            missing.as_path(),
            relative,
        ] {
            write(&launcher, &launcher_with_cd(&config, target));
            let refusal = match fresh_start_from(&root, Some("fixture-model"), Probe::Refused) {
                Ok(FreshStart::Launch(_)) | Ok(FreshStart::AlreadyLoaded) => {
                    panic!(
                        "{} must be refused as an effective working directory",
                        target.display()
                    )
                }
                Err(reason) => reason,
            };
            assert!(refusal.contains("cd /d"), "{refusal}");
        }

        // Two owned `cd /d` lines stay accepted (the last one is effective and
        // both are owned), but a second line that redirects outside is refused:
        // every accepted redirect is checked, not only the first.
        let owned_cd = format!("cd /d \"{}\"\r\n", control.display());
        write(
            &launcher,
            &supported_launcher(&config).replace(&owned_cd, &format!("{owned_cd}{owned_cd}")),
        );
        assert!(matches!(
            fresh_start_from(&root, Some("fixture-model"), Probe::Refused),
            Ok(FreshStart::Launch(_))
        ));
        let mixed_cd = format!("{owned_cd}cd /d \"{}\"\r\n", outside.display());
        write(
            &launcher,
            &supported_launcher(&config).replace(&owned_cd, &mixed_cd),
        );
        assert!(fresh_start_from(&root, Some("fixture-model"), Probe::Refused).is_err());

        // The plan made from the owned shape is refused if the launcher is
        // re-pointed before start_plan spawns.
        write(&launcher, &supported_launcher(&config));
        let plan = match fresh_start_from(&root, Some("fixture-model"), Probe::Refused).unwrap() {
            FreshStart::Launch(plan) => plan,
            FreshStart::AlreadyLoaded => panic!("expected a launch plan"),
        };
        write(&launcher, &launcher_with_cd(&config, &outside));
        assert!(verify_plan(&plan, &root).is_err());

        fs::remove_dir_all(&sandbox).unwrap();
    }

    #[test]
    fn an_ancestor_of_the_root_that_redirects_is_refused() {
        let sandbox = std::env::temp_dir().join(format!(
            "interfence-official-ancestry-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&sandbox);
        let root = sandbox.join("owned");
        let control = root.join("candidate-0.1/control");
        fs::create_dir_all(&control).unwrap();

        // The real fixture is plain.
        assert!(owned_plain_dir(&control, &root));

        // Simulate a reparse point on an ancestor of the root: every descendant
        // still looks like a real directory, so only a check anchored above the
        // root can refuse it. The injected observation stands in for a junction
        // because this test never creates links.
        let redirected = sandbox.clone();
        assert!(!owned_plain_dir_with(
            &control,
            &root,
            &|candidate| candidate != redirected.as_path()
        ));

        // The root itself is part of the checked chain, not a trusted anchor.
        assert!(!owned_plain_dir_with(
            &control,
            &root,
            &|candidate| candidate != root.as_path()
        ));

        fs::remove_dir_all(&sandbox).unwrap();
    }

    #[test]
    fn plain_prefixes_anchor_drive_and_unc_paths() {
        assert_eq!(
            plain_prefixes(Path::new(r"C:\a\b")),
            Some(vec![
                PathBuf::from(r"C:\"),
                PathBuf::from(r"C:\a"),
                PathBuf::from(r"C:\a\b"),
            ])
        );
        // A drive-relative or rooted path has no volume anchor.
        assert_eq!(plain_prefixes(Path::new(r"C:relative")), None);
        assert_eq!(plain_prefixes(Path::new(r"\rooted")), None);
        assert_eq!(plain_prefixes(Path::new("relative")), None);
        // Parent-directory components are refused, never collapsed.
        assert_eq!(plain_prefixes(Path::new(r"C:\a\..\b")), None);
        #[cfg(windows)]
        {
            assert_eq!(
                plain_prefixes(Path::new(r"\\server\share\a")),
                Some(vec![
                    PathBuf::from(r"\\server\share\"),
                    PathBuf::from(r"\\server\share\a"),
                ])
            );
            assert_eq!(plain_prefixes(Path::new(r"\\.\pipe\name")), None);
            // Drive and share names compare case-insensitively on Windows.
            assert!(below_root(Path::new(r"c:\A\b"), Path::new(r"C:\a")));
            assert!(!below_root(Path::new(r"D:\a"), Path::new(r"C:\a")));
        }
    }

    #[test]
    fn initial_working_directory_is_checked_independently_of_the_launcher() {
        let sandbox = std::env::temp_dir().join(format!(
            "interfence-official-cwd-check-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&sandbox);
        let root = sandbox.join("owned");
        let control = root.join("candidate-0.1/control");
        fs::create_dir_all(&control).unwrap();
        let config = control.join("strata-fixture.json");
        write(
            &config,
            &json!({
                "exe": OFFICIAL_EXE,
                "port": 8083,
                "model_name": "fixture-model",
                "args": ["--model", "weights.strata", "--max-ctx", "4096"]
            })
            .to_string(),
        );
        let launcher = control.join("run-qwen4-fixture.bat");
        write(&launcher, &supported_launcher(&config));
        let plan = match fresh_start_from(&root, Some("fixture-model"), Probe::Refused).unwrap() {
            FreshStart::Launch(plan) => plan,
            FreshStart::AlreadyLoaded => panic!("expected a launch plan"),
        };

        // The launcher file and config verification passes with the real filesystem.
        assert!(verify_plan(&plan, &root).is_ok());

        // The initial working directory is the launcher's parent. If it is not
        // plain, the plan is refused even though the launcher itself verified.
        let refusal = verify_plan_with(&plan, &root, &|candidate| candidate != control.as_path())
            .unwrap_err();
        assert!(refusal.contains("launcher directory"), "{refusal}");

        fs::remove_dir_all(&sandbox).unwrap();
    }

    #[test]
    fn controller_load_requires_a_positive_official_refusal() {
        // Only the connection-refused observation authorizes the controller.
        assert!(require_stopped_from(Probe::Refused).is_ok());
        let live = require_stopped_from(Probe::Live(vec![
            json!({"id":"qwen4","status":{"value":"loaded"}}),
        ]))
        .unwrap_err();
        assert!(live.contains("qwen4"), "{live}");
        assert!(live.contains("Stop it from its own owner"), "{live}");
        for probe in [
            Probe::Live(Vec::new()),
            Probe::Occupied("it answered HTTP 401".into()),
            Probe::Unknown("it did not answer".into()),
        ] {
            let refusal = require_stopped_from(probe).unwrap_err();
            assert!(!refusal.is_empty());
        }
    }
}
