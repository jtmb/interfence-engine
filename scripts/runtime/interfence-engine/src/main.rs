#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use eframe::egui::{self, Color32, RichText};
use serde_json::{json, Value};
use std::{fs, io::{Read, Seek, SeekFrom}, path::{Path, PathBuf}, sync::{mpsc, OnceLock}, thread, time::{Duration, Instant}};
mod ui;
mod model;
mod brand;
mod backends;
mod guards;
mod loading;
mod benchmarks;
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
#[derive(Debug)]
struct ApiError { message: String, unavailable: bool }
impl ApiError {
    fn local(message: impl Into<String>) -> Self { Self { message: message.into(), unavailable: false } }
}
impl From<ApiError> for String { fn from(error: ApiError) -> Self { error.message } }
fn api(method: &str, route: &str, body: Option<Value>) -> Result<Value, ApiError> {
    // Fixed, owner-approved controller. Never transmit its key to a user-entered URL.
    let token = key().map_err(ApiError::local)?;
    let agent = ureq::AgentBuilder::new().try_proxy_from_env(false).redirects(0).timeout_connect(Duration::from_secs(2)).timeout_read(Duration::from_secs(if method == "GET" { 4 } else { 600 })).build();
    let request = agent.request(method, &format!("http://192.168.0.13:8082{route}")).set("Authorization", &format!("Bearer {token}"));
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
struct Snapshot { status: Value, metrics: Value, catalog: Value, guard_settings: Value, benchmarks:Value, models: Vec<Model>, error: Option<String> }
enum Event { Snapshot(Snapshot), Action(Result<String, String>), BackendUpdate(usize,Result<Value,String>), GuardSettingsSaved(Result<Value,String>), Benchmark(Result<Value,String>) }
fn snapshot() -> Snapshot {
    let mut s=Snapshot { models:model::local_models(), ..Default::default() };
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
    load_target:Option<String>,load_started:Option<Instant>,last_guard_failure:String,
    guard_draft:Value,guard_revision:String,guard_dirty:bool,
    preferences:Value,startup_pending:bool,backend_updates:[Value;2],backend_confirm:Option<(usize,bool)>,
    view: usize, inspect: bool, action_error: bool,
    logo: egui::TextureHandle,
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
        Self {bench:benchmarks::State::default(),load_target:None,load_started:None,last_guard_failure:String::new(),guard_draft:Value::Null,guard_revision:String::new(),guard_dirty:false,preferences,startup_pending,backend_updates:[Value::Null,Value::Null],backend_confirm:None, view, inspect: false, action_error:false, logo:brand::texture(&ctx.egui_ctx), snap: Snapshot {models:model::local_models(),..Default::default()}, selected: String::new(), filter: String::new(), log_filter: String::new(), log_source: 0,
            logs: String::new(), follow: true, paused: false, log_dirty:true, busy: false, message: "Connecting to the existing controller…".into(), confirm: None, tx, rx, refresh_tx, refreshed: Instant::now(), last_log_read: Instant::now()-Duration::from_secs(2), prefill: "—".into(), last_decode: "—".into() }
    }
    fn action(&mut self, target: Option<String>, ctx: &egui::Context) {
        self.action_with_policy(target,ctx,false);
    }
    fn action_with_policy(&mut self, target: Option<String>, ctx: &egui::Context,only_if_unloaded:bool) {
        let load=target.is_some();
        self.load_target=target.clone();self.load_started=if load {Some(Instant::now())} else {None};
        self.busy = true; self.action_error=false; self.message = if load { "Starting controller if needed, then loading the selected profile…" } else { "Unloading through the shared controller…" }.into();
        let tx = self.tx.clone(); let id = target.unwrap_or_default(); let ctx = ctx.clone(); let refresh=self.refresh_tx.clone();
        thread::spawn(move || {
            let r=(|| {if load {
                    if !model::local_models().iter().any(|model|model.id==id) {return Err("Model is outside the owned library or no longer available.".into());}
                    ensure_controller()?;
                }
                let value=api("POST",if load {"/v1/load"} else {"/v1/unload"},Some(if load {json!({"model":id,"only_if_unloaded":only_if_unloaded})} else {json!({})}))?;
                if value["loaded"].as_bool()!=Some(load) || (load && value["loaded_model"].as_str()!=Some(id.as_str())) {return Err("Controller did not confirm the requested model state. Inspect logs before retrying.".into());}
                Ok(if load {"Model loaded. Ready for inference."} else {"Model unloaded. Controller remains available."}.into())})();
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
}
impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        while let Ok(event) = self.rx.try_recv() {
            match event {
                Event::Snapshot(s) => { if !s.models.iter().any(|m|m.id==self.selected) { self.selected = s.models.iter().find(|m|Some(m.id.as_str())==s.status["loaded_model"].as_str()).or_else(||s.models.first()).map(|m|m.id.clone()).unwrap_or_default(); } if s.error.is_none() && self.message.starts_with("Connecting") { self.message="Connected. Models load only when you choose Load.".into(); } self.accept_guard_document(&s.guard_settings); self.snap = s; self.refreshed = Instant::now(); },
                Event::Action(r) => { self.load_target=None;self.load_started=None;self.busy = false; self.action_error=r.is_err(); self.message = match r { Ok(message) => message, Err(e) => e }; },
                Event::BackendUpdate(index,result)=>{self.busy=false;self.action_error=result.is_err();match result {Ok(value)=>{self.backend_updates[index]=value;self.message="Backend update result ready. Activation is a separate, explicit action.".into();},Err(error)=>self.message=error};},
                Event::GuardSettingsSaved(result)=>{self.busy=false;self.action_error=result.is_err();match result {Ok(value)=>{self.guard_dirty=false;self.accept_guard_document(&value);self.message="Memory guards saved. They apply on the next model load; current work was not interrupted.".into();},Err(error)=>self.message=error};},
                Event::Benchmark(result)=>{self.busy=false;self.bench.message=match result {Ok(_)=>"Request accepted. Live state and results are shown below.".into(),Err(error)=>error};},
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
    eframe::run_native("interfence-engine", eframe::NativeOptions { viewport: egui::ViewportBuilder::default().with_icon(brand::window_icon()).with_inner_size([1320., 860.]).with_min_inner_size([1024., 700.]), ..Default::default() }, Box::new(|ctx| Ok(Box::new(App::new(ctx)))))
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
}
