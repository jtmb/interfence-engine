use super::*;

pub(super) fn settings()->Value {
    fs::read_to_string(Path::new(ROOT).join("interfence-engine/settings.json")).ok()
        .and_then(|s|serde_json::from_str::<Value>(&s).ok()).filter(Value::is_object).unwrap_or_else(||json!({"start_llamacpp":false,"startup_model":""}))
}
pub(super) fn startup_model(preferences:&Value,models:&[Model],status:&Value)->Option<String> {
    if preferences["start_llamacpp"]!=true || status["loaded"]==true || status["transition"].is_string() ||
        status.pointer("/activity/in_flight").and_then(Value::as_u64).unwrap_or(0)>0 {return None;}
    let target=preferences["startup_model"].as_str()?;
    models.iter().find(|model|model.id==target && model.engine=="llamacpp").map(|model|model.id.clone())
}
fn save(value:&Value)->Result<(),String> {
    let path=Path::new(ROOT).join("interfence-engine/settings.json");let next=path.with_extension("next.json");
    fs::write(&next,serde_json::to_vec_pretty(value).map_err(|_|"Could not encode startup settings")?).map_err(|_|"Could not save startup settings")?;
    fs::rename(next,path).map_err(|_|"Could not activate saved startup settings".into())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn startup_is_explicit_exact_model_and_preserves_existing_work() {
        let models=vec![Model {id:"owned".into(),engine:"llamacpp".into(),..Default::default()}];
        let prefs=json!({"start_llamacpp":true,"startup_model":"owned"});
        assert_eq!(startup_model(&prefs,&models,&json!({"loaded":false})),Some("owned".into()));
        for status in [json!({"loaded":true}),json!({"activity":{"in_flight":1}}),json!({"transition":"loading"})] {
            assert_eq!(startup_model(&prefs,&models,&status),None);
        }
        assert_eq!(startup_model(&json!({}),&models,&Value::Null),None);
        assert_eq!(startup_model(&json!({"start_llamacpp":true,"startup_model":"other"}),&models,&Value::Null),None);
    }
}
fn helper(action:&str,engine:&str,version:Option<&str>)->Result<Value,String> {
    let mut command=std::process::Command::new(Path::new(ROOT).join("candidate-0.1.75.2/control/python/python.exe"));
    command.arg("-B").arg(Path::new(ROOT).join("interfence-engine/control/backend_updates.py")).args([action,engine]);
    if let Some(version)=version {command.args(["--version",version]);}
    let output=command.current_dir(ROOT).env("TEMP",Path::new(ROOT).join("state/tmp"))
        .env("TMP",Path::new(ROOT).join("state/tmp")).env("TMPDIR",Path::new(ROOT).join("state/tmp"))
        .creation_flags(0x08000000).output().map_err(|_|"Could not run the owned backend updater")?;
    let value:Value=serde_json::from_slice(&output.stdout).map_err(|_|"Updater did not return a valid result; current backend preserved")?;
    if !output.status.success() {return Err(value["error"].as_str().unwrap_or("Backend update failed; current runtime preserved").into());}
    Ok(value)
}

