use super::*;

fn byte_text(value:&Value)->String {
    value.as_f64().map(|n|if n==0. {"0 MB · disabled".into()} else {format!("{:.3} MB",n/1_000_000.)}).unwrap_or_else(||"Profile default".into())
}

fn measured_bytes(value: &Value, missing: &str) -> String {
    value.as_f64().map_or_else(|| missing.into(), |bytes| format!("{:.3} MB", bytes / 1_000_000.))
}

fn load_residency(ui: &mut egui::Ui, current: &Value, online: bool) {
    let allocation = &current["allocation_policy"];
    let saved = allocation["saved_mode"].as_str()
        .or(allocation["original_mode"].as_str())
        .or(allocation["requested_mode"].as_str()).unwrap_or("Unknown");
    let effective = allocation["effective_mode"].as_str().unwrap_or("Unknown");
    ui.label(format!("Saved weight loading: {saved}"));
    ui.colored_label(ACCENT, format!("Effective weight loading: {effective}"));
    if let Some(explanation) = allocation["explanation"].as_str() { ui.label(explanation); }
    if let Some(tradeoff) = allocation["tradeoff"].as_str() { ui.small(tradeoff); }

    let feedback = &current["residency"];
    let physical = current.get("physical_residency").filter(|value| value.is_object())
        .unwrap_or(&feedback["physical_residency"]);
    ui.add_space(8.);
    ui.strong("Physical RAM adaptation");
    let adapter = physical["adapter"].as_str();
    let supported = physical["supported"].as_bool().or(adapter.map(|_| true));
    ui.label(match supported {
        Some(true) => "RAM adaptation support: Supported",
        Some(false) => "RAM adaptation support: Unsupported",
        None => "RAM adaptation support: Unknown",
    });
    if let Some(adapter) = adapter { ui.small(format!("RAM adapter: {adapter}")); }
    let state = physical["state"].as_str();
    let enabled = physical["enabled"].as_bool()
        .or(state.filter(|state| matches!(*state, "bounded" | "os_default")).map(|_| true));
    ui.label(match enabled {
        Some(true) => "RAM adaptation enabled: Yes",
        Some(false) => "RAM adaptation enabled: No",
        None => "RAM adaptation enabled: Unknown",
    });
    let historical = matches!(current["state"].as_str(), Some("unloaded" | "stopped"));
    let activity = match (physical["active"].as_bool(), state) {
        _ if !online => "Unknown · controller status is stale",
        _ if historical => "Inactive · last load only",
        (Some(false) | None, Some("os_default")) => "OS default · no working-set cap",
        (Some(false), _) => "Inactive",
        (_, Some("bounded")) => "Active · working set capped",
        (Some(true), _) => "Active",
        (None, _) => "Unknown",
    };
    ui.label(format!("RAM adaptation state: {activity}"));
    if let Some(reason) = physical["unavailable_reason"].as_str() {
        ui.label(format!("RAM adaptation unavailable: {reason}"));
    } else if supported == Some(false) {
        ui.small("The controller reports no physical RAM adapter support for this load.");
    } else if enabled == Some(false) {
        ui.small("Physical RAM adaptation is disabled for this load.");
    } else if !physical.is_object() {
        ui.small("The controller did not report physical RAM adapter status for this load.");
    }
    let cap_missing = if state == Some("os_default") { "None (OS default)" } else { "Unknown" };
    ui.label(format!("Target free RAM: {}", measured_bytes(&physical["target_free_ram_bytes"], "Unknown")));
    let cap_label = if !online || historical { "Last observed working-set cap" } else { "Working-set cap" };
    ui.label(format!("{cap_label}: {}", measured_bytes(&physical["effective_maximum_working_set_bytes"], cap_missing)));
    let adjustment = physical.get("last_adjustment").filter(|value| value.is_object())
        .or_else(|| physical["recent_adjustments"].as_array().and_then(|events| events.last()));
    let adjustment = match adjustment {
        Some(event) => match event["operation"].as_str() {
            Some("bound") => format!("Set cap to {}", measured_bytes(&event["maximum_bytes"], "unknown size")),
            Some("restore") => "Restored OS defaults".into(),
            Some(operation) => operation.into(),
            None => "Unknown".into(),
        },
        None if physical["verified_adjustments"].as_u64() == Some(0) => "None recorded".into(),
        None => "Unknown".into(),
    };
    ui.label(format!("Last RAM adjustment: {adjustment}"));

    ui.add_space(8.);
    ui.strong("Request admission");
    let admission = feedback["state"].as_str().unwrap_or("Unknown");
    let admission_label = if online { "Request admission state" } else { "Last reported request admission state" };
    ui.label(format!("{admission_label}: {admission}"));
    // Combined feedback messages can contain RAM adapter details already shown above.
    let gpu = current.get("gpu_request_admission").filter(|value| value.is_object())
        .unwrap_or(&feedback["gpu_request_admission"]);
    if let Some(state) = gpu["state"].as_str() {
        let label = if online { "GPU request admission state" } else { "Last reported GPU request admission state" };
        ui.small(format!("{label}: {state}"));
    }
    let target = gpu.get("target_free_gpu_bytes").unwrap_or(&feedback["effective_gpu_request_headroom_bytes"]);
    if target.is_number() {
        let label = if online { "Request GPU target" } else { "Last reported request GPU target" };
        ui.small(format!("{label}: {} · load-admission reserve unchanged", measured_bytes(target, "Unknown")));
    }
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
        if official::is_official(&self.selected) {
            ui.label("These settings and status belong to the shared controller. The selected official engine runs separately.");
        }
        ui.label("MB means 1,000,000 bytes. A zero RAM / commit / GPU reserve disables that reserve.");
        ui.label(egui::RichText::new("Applies on the NEXT model load. Saving never interrupts a loaded model.").color(ACCENT));
        if !document["values"].is_object() {
            ui.colored_label(Color32::from_rgb(228,174,180),document["api_error"].as_str().unwrap_or("Connect the controller to read its memory guard settings."));
            if ui.button("Refresh settings").clicked() {let _=self.refresh_tx.send(());}
        } else {
            self.guard_editor(ui, ctx, &document, online && !active && !transitioning);
        }
        if active || transitioning {ui.label("Wait for the active operation before saving. No work will be interrupted.");}
        ui.add_space(10.);ui.label(&self.message);
        let fields = document["fields"].as_array().map(Vec::as_slice).unwrap_or_default();
        let current=&self.snap.status["load_memory_guard"];
        ui.separator();ui.heading(if !online && current.is_object() {
            "Shared controller · stale load record"
        } else if loaded {
            "Shared controller · current load"
        } else {
            "Shared controller · load record"
        });
        if current.is_object() {
            if let Some(profile) = current["managed_profile_id"].as_str() { ui.small(format!("Controller profile: {profile}")); }
            load_residency(ui, current, online);
            if let Some(policy)=current["effective_interactive_policy"].as_object() {
                for field in fields {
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
        } else if online {
            ui.label("The shared controller has no load record.");
        } else {
            ui.label("Shared controller load status is unavailable.");
        }
        ui.separator();ui.label(document["fixed_checks"].as_str().unwrap_or(""));
        ui.label("Physical RAM is not Windows commit. Commit is allocation capacity backed by RAM and pagefiles; this does not change your pagefile.");
        if let Some(storage) = document["storage"].as_str() { ui.small(format!("Settings: {storage}")); }
        if self.action_error {ui.colored_label(Color32::from_rgb(228,174,180),&self.message);}
        ui.add_space(16.);
    }

    fn guard_editor(&mut self, ui: &mut egui::Ui, ctx: &egui::Context, document: &Value, can_save: bool) {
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
        let can_save=can_save && !self.busy && self.guard_dirty;
        ui.horizontal_wrapped(|ui| {
            if ui.add_enabled(can_save,egui::Button::new("Save memory guards").fill(ACCENT)).clicked() {self.save_guard_settings(ctx);}
            if ui.add_enabled(!self.busy,egui::Button::new("Reload saved values")).clicked() {
                self.guard_dirty=false;self.accept_guard_document(document);let _=self.refresh_tx.send(());
            }
            if ui.add_enabled(!self.busy,egui::Button::new("Restore 200 MB defaults")).clicked() {
                for field in &fields {if let Some(key)=field["key"].as_str() {self.guard_draft[key]=field["default"].clone();}}
                self.guard_dirty=true;
            }
            ui.label(if self.guard_dirty {"Unsaved changes"} else {"Saved values"});
        });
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
