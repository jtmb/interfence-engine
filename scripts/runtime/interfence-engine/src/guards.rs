use super::*;

fn byte_text(value:&Value)->String {
    value.as_f64().map(|n|if n==0. {"0 MB · disabled".into()} else {format!("{:.3} MB",n/1_000_000.)}).unwrap_or_else(||"Profile default".into())
}

impl App {
    pub(super) fn accept_guard_document(&mut self,document:&Value) {
        if !self.guard_dirty && document["values"].is_object() {
            self.guard_draft=document["values"].clone();
            self.guard_revision=document["revision"].as_str().unwrap_or("").into();
        }
    }

    fn save_guard_settings(&mut self,ctx:&egui::Context) {
        self.busy=true;self.action_error=false;
        self.message="Saving interactive memory guards; no model restart or load…".into();
        let body=json!({"values":self.guard_draft,"revision":self.guard_revision});
        let tx=self.tx.clone();let refresh=self.refresh_tx.clone();let ctx=ctx.clone();
        thread::spawn(move || {
            let result=api("POST","/v1/guard-settings",Some(body)).map_err(String::from);
            let _=tx.send(Event::GuardSettingsSaved(result));let _=refresh.send(());ctx.request_repaint();
        });
    }

    pub(super) fn guard_settings(&mut self,ui:&mut egui::Ui,ctx:&egui::Context,online:bool,loaded:bool,active:bool,transitioning:bool) {
        let document=self.snap.guard_settings.clone();
        ui.heading("Interactive limits");
        ui.label("Saved in the controller, shared by app and OpenCode. Benchmarks keep their separate, fixed rules.");
        ui.label(document["scope"].as_str().unwrap_or("Managed interactive llama.cpp only."));
        ui.label("MB means 1,000,000 bytes. A zero RAM / commit / GPU reserve disables that reserve.");
        ui.label(egui::RichText::new("Applies on the NEXT model load. Saving never interrupts a loaded model.").color(ACCENT));
        if !document["values"].is_object() {
            ui.colored_label(Color32::from_rgb(228,174,180),document["api_error"].as_str().unwrap_or("Connect the controller to read its memory guard settings."));
            if ui.button("Refresh settings").clicked() {let _=self.refresh_tx.send(());}
            return;
        }
        if let Some(error)=document["validation_error"].as_str() {
            ui.colored_label(Color32::from_rgb(228,174,180),format!("Saved configuration is invalid: {error}. Model loading is blocked until you save valid settings."));
        }
        if self.guard_dirty && document["revision"].as_str()!=Some(self.guard_revision.as_str()) {
            ui.colored_label(Color32::from_rgb(228,174,180),"Settings changed in another window. Reload saved values before saving.");
        }
        ui.add_space(10.);
        let fields=document["fields"].as_array().cloned().unwrap_or_default();
        ui.add_enabled_ui(!self.busy,|ui| {
            for field in &fields {
                let Some(key)=field["key"].as_str() else {continue;};
                let kind=field["kind"].as_str().unwrap_or("");
                ui.push_id(key,|ui| {
                    ui.label(egui::RichText::new(field["label"].as_str().unwrap_or(key)).strong()).on_hover_text(key);
                    ui.horizontal_wrapped(|ui| {
                        let value=&mut self.guard_draft[key];
                        if kind.starts_with("optional_") {
                            let mut inherited=value.is_null();
                            if ui.checkbox(&mut inherited,"Use profile default").changed() {
                                *value=if inherited {Value::Null} else if kind.ends_with("bool") {json!(true)} else {json!(1_073_741_824_u64)};
                                self.guard_dirty=true;
                            }
                        }
                        if !value.is_null() {
                            if kind.ends_with("bool") {
                                let mut enabled=value.as_bool().unwrap_or(false);
                                if ui.checkbox(&mut enabled,"Enabled").changed() {*value=json!(enabled);self.guard_dirty=true;}
                            } else {
                                let bytes=kind.ends_with("bytes");let scale=if bytes {1_000_000.} else {1.};
                                let mut number=value.as_f64().unwrap_or(0.)/scale;
                                let range=field["minimum"].as_f64().unwrap_or(0.)/scale..=field["maximum"].as_f64().unwrap_or(0.)/scale;
                                if ui.add(egui::DragValue::new(&mut number).range(range).speed(if bytes {1.} else {0.1}).max_decimals(if bytes {6} else {2}).suffix(if bytes {" MB"} else {" seconds"})).changed() {
                                    *value=if bytes {json!((number*scale).round() as u64)} else {json!(number)};self.guard_dirty=true;
                                }
                            }
                        }
                    });
                    ui.add_space(7.);
                });
            }
        });
        ui.separator();
        let can_save=online && !active && !transitioning && !self.busy && self.guard_dirty;
        ui.horizontal_wrapped(|ui| {
            if ui.add_enabled(can_save,egui::Button::new("Save memory guards").fill(ACCENT)).clicked() {self.save_guard_settings(ctx);}
            if ui.add_enabled(!self.busy,egui::Button::new("Reload saved values")).clicked() {
                self.guard_dirty=false;self.accept_guard_document(&document);let _=self.refresh_tx.send(());
            }
            if ui.add_enabled(!self.busy,egui::Button::new("Restore 200 MB defaults")).clicked() {
                for field in &fields {if let Some(key)=field["key"].as_str() {self.guard_draft[key]=field["default"].clone();}}
                self.guard_dirty=true;
            }
            ui.label(if self.guard_dirty {"Unsaved changes"} else {"Saved values"});
        });
        if active || transitioning {ui.label("Wait for the active operation before saving. No work will be interrupted.");}
        ui.add_space(10.);ui.label(&self.message);
        ui.separator();ui.heading(if loaded {"Effective limits · currently loaded model"} else {"Limits captured by last load"});
        let current=&self.snap.status["load_memory_guard"];
        if current.is_object() {
            if let Some(mode)=current["allocation_policy"]["effective_mode"].as_str() {
                ui.colored_label(ACCENT,format!("Effective weight loading: {mode}"));
                ui.label(current["allocation_policy"]["explanation"].as_str().unwrap_or(""));
                if let Some(tradeoff)=current["allocation_policy"]["tradeoff"].as_str() {ui.small(tradeoff);}
            }
            if let Some(state)=current["residency"]["state"].as_str() {
                ui.colored_label(ACCENT,format!("Residency feedback: {state}"));
                ui.label(current["residency"]["message"].as_str().unwrap_or(""));
                if current["residency"]["effective_gpu_request_headroom_bytes"].is_number() {
                    ui.small(format!("Live request GPU target: {} · load-admission reserve unchanged",byte_text(&current["residency"]["effective_gpu_request_headroom_bytes"])));
                }
                ui.small("Adjusts request scheduling and measured memory references, not weights/context/GPU layers. Active inference is not cancelled.");
            }
            if let Some(policy)=current["effective_interactive_policy"].as_object() {
                for field in &fields {
                    let Some(key)=field["key"].as_str() else {continue;};
                    if let Some(value)=policy.get(key) {
                        let rendered=if field["kind"].as_str().unwrap_or("").ends_with("bytes") {byte_text(value)} else {value.to_string()};
                        ui.label(format!("{}: {rendered}",field["label"].as_str().unwrap_or(key)));
                    }
                }
            } else {
                for (key,label) in [("startup_admission_bytes","RAM load"),("early_stop_bytes","RAM stop"),("startup_commit_admission_bytes","Commit load"),("commit_early_stop_bytes","Commit stop"),("dedicated_vram_reserve_bytes","Dedicated GPU reserve")] {
                    if !current[key].is_null() {ui.label(format!("{label}: {}",byte_text(&current[key])));}
                }
            }
            if let Some(reason)=current["reason"].as_str() {ui.colored_label(Color32::from_rgb(228,174,180),format!("Last stop: {reason}"));}
            if current["violation"].is_object() {
                let violation=&current["violation"];
                ui.label(format!("{} · observed {} · configured {}",violation["setting"].as_str().unwrap_or("Limit"),byte_text(&violation["observed_bytes"]),byte_text(&violation["limit_bytes"])));
            }
        } else {ui.label("No managed model has been loaded in this controller yet. Profile-default GPU values resolve when loading.");}
        ui.separator();ui.label(document["fixed_checks"].as_str().unwrap_or(""));
        ui.label("Physical RAM is not Windows commit. Commit is allocation capacity backed by RAM and pagefiles; this does not change your pagefile.");
        ui.small(format!("Settings: {}",document["storage"].as_str().unwrap_or("")));
        if self.action_error {ui.colored_label(Color32::from_rgb(228,174,180),&self.message);}
        ui.add_space(16.);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn bytes_display_decimal_mb_and_explicit_zero() {
        // No app worker or native window is created by this value-level contract.
        assert_eq!(byte_text(&json!(200_000_000_u64)),"200.000 MB");
        assert_eq!(byte_text(&Value::Null),"Profile default");
        assert!(byte_text(&json!(0)).contains("disabled"));
    }
}