impl App {
    pub(super) fn update_backend(&mut self,index:usize,action:&str,ctx:&egui::Context) {
        self.busy=true;self.action_error=false;
        self.message=match action {"check"=>"Checking official backend releases…","install"=>"Downloading and verifying a side-by-side backend. Current models are untouched…",_=>"Updating backend selection without loading a model…"}.into();
        let engine=if index==0 {"llamacpp"} else {"strata"};let action=action.to_string();
        let version=self.backend_updates[index]["version"].as_str().unwrap_or("").to_string();
        let tx=self.tx.clone();let repaint=ctx.clone();
        thread::spawn(move|| {
            let result=if action=="activate" || action=="rollback" {
                api("POST","/v1/backend-updates/activate",Some(json!({"engine":engine,"version":version,"rollback":action=="rollback"})))
                    .map_err(String::from).and_then(|_|helper("check",engine,None))
            } else {helper(&action,engine,if action=="install" {Some(&version)} else {None})};
            let _=tx.send(Event::BackendUpdate(index,result));repaint.request_repaint();
        });
    }
    pub(super) fn backend_settings(&mut self,ui:&mut egui::Ui,ctx:&egui::Context,online:bool,loaded:bool,active:bool,transitioning:bool) {
        ui.heading("Model storage");ui.monospace(r"F:\Strata-data\models");
        ui.label("Only registered models in this folder appear in the loader. LM Studio's library is excluded.");
        ui.add_space(18.);ui.separator();ui.add_space(12.);ui.heading("Startup");
        let before=self.preferences.clone();let mut enabled=self.preferences["start_llamacpp"].as_bool().unwrap_or(false);
        ui.checkbox(&mut enabled,"Start llama.cpp on app startup");self.preferences["start_llamacpp"]=json!(enabled);
        let mut model=self.preferences["startup_model"].as_str().unwrap_or("").to_string();
        egui::ComboBox::from_id_salt("startup-model").selected_text(self.snap.models.iter().find(|m|m.id==model).map(|m|m.title.as_str()).unwrap_or("Choose a llama.cpp model")).show_ui(ui,|ui| {
            for item in self.snap.models.iter().filter(|m|m.engine=="llamacpp") {ui.selectable_value(&mut model,item.id.clone(),&item.title);}
        });
        self.preferences["startup_model"]=json!(model);
        ui.small("Opt-in. Uses this exact model, skips a busy/already-loaded engine, and never changes the Windows login startup.");
        if self.preferences!=before {if let Err(error)=save(&self.preferences) {self.preferences=before;self.message=error;self.action_error=true;}}
        ui.add_space(18.);ui.separator();ui.add_space(12.);ui.heading("Backend updates");
        ui.label("Explicit downloads, publisher SHA-256 checks, side-by-side versions and rollback. Unload before activation.");
        for index in 0..2 {
            ui.add_space(14.);ui.heading(if index==0 {"llama.cpp · Windows Vulkan x64"} else {"Strata · Windows HIP RDNA3"});
            let info=self.backend_updates[index].clone();
            if info.is_null() {ui.label("Version not checked yet");}
            else if let Some(active)=info.pointer("/active/version").and_then(Value::as_str) {ui.label(format!("Selected update: {active}"));}
            else {ui.label("Current: bundled / profile-pinned backend");}
            if let Some(version)=info["version"].as_str() {ui.label(format!("Available: {version}{}",if info["nightly"].as_bool()==Some(true) {" · nightly build"} else {""}));}
            ui.small(if index==0 {"Standard profiles only. Patched CyberTiel/MTP profiles remain on their qualified runtime."} else {"Updates the engine, not the controller, app, model weights or saved placement settings."});
            ui.horizontal(|ui| {
                if ui.add_enabled(!self.busy,egui::Button::new("Check for updates")).clicked() {self.update_backend(index,"check",ctx);}
                if ui.add_enabled(!self.busy && info["version"].is_string() && info["installed"]!=true,egui::Button::new("Download & verify")).clicked() {self.update_backend(index,"install",ctx);}
                if ui.add_enabled(!self.busy && online && !loaded && !active && !transitioning && info["installed"]==true,egui::Button::new("Activate update…")).clicked() {self.backend_confirm=Some((index,false));}
                if ui.add_enabled(!self.busy && online && !loaded && !active && !transitioning && info["active"].is_object(),egui::Button::new("Roll back…")).clicked() {self.backend_confirm=Some((index,true));}
            });
        }
        ui.add_space(16.);if self.busy {ui.spinner();}ui.label(&self.message);
    }
    pub(super) fn backend_dialog(&mut self,ctx:&egui::Context) {
        if let Some((index,rollback))=self.backend_confirm {
            egui::Window::new(if rollback {"Roll back backend?"} else {"Activate verified backend?"}).collapsible(false).resizable(false).anchor(egui::Align2::CENTER_CENTER,[0.,0.]).show(ctx,|ui| {
                ui.label(if index==0 {"llama.cpp · standard profiles"} else {"Strata · HIP RDNA3"});
                ui.label("The model must be unloaded. The controller rechecks under its queue lock. No model is loaded or build resumed by this action.");
                ui.horizontal(|ui| {
                    if ui.button("Cancel").clicked() {self.backend_confirm=None;}
                    if ui.button(if rollback {"Roll back"} else {"Activate"}).clicked() {self.backend_confirm=None;self.update_backend(index,if rollback {"rollback"} else {"activate"},ctx);}
                });
            });
        }
    }
}
