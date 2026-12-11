#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use eframe::egui::{self, Color32, RichText};
use serde_json::{json, Value};
use std::{fs, io::{Read, Seek, SeekFrom}, net::{SocketAddr, TcpStream}, path::{Path, PathBuf}, sync::{mpsc, OnceLock}, thread, time::{Duration, Instant}};
mod ui;
mod model;
mod brand;
mod backends;
mod guards;
mod loading;
mod benchmarks;
mod official;
mod engines_ui;
mod profile_editor;
mod controller_engine;
mod engine_ownership;
mod controller_stop_ui;
use model::Model;
use std::os::windows::process::CommandExt;

const ROOT: &str = r"D:\Codex\strata";
const ACCENT: Color32 = Color32::from_rgb(82, 127, 226);
static RATE: OnceLock<regex::Regex> = OnceLock::new();
static REDACT: OnceLock<regex::Regex> = OnceLock::new();
static DECODE: OnceLock<regex::Regex> = OnceLock::new();

#[repr(C)]
struct Blob { len: u32, data: *mut u8 }
#[link(name = "crypt32")]
extern "system" { fn CryptUnprotectData(a: *const Blob, b: *mut usize, c: *const Blob, d: *mut usize, e: *mut usize, f: u32, g: *mut Blob) -> i32; }
#[link(name = "kernel32")]
extern "system" { fn LocalFree(p: *mut u8) -> *mut u8; }
fn key() -> Result<String, String> {
    if let Some(value) = std::env::var("STRATA_API_KEY").ok().filter(|v| !v.trim().is_empty()) { return Ok(value); }
    let mut raw = fs::read(PathBuf::from(std::env::var("LOCALAPPDATA").map_err(|_| "LOCALAPPDATA unavailable")?).join(r"Strata\uncensored-api-key.dpapi")).map_err(|_| "Protected controller key unavailable")?;
    let input = Blob { len: raw.len() as u32, data: raw.as_mut_ptr() };
    let mut output = Blob { len: 0, data: std::ptr::null_mut() };
    unsafe {
        if CryptUnprotectData(&input, std::ptr::null_mut(), std::ptr::null(), std::ptr::null_mut(), std::ptr::null_mut(), 1, &mut output) == 0 { return Err("Windows could not decrypt the existing key".into()); }
        let bytes = std::slice::from_raw_parts_mut(output.data, output.len as usize);
        let result = String::from_utf8(bytes.to_vec()).map_err(|_| "Invalid protected credential".to_string());
        for byte in bytes { std::ptr::write_volatile(byte, 0); }
        LocalFree(output.data);
        result
    }
}
const CONTROLLER_ORIGIN: &str = "http://192.168.0.13:8082";
fn valid_origin(value: Option<String>) -> Result<String, String> {
    match value {
        None => Ok(CONTROLLER_ORIGIN.into()),
        Some(origin) if origin == CONTROLLER_ORIGIN => Ok(origin),
        Some(origin) => match origin.strip_prefix("http://127.0.0.1:") {
            Some(port) if !port.is_empty() && port.chars().all(|c| c.is_ascii_digit()) => Ok(origin),
            _ => Err("Controller origin must be the fixed host or a local loopback URL".into()),
        },
    }
}
fn controller_origin() -> Result<String, String> {
    valid_origin(std::env::var("STRATA_CONTROLLER_ORIGIN").ok())
}
#[derive(Debug)]
struct ApiError { message: String, unavailable: bool }
impl ApiError {
    fn local(message: impl Into<String>) -> Self { Self { message: message.into(), unavailable: false } }
}
impl From<ApiError> for String { fn from(error: ApiError) -> Self { error.message } }
fn api(method: &str, route: &str, body: Option<Value>) -> Result<Value, ApiError> {
    // Fixed, owner-approved controller. Never transmit its key to a user-entered URL.
    let token = key().map_err(ApiError::local)?;
    let origin = controller_origin().map_err(ApiError::local)?;
    let agent = ureq::AgentBuilder::new().try_proxy_from_env(false).redirects(0).timeout_connect(Duration::from_secs(2)).timeout_read(Duration::from_secs(if method == "GET" { 4 } else { 600 })).build();
    let request = agent.request(method, &format!("{origin}{route}")).set("Authorization", &format!("Bearer {token}"));
    let response = match body { Some(v) => request.send_json(v), None => request.call() };
    match response {
        Ok(r) => r.into_json().map_err(|_| ApiError::local("Invalid controller response. Refresh status before retrying.")),
        Err(ureq::Error::Status(code, r)) => {
            let detail=r.into_json::<Value>().ok().and_then(|v|v.pointer("/error/message").and_then(Value::as_str).map(str::to_owned)).unwrap_or_else(||"Inspect the controller logs.".into());
            Err(ApiError::local(format!("Controller HTTP {code}: {}",detail.chars().take(600).collect::<String>())))
        },
        Err(_) => Err(ApiError { unavailable: true, message: if method=="GET" {
            "The controller is stopped or unreachable. Choose Start controller or Start & load to reconnect safely."
        } else { "The action was not confirmed. Refresh status before retrying; the model may still be loading or unloading." }.into() }),
    }
}
#[derive(Clone, Default)]
struct Snapshot { status: Value, metrics: Value, catalog: Value, guard_settings: Value, benchmarks:Value, official:Value, models: Vec<Model>, error: Option<String> }
enum Event { Snapshot(Snapshot), Action(Result<String, String>), BackendUpdate(usize,Result<Value,String>), GuardSettingsSaved(Result<Value,String>), Benchmark(Result<Value,String>), Profile(profile_editor::Response), ControllerStop(Result<String,String>) }
fn snapshot() -> Snapshot {
    let inventory=official::inventory();
    let mut s=Snapshot { models:model::local_models(), official:inventory.clone(), ..Default::default() };
    s.models.extend(official::models(&inventory));
    s.models.sort_by_key(|m|(m.title.to_lowercase(),m.id.clone()));
    match api("GET","/v1/status",None) {
        Ok(v) if v["service"].as_str()==Some("strata") && v["controller"].as_u64()==Some(1) => {
            s.status=v; s.metrics=api("GET","/metrics",None).unwrap_or(Value::Null); s.catalog=api("GET","/v1/models",None).unwrap_or(Value::Null);
            s.guard_settings=api("GET","/v1/guard-settings",None).unwrap_or_else(|error|json!({"api_error":error.message}));
            s.benchmarks=api("GET","/v1/benchmarks",None).unwrap_or_else(|error|json!({"api_error":error.message}));
        },
        Ok(_) => s.error=Some("Unexpected service identity; controller preserved.".into()),
        Err(e) => s.error=Some(e.into()),
    }
    s
}
fn ensure_controller() -> Result<(),String> {
    if !startup_required(api("GET","/v1/status",None))? { return Ok(()); }
    let helper=Path::new(ROOT).join(r"interfence-engine\control\strata-latest.ps1");
    if !helper.is_file() {return Err("Controller launcher is missing. Rebuild the app package.".into());}
    let result=std::process::Command::new(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
        .args(["-NoProfile","-NonInteractive","-File"]).arg(helper).args(["-Action","Serve"])
        .env("TEMP",Path::new(ROOT).join(r"state\tmp")).env("TMP",Path::new(ROOT).join(r"state\tmp"))
        .creation_flags(0x08000000).output().map_err(|_|"Could not run the owned controller launcher.".to_string())?;
    if !result.status.success() {return Err("Controller startup was refused or failed. Check Controller errors; existing processes and guards were preserved.".into());}
    let v=api("GET","/v1/status",None)?;
    if v["service"].as_str()!=Some("strata") || v["controller"].as_u64()!=Some(1) {return Err("Controller startup identity check failed.".into());}
    Ok(())
}
fn startup_required(status: Result<Value,ApiError>) -> Result<bool,String> {
    match status {
        Ok(v) if v["service"].as_str()==Some("strata") && v["controller"].as_u64()==Some(1) => Ok(false),
        Ok(_) => Err("Unexpected controller identity; no service changed.".into()),
        Err(e) if e.unavailable => Ok(true),
        Err(e) => Err(e.into()),
    }
}
/// Worker-side gate: a fresh official observation must produce an eligible
/// launch plan before the peer (controller) is touched. It is injected in tests
/// so a snapshot-eligible action that turns occupied or changes launcher can be
/// shown to make zero peer calls.
fn official_start_worker(
    fresh: impl FnOnce() -> Result<official::FreshStart, String>,
    peer: impl FnOnce() -> Result<(), String>,
    launch: impl FnOnce(official::LaunchPlan) -> Result<String, String>,
) -> Result<String, String> {
    match fresh()? {
        official::FreshStart::AlreadyLoaded => Ok("The official engine is already running.".into()),
        official::FreshStart::Launch(plan) => {
            peer()?;
            launch(plan)
        }
    }
}

/// Worker-side gate for a controller load: the official endpoint must be
/// positively refused first because this app has no managed stop for it.
/// Injected in tests so a positive peer can be shown to skip the controller.
fn controller_load_worker(
    official: impl FnOnce() -> Result<(), String>,
    controller: impl FnOnce() -> Result<(), String>,
) -> Result<(), String> {
    official()?;
    controller()
}

/// The one gate both official entrypoints (the model row and the sidebar) use.
fn official_start_with(
    requested: Option<&str>,
    fresh: impl FnOnce(Option<&str>) -> Result<official::FreshStart, String>,
    peer: impl FnOnce() -> Result<(), String>,
    launch: impl FnOnce(official::LaunchPlan) -> Result<String, String>,
) -> Result<String, String> {
    official_start_worker(|| fresh(requested), peer, launch)
}

fn official_start_action(requested: Option<&str>) -> Result<String, String> {
    official_start_with(requested, official::fresh_start, controller_peer_ready, official::start_plan)
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
enum SocketState { Refused, Listening, Unknown }

fn controller_address() -> SocketAddr {
    if let Ok(origin) = controller_origin() {
        if let Some(rest) = origin.strip_prefix("http://") {
            if let Ok(address) = rest.parse() { return address; }
        }
    }
    SocketAddr::from(([192,168,0,13],8082))
}
fn backend_address() -> SocketAddr { SocketAddr::from(([127,0,0,1],19082)) }

/// One bounded TCP observation. A plain connect is needed because Windows maps
/// a fast refusal to `TimedOut` in `connect_timeout`; the caller is bounded so a
/// genuinely unreachable endpoint becomes `Unknown` instead of hanging.
fn socket_state(address: SocketAddr) -> SocketState {
    let (tx,rx)=mpsc::channel();
    thread::spawn(move || {
        let state=match TcpStream::connect(address) {
            Ok(_) => SocketState::Listening,
            Err(error) if error.kind()==std::io::ErrorKind::ConnectionRefused => SocketState::Refused,
            Err(_) => SocketState::Unknown,
        };
        let _=tx.send(state);
    });
    rx.recv_timeout(Duration::from_secs(3)).unwrap_or(SocketState::Unknown)
}

/// The peer readiness contract from `model_controller.py:status()`: exact
/// service/controller identity, explicit loaded/loaded_model/transition/
/// retiring/in-flight flags, or a positive refusal of both the controller and
/// its private backend. It never unloads: a loaded controller is an explicit
/// refusal so the owner can unload it in the controller panel.
fn controller_peer_ready_from(
    controller: SocketState,
    backend: SocketState,
    status: impl FnOnce() -> Result<Value, ApiError>,
) -> Result<(), String> {
    match controller {
        SocketState::Refused => match backend {
            SocketState::Refused => Ok(()),
            SocketState::Listening => Err("The controller endpoint is refused but the private backend on 19082 is still listening. Inspect and retire that orphaned backend before starting the official engine.".into()),
            SocketState::Unknown => Err("The controller endpoint is refused but the private backend state is unknown. Refusing to start the official engine.".into()),
        },
        SocketState::Listening => {
            let status=status().map_err(|error| format!("The controller is listening but its status could not be authenticated: {}", error.message))?;
            if status["service"].as_str()!=Some("strata") || status["controller"].as_u64()!=Some(1) {
                return Err("The service on 8082 is not the owned Strata controller. Refusing to start the official engine.".into());
            }
            let loaded=status.get("loaded").and_then(Value::as_bool).ok_or_else(||"The controller status has no explicit loaded flag. Refusing to start the official engine.".to_string())?;
            let loaded_model=status.get("loaded_model").ok_or_else(||"The controller status has no explicit loaded_model. Refusing to start the official engine.".to_string())?;
            let transition=status.get("transition").ok_or_else(||"The controller status has no explicit transition. Refusing to start the official engine.".to_string())?;
            let retiring=status.get("retiring").and_then(Value::as_bool).ok_or_else(||"The controller status has no explicit retiring flag. Refusing to start the official engine.".to_string())?;
            let in_flight=status.pointer("/activity/in_flight").and_then(Value::as_u64).ok_or_else(||"The controller status has no explicit in-flight count. Refusing to start the official engine.".to_string())?;
            if !transition.is_null() || retiring || in_flight>0 {
                return Err("The controller is transitioning, retiring or has in-flight work. Wait for it to become idle before starting the official engine.".into());
            }
            if loaded {
                let model=loaded_model.as_str().unwrap_or("an unknown model");
                return Err(format!("The controller has {model} loaded. Unload it from the controller panel before starting the official engine; it was not unloaded automatically."));
            }
            if !loaded_model.is_null() {
                return Err("The controller reports unloaded but still names a loaded model. Refusing to start the official engine.".into());
            }
            // An authenticated unloaded status is not proof that the private
            // backend released its model; its socket must positively refuse.
            match backend {
                SocketState::Refused => Ok(()),
                SocketState::Listening => Err("The controller reports no model loaded, but the private backend on 19082 is still listening. Inspect and retire that orphaned backend before starting the official engine.".into()),
                SocketState::Unknown => Err("The controller reports no model loaded, but the private backend state is unknown. Refusing to start the official engine.".into()),
            }
        }
        SocketState::Unknown => Err("The controller endpoint did not give a positive connection refusal. Refusing to start the official engine.".into()),
    }
}

fn controller_peer_ready() -> Result<(), String> {
    controller_peer_ready_from(
        socket_state(controller_address()),
        socket_state(backend_address()),
        || api("GET","/v1/status",None),
    )
}
fn tail(path: &Path) -> String {
    let Ok(mut f) = fs::File::open(path) else { return String::new() };
    let Ok(meta) = f.metadata() else { return String::new() };
    let offset = meta.len().saturating_sub(128 * 1024);
    let _ = f.seek(SeekFrom::Start(offset));
    let mut bytes = Vec::new(); let _ = f.take(128 * 1024).read_to_end(&mut bytes);
    let text = String::from_utf8_lossy(&bytes);
    if offset > 0 { text.split_once('\n').map(|(_, s)| s).unwrap_or("").into() } else { text.into() }
}
struct App {
    bench:benchmarks::State,
    profile:profile_editor::State,
    load_target:Option<String>,load_started:Option<Instant>,last_guard_failure:String,
    guard_draft:Value,guard_revision:String,guard_dirty:bool,
    preferences:Value,startup_pending:bool,backend_updates:[Value;2],backend_confirm:Option<(usize,bool)>,
    view: usize, inspect: bool, action_error: bool,
    logo: egui::TextureHandle, controller_stop:controller_stop_ui::State,
    snap: Snapshot, selected: String, filter: String, log_filter: String, log_source: usize,
    logs: String, follow: bool, paused: bool, log_dirty: bool, busy: bool, message: String, confirm: Option<String>,
    tx: mpsc::Sender<Event>, rx: mpsc::Receiver<Event>, refresh_tx: mpsc::Sender<()>, refreshed: Instant, last_log_read: Instant, prefill: String, last_decode: String,
}
impl App {
    fn new(ctx: &eframe::CreationContext<'_>) -> Self {
        let mut fonts=egui::FontDefinitions::default();
        if let Ok(bytes)=fs::read(r"C:\Windows\Fonts\segoeui.ttf") {
            fonts.font_data.insert("windows-ui".into(),egui::FontData::from_owned(bytes));
            fonts.families.entry(egui::FontFamily::Proportional).or_default().insert(0,"windows-ui".into());
        }
        ctx.egui_ctx.set_fonts(fonts);
        ui::configure(&ctx.egui_ctx);
        let (tx, rx) = mpsc::channel(); let poll = tx.clone(); let repaint = ctx.egui_ctx.clone();
        let (refresh_tx,refresh_rx)=mpsc::channel();
        thread::spawn(move || loop {
            if poll.send(Event::Snapshot(snapshot())).is_err() { break; }
            repaint.request_repaint();
            if matches!(refresh_rx.recv_timeout(Duration::from_secs(2)),Err(mpsc::RecvTimeoutError::Disconnected)) {break;}
        });
        let preferences=backends::settings();let startup_pending=preferences["start_llamacpp"].as_bool()==Some(true) && !std::env::args().any(|arg|arg=="--no-startup-load");
        let view=if std::env::args().any(|arg|arg=="--benchmarks") {5} else if std::env::args().any(|arg|arg=="--memory-guards") {4} else {0};
        Self {bench:benchmarks::State::default(),profile:profile_editor::State::default(),load_target:None,load_started:None,last_guard_failure:String::new(),guard_draft:Value::Null,guard_revision:String::new(),guard_dirty:false,preferences,startup_pending,backend_updates:[Value::Null,Value::Null],backend_confirm:None, view, inspect: false, action_error:false, logo:brand::texture(&ctx.egui_ctx), controller_stop:controller_stop_ui::State::default(), snap: Snapshot {models:model::local_models(),..Default::default()}, selected: String::new(), filter: String::new(), log_filter: String::new(), log_source: 0,
            logs: String::new(), follow: true, paused: false, log_dirty:true, busy: false, message: "Connecting to the existing controller…".into(), confirm: None, tx, rx, refresh_tx, refreshed: Instant::now(), last_log_read: Instant::now()-Duration::from_secs(2), prefill: "—".into(), last_decode: "—".into() }
    }
    fn action(&mut self, target: Option<String>, ctx: &egui::Context) {
        self.action_with_policy(target,ctx,false);
    }
    fn action_with_policy(&mut self, target: Option<String>, ctx: &egui::Context,only_if_unloaded:bool) {
        let load=target.is_some();
        // Decide from the current snapshot before any controller unload. A
        // refusal or an already-loaded model must leave the peer untouched.
        if let Some(id)=target.as_deref() {
            if official::is_official(id) {
                let decision=self.snap.models.iter().find(|m|m.id==id)
                    .map(|m|official::start_decision(&self.snap.official,m))
                    .unwrap_or_else(||official::StartDecision::Refused("The official model is not in the current inventory.".into()));
                match decision {
                    official::StartDecision::AlreadyLoaded => {self.action_error=false;self.message=format!("{id} is already Loaded.");return;}
                    official::StartDecision::Refused(reason) => {self.action_error=true;self.message=reason;return;}
                    official::StartDecision::Ready => {}
                }
            }
        }
        self.load_target=target.clone();self.load_started=if load {Some(Instant::now())} else {None};
        self.busy = true; self.action_error=false; self.message = if load { "Loading the selected profile through the shared controller…" } else { "Unloading through the shared controller…" }.into();
        let tx = self.tx.clone(); let id = target.unwrap_or_default(); let ctx = ctx.clone(); let refresh=self.refresh_tx.clone();
        thread::spawn(move || {
            let r=(|| {
                if load {
                    if official::is_official(&id) {
                        return official_start_action(Some(official::bare(&id)));
                    }
                    controller_load_worker(official::require_stopped, || {
                        if !model::local_models().iter().any(|model|model.id==id) {return Err("Model is outside the owned library or no longer available.".into());}
                        ensure_controller()
                    })?;
                }
                let value=api("POST",if load {"/v1/load"} else {"/v1/unload"},Some(if load {json!({"model":id,"only_if_unloaded":only_if_unloaded})} else {json!({})}))?;
                if value["loaded"].as_bool()!=Some(load) || (load && value["loaded_model"].as_str()!=Some(id.as_str())) {return Err("Controller did not confirm the requested model state. Inspect logs before retrying.".into());}
                Ok(if load {"Model loaded. Ready for inference."} else {"Model unloaded. Controller remains available."}.to_string())
            })();
            let _=tx.send(Event::Action(r)); let _=refresh.send(()); ctx.request_repaint();
        });
    }
    fn connect(&mut self, ctx: &egui::Context) {
        self.busy=true; self.action_error=false; self.message="Starting the owned controller without loading a model…".into();
        let tx=self.tx.clone(); let refresh=self.refresh_tx.clone(); let ctx=ctx.clone();
        thread::spawn(move || {let result=ensure_controller().map(|_|"Controller connected. Select a model and choose Load model.".into()); let _=tx.send(Event::Action(result)); let _=refresh.send(()); ctx.request_repaint();});
    }
    fn log_path(&self) -> Option<PathBuf> {
        let runtime = Path::new(ROOT).join("runtime");
        match self.log_source {
            1 => Some(runtime.join("server.stderr.log")),
            2 => Some(runtime.join("server.stdout.log")),
            _ => self.engine_path(),
        }
    }
    fn engine_path(&self) -> Option<PathBuf> {
        model::engine_log(&self.snap.status,&self.snap.models)
    }
    fn selected_profile(&self) -> Value {
        self.snap.models.iter().find(|m|m.id==self.selected).map(|m|m.cfg.clone()).unwrap_or(Value::Null)
    }
    /// Keep a selection that is still listed; otherwise prefer the loaded model.
    fn reconcile_selection(&mut self, models: &[Model], status: &Value) {
        if models.iter().any(|model| model.id == self.selected) { return; }
        self.selected = models.iter()
            .find(|model| Some(model.id.as_str()) == status["loaded_model"].as_str())
            .or_else(|| models.first())
            .map(|model| model.id.clone())
            .unwrap_or_default();
    }
    /// A model is loaded if the controller says so, or the official engine does.
    fn is_loaded(&self, id: &str) -> bool {
        if official::is_official(id) {
            return self.snap.official["up"].as_bool()==Some(true)
                && official::loaded_model(&self.snap.official)==Some(official::bare(id));
        }
        self.snap.status["loaded_model"].as_str()==Some(id)
    }
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        while let Ok(event) = self.rx.try_recv() {
            match event {
                Event::Snapshot(s) => { self.reconcile_selection(&s.models,&s.status); if s.error.is_none() && self.message.starts_with("Connecting") { self.message="Connected. Models load only when you choose Load.".into(); } self.accept_guard_document(&s.guard_settings); self.snap = s; self.refreshed = Instant::now(); },
                Event::Action(r) => { self.load_target=None;self.load_started=None;self.busy = false; self.action_error=r.is_err(); self.message = match r { Ok(message) => message, Err(e) => e }; },
                Event::BackendUpdate(index,result)=>{self.busy=false;self.action_error=result.is_err();match result {Ok(value)=>{self.backend_updates[index]=value;self.message="Backend update result ready. Activation is a separate, explicit action.".into();},Err(error)=>self.message=error};},
                Event::GuardSettingsSaved(result)=>{self.busy=false;self.action_error=result.is_err();match result {Ok(value)=>{self.guard_dirty=false;self.accept_guard_document(&value);self.message="Memory guards saved. They apply on the next model load; current work was not interrupted.".into();},Err(error)=>self.message=error};},
                Event::Benchmark(result)=>{self.busy=false;self.bench.message=match result {Ok(_)=>"Request accepted. Live state and results are shown below.".into(),Err(error)=>error};},
                Event::Profile(response)=>{self.profile.accept(response,&self.selected);},
                Event::ControllerStop(result)=>{self.busy=false;self.action_error=result.is_err();self.controller_stop.confirm=None;self.message=match result {Ok(message)=>message,Err(error)=>error};},
            }
        }
        if self.startup_pending && self.refreshed.elapsed()<Duration::from_secs(10) {
            self.startup_pending=false;
            if let Some(target)=backends::startup_model(&self.preferences,&self.snap.models,&self.snap.status) {
                self.action_with_policy(Some(target),ctx,true);
            } else {self.message="Startup load skipped: model unavailable or an existing workload was preserved.".into();}
        }
        let online = self.snap.error.is_none() && !self.snap.status.is_null() && self.refreshed.elapsed() < Duration::from_secs(12);
        let loaded = online && self.snap.status["loaded"].as_bool().unwrap_or(false);
        let active = self.snap.status.pointer("/activity/in_flight").and_then(Value::as_u64).unwrap_or(0) > 0;
        let transitioning = self.snap.status["transition"].is_string();
        self.update_guard_notice(online,loaded,transitioning);
        if self.log_dirty || self.last_log_read.elapsed() >= Duration::from_millis(750) {
            if !self.paused || self.log_dirty { self.logs = self.log_path().map(|p|tail(&p)).unwrap_or_default(); }
            self.log_dirty=false;
            let engine_log=self.engine_path().map(|p|tail(&p)).unwrap_or_default();
            let re=RATE.get_or_init(|| regex::Regex::new(r"prompt (?:eval time|processing)[^\n]*?([0-9]+\.[0-9]+) tokens per second").unwrap());
            self.prefill=re.captures_iter(&engine_log).last().map(|v| format!("{} tok/s", &v[1])).unwrap_or("—".into());
            let decode=DECODE.get_or_init(|| regex::Regex::new(r"([0-9]+\.[0-9]+) tokens per second").unwrap());
            self.last_decode=engine_log.lines().filter(|l| l.contains("eval time") && !l.contains("prompt")).filter_map(|l| decode.captures(l)).last().map(|v| format!("{} tok/s",&v[1])).unwrap_or("—".into());
            self.last_log_read=Instant::now();
        }
        self.render(ctx, online, loaded, active, transitioning);
        self.dialogs(ctx,online,active,transitioning);
        self.backend_dialog(ctx);
        self.benchmark_dialog(ctx);
        self.loading_overlay(ctx,online);
        ctx.request_repaint_after(Duration::from_millis(750));
    }
}
fn main() -> eframe::Result {
    eframe::run_native("Interfence Engine", eframe::NativeOptions { viewport: egui::ViewportBuilder::default().with_icon(brand::window_icon()).with_inner_size([1320., 860.]).with_min_inner_size([1024., 700.]), ..Default::default() }, Box::new(|ctx| Ok(Box::new(App::new(ctx)))))
}
#[cfg(test)]
mod client_tests {
    use super::*;
    #[test] fn startup_does_not_mask_authentication_or_identity_errors() {
        assert!(startup_required(Err(ApiError::local("Controller HTTP 401: API key required"))).is_err());
        assert!(startup_required(Ok(json!({"service":"other","controller":1}))).is_err());
        assert!(!startup_required(Ok(json!({"service":"strata","controller":1}))).unwrap());
        assert!(startup_required(Err(ApiError {message:"Connection refused".into(),unavailable:true})).unwrap());
    }
    #[test] fn fresh_worker_refusal_after_an_eligible_snapshot_has_zero_peer_interactions() {
        let installed=json!([{
            "model":"fixture-model","context":4096,"config":"strata-fixture.json",
            "startable":true,"launcher":"run-qwen4-fixture.bat","unavailable":null
        }]);
        let row=model::installed_official_model(&installed[0]);
        let snapshot=json!({"up":false,"state":"stopped","models":[],"installed":installed,"reason":null});
        // The snapshot may suppress, but it cannot authorize the peer: it only
        // says Ready here, and the fresh worker observation decides again.
        assert!(matches!(official::start_decision(&snapshot,&row),official::StartDecision::Ready));
        for fresh_error in [
            "Port 8083 answered but could not be verified as the official engine: it answered HTTP 401. No engine was started.",
            "The verified launcher no longer binds this configuration; nothing was started.",
        ] {
            let peer_calls=std::cell::Cell::new(0);
            let result=official_start_worker(
                || Err(fresh_error.to_string()),
                || {peer_calls.set(peer_calls.get()+1);Ok(())},
                |_| {peer_calls.set(peer_calls.get()+1);Ok("launched".into())},
            );
            assert!(result.is_err());
            assert_eq!(peer_calls.get(),0,"no peer or launch may run after a fresh refusal");
        }
        let peer_calls=std::cell::Cell::new(0);
        let result=official_start_worker(
            || Ok(official::FreshStart::AlreadyLoaded),
            || {peer_calls.set(peer_calls.get()+1);Ok(())},
            |_| {peer_calls.set(peer_calls.get()+1);Ok(String::new())},
        );
        assert_eq!(result.unwrap(),"The official engine is already running.");
        assert_eq!(peer_calls.get(),0);
    }
    #[test] fn controller_load_refuses_a_positive_official_peer_without_touching_the_controller() {
        let controller_calls=std::cell::Cell::new(0);
        for refusal in [
            "The official engine is already serving fixture-model. Stop it from its own owner before loading through the shared controller; it is not stopped or unloaded automatically.",
            "Port 8083 answered but could not be verified as the official engine: it answered HTTP 401. Stop its owner explicitly before loading through the shared controller; nothing was stopped automatically.",
            "The state of port 8083 is unknown: it did not answer. Refusing to touch the shared controller while the official engine cannot be ruled out; nothing was stopped automatically.",
        ] {
            let result=controller_load_worker(
                || Err(refusal.to_string()),
                || {controller_calls.set(controller_calls.get()+1);Ok(())},
            );
            assert_eq!(result.unwrap_err(),refusal);
        }
        assert_eq!(controller_calls.get(),0,"the controller must not be touched while the official engine is not positively stopped");
        assert!(controller_load_worker(|| Ok(()), || {controller_calls.set(controller_calls.get()+1);Ok(())}).is_ok());
        assert_eq!(controller_calls.get(),1);
    }
    #[test] fn peer_readiness_is_fail_closed_and_never_unloads() {
        // Both the header row and the sidebar pass this same procedure.
        let calls=std::cell::Cell::new(0);
        // Verified offline: both endpoints positively refused. Status (which
        // would fail without a credential) must not be consulted.
        assert!(controller_peer_ready_from(SocketState::Refused,SocketState::Refused,||{calls.set(calls.get()+1);Err(ApiError::local("Protected controller key unavailable"))}).is_ok());
        assert_eq!(calls.get(),0);
        // A refused controller is not offline while its private backend lives
        // or cannot be observed.
        assert!(controller_peer_ready_from(SocketState::Refused,SocketState::Listening,||{calls.set(calls.get()+1);Ok(json!({}))}).is_err());
        assert!(controller_peer_ready_from(SocketState::Refused,SocketState::Unknown,||{calls.set(calls.get()+1);Ok(json!({}))}).is_err());
        // Unknown controller state is neither offline nor authenticated.
        assert!(controller_peer_ready_from(SocketState::Unknown,SocketState::Refused,||{calls.set(calls.get()+1);Ok(json!({}))}).is_err());
        assert_eq!(calls.get(),0);
        // Listening but status fails (auth, key, timeout): refuse.
        assert!(controller_peer_ready_from(SocketState::Listening,SocketState::Refused,||Err(ApiError::local("Controller HTTP 401: API key required"))).is_err());
        // Foreign service identity: refuse.
        assert!(controller_peer_ready_from(SocketState::Listening,SocketState::Refused,||Ok(json!({"service":"other","controller":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":0}}))).is_err());
        // Missing explicit flags: refuse.
        assert!(controller_peer_ready_from(SocketState::Listening,SocketState::Refused,||Ok(json!({"service":"strata","controller":1,"loaded":false}))).is_err());
        // Actively loaded: explicit refusal naming the model, never an unload.
        let active=json!({"service":"strata","controller":1,"loaded":true,"loaded_model":"cybertiel-profile","transition":null,"retiring":false,"activity":{"in_flight":0}});
        let refusal=controller_peer_ready_from(SocketState::Listening,SocketState::Refused,||Ok(active)).unwrap_err();
        assert!(refusal.contains("cybertiel-profile") && refusal.contains("Unload") && refusal.contains("not unloaded automatically"),"{refusal}");
        // Transition, retirement or in-flight work: refuse.
        for status in [
            json!({"service":"strata","controller":1,"loaded":false,"loaded_model":null,"transition":"loading","retiring":false,"activity":{"in_flight":0}}),
            json!({"service":"strata","controller":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":true,"activity":{"in_flight":0}}),
            json!({"service":"strata","controller":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":2}}),
        ] {
            assert!(controller_peer_ready_from(SocketState::Listening,SocketState::Refused,||Ok(status)).is_err());
        }
        // Exact authenticated unloaded status is ready only when the private
        // backend also positively refused; each other state is refused alone.
        let unloaded=json!({"service":"strata","controller":1,"loaded":false,"loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":0}});
        for backend in [SocketState::Listening,SocketState::Unknown] {
            assert!(controller_peer_ready_from(SocketState::Listening,backend,||Ok(unloaded.clone())).is_err(),"backend {backend:?} must be refused");
        }
        assert!(controller_peer_ready_from(SocketState::Listening,SocketState::Refused,||Ok(unloaded)).is_ok());
    }
    #[test] fn both_official_entrypoints_share_the_fail_closed_gate() {
        // The model row passes a specific model; the sidebar passes None.
        for requested in [Some("fixture-model"),None] {
            let peer_calls=std::cell::Cell::new(0);
            let result=official_start_with(
                requested,
                |_| Err("Port 8083 answered but could not be verified as the official engine: it answered HTTP 401. No engine was started.".to_string()),
                || {peer_calls.set(peer_calls.get()+1);Ok(())},
                |_| {peer_calls.set(peer_calls.get()+1);Ok("launched".into())},
            );
            assert!(result.is_err());
            assert_eq!(peer_calls.get(),0,"requested={requested:?} must not touch the peer");
        }
    }
}

#[cfg(test)]
mod origin_tests {
    use super::valid_origin;

    #[test]
    fn controller_origin_defaults_and_accepts_only_owned_targets() {
        assert_eq!(valid_origin(None).unwrap(), "http://192.168.0.13:8082");
        assert_eq!(valid_origin(Some("http://192.168.0.13:8082".into())).unwrap(), "http://192.168.0.13:8082");
        assert_eq!(valid_origin(Some("http://127.0.0.1:8082".into())).unwrap(), "http://127.0.0.1:8082");
        for refused in ["http://10.0.0.5:8082", "https://127.0.0.1:8082", "http://127.0.0.1:", "http://127.0.0.1:8082.evil"] {
            assert!(valid_origin(Some(refused.into())).is_err(), "{refused} must refuse");
        }
    }
}
