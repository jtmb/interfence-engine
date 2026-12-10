//! The Engines workspace.
//!
//! One page that shows what the app can actually verify about each serving
//! engine: the shared controller (8082 plus its private 19082 backend) and the
//! official Strata engine (8083). Starts reuse the existing [`App`] methods; the
//! shared controller can be stopped, or separately restarted while unloaded,
//! only through the owner-confirmed flows in [`controller_stop_ui`]. No process
//! is stopped by name, port or legacy route, and the official engine is never
//! started or stopped by a controller action.

use super::*;

/// Memory is only shown when the engine itself reports it. Host-wide totals
/// are never attributed to an engine, so today both engines say this.
const MEMORY_UNAVAILABLE: &str = "Unavailable · no engine-specific memory evidence is reported";
const LOG_SOURCES: [&str; 3] = ["Controller engine", "Controller errors", "Controller output"];
const WORKING_SET_LABEL: &str = "Backend process working set · last controller sample";

fn endpoint(address: std::net::SocketAddr) -> String {
    address.to_string()
}

pub(super) fn controller_endpoint() -> String {
    endpoint(controller_address())
}

pub(super) fn backend_endpoint() -> String {
    endpoint(backend_address())
}

pub(super) fn official_endpoint() -> String {
    official::BASE
        .strip_prefix("http://")
        .unwrap_or(official::BASE)
        .to_string()
}

/// Only a version the engine's own document reports. Never a compiled-in
/// constant and never a guess from a file name.
fn reported_version(document: &Value) -> Option<&str> {
    document
        .get("version")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|value| !value.is_empty())
}

#[derive(Debug, PartialEq, Eq)]
pub(super) struct ControllerFacts {
    pub verified: bool,
    pub state: String,
    pub activity: String,
    pub loaded_model: String,
    pub version: Option<String>,
}

/// Facts from the controller's own status document. `online` is the app's
/// existing freshness-and-identity check; a stale document is labelled stale,
/// never presented as current.
pub(super) fn controller_facts(status: &Value, online: bool) -> ControllerFacts {
    let identity = status["service"].as_str() == Some("strata") && status["controller"].as_u64() == Some(1);
    let verified = online && identity;
    let state = if verified {
        "Verified · controller online"
    } else if online {
        "Unverified · service identity mismatch"
    } else if status.is_null() {
        "Offline · no verified controller"
    } else {
        "Unverified · last status is stale"
    }
    .to_string();
    let activity = if !online {
        "Not observed".to_string()
    } else {
        match status.get("transition") {
            Some(Value::String(name)) => format!("Transition: {name}"),
            Some(Value::Null) => match status.get("retiring") {
                Some(Value::Bool(true)) => "Retiring the previous model".to_string(),
                Some(Value::Bool(false)) => {
                    match status.pointer("/activity/in_flight").and_then(Value::as_u64) {
                        Some(0) => "Idle · no transition".to_string(),
                        Some(count) => format!("{count} in-flight or queued"),
                        // A missing count is unknown, never idle.
                        None => "Unknown · activity not reported".to_string(),
                    }
                }
                _ => "Unknown · retirement state not reported".to_string(),
            },
            _ => "Unknown · transition state not reported".to_string(),
        }
    };
    let observed = match status["loaded"].as_bool() {
        Some(true) => status["loaded_model"]
            .as_str()
            .map(|id| format!("{id} · Loaded"))
            .unwrap_or_else(|| "Loaded · name not reported".to_string()),
        Some(false) => "No model loaded".to_string(),
        None if online => "Load state not reported".to_string(),
        None => "Not observed".to_string(),
    };
    let loaded_model = if verified || status.is_null() { observed } else { format!("Last observed: {observed}") };
    ControllerFacts { verified, state, activity, loaded_model, version: reported_version(status).map(str::to_string) }
}

#[derive(Debug, PartialEq, Eq)]
pub(super) struct OfficialFacts {
    pub verified: bool,
    pub running: bool,
    pub state: String,
    pub loaded_model: String,
    pub version: Option<String>,
}

/// Facts from the official engine inventory. `verified` is only true for a
/// positive observation: a live endpoint or a positive connection refusal.
pub(super) fn official_facts(inventory: &Value) -> OfficialFacts {
    let state = official::state(inventory);
    // A response on 8083 proves that something answered, not that it is the
    // owned official engine. Only a positive connection refusal is verified.
    let (label, verified, running) = match state {
        "live" => ("Endpoint responding · ownership unverified", false, true),
        "stopped" => ("Verified · stopped", true, false),
        "occupied" => ("Endpoint responding · ownership unverified", false, false),
        _ => ("Unreachable · state unknown", false, false),
    };
    let loaded_model = if running {
        official::loaded_model(inventory)
            .map(|id| format!("Endpoint reports: {id} · Loaded"))
            .unwrap_or_else(|| "Endpoint reports no Loaded model".to_string())
    } else if state == "stopped" {
        "No model loaded".to_string()
    } else {
        "Not observed".to_string()
    };
    OfficialFacts {
        verified,
        running,
        state: label.to_string(),
        loaded_model,
        version: reported_version(inventory).map(str::to_string),
    }
}

#[derive(Debug, PartialEq, Eq)]
pub(super) struct InstalledComponent {
    pub model: String,
    pub context: String,
    pub mapping: String,
}

/// Installed official-engine configurations from the existing inventory.
/// Entries without a trusted model name are ignored, and the launcher path is
/// never surfaced as a control: the guarded start resolves and revalidates it.
pub(super) fn installed_components(inventory: &Value) -> Vec<InstalledComponent> {
    inventory["installed"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|entry| {
            let model = entry["model"].as_str()?.trim();
            if model.is_empty() {
                return None;
            }
            let context = entry["context"]
                .as_u64()
                .filter(|value| *value > 0)
                .map(|value| if value % 1024 == 0 { format!("{}K", value / 1024) } else { value.to_string() })
                .unwrap_or_else(|| "not reported".to_string());
            let mapping = if entry["startable"].as_bool() == Some(true) {
                "Configured · mapped to the existing launcher".to_string()
            } else {
                entry["unavailable"]
                    .as_str()
                    .filter(|reason| !reason.is_empty())
                    .unwrap_or("Not mapped to the existing launcher")
                    .to_string()
            };
            Some(InstalledComponent { model: model.to_string(), context, mapping })
        })
        .collect()
}

/// Bounded, redacted preview of an existing log source. The caller passes the
/// already bounded `self.logs`; this only keeps the last lines and masks
/// Bearer token values. Everything else in a log line can still be sensitive,
/// so no other content is claimed safe.
pub(super) fn safe_log_lines(log: &str, maximum: usize) -> Vec<String> {
    if maximum == 0 {
        return Vec::new();
    }
    let hide = REDACT.get_or_init(|| regex::Regex::new(r"(?i)Bearer\s+\S+").unwrap());
    log.lines()
        .rev()
        .take(maximum)
        .collect::<Vec<_>>()
        .into_iter()
        .rev()
        .map(|line| hide.replace_all(line, "Bearer [redacted]").into_owned())
        .collect()
}

/// Absolute byte count with thousands separators, so an exact sample stays
/// readable without converting it into a claimed unit.
fn exact_bytes(bytes: u64) -> String {
    let digits = bytes.to_string();
    let mut text = String::with_capacity(digits.len() + digits.len() / 3);
    for (index, digit) in digits.chars().enumerate() {
        if index > 0 && (digits.len() - index) % 3 == 0 {
            text.push(',');
        }
        text.push(digit);
    }
    text
}

/// The backend process's last working-set sample, shown only while it is a
/// fresh observation of the active model. It is one sampled moment, not a
/// current RAM guarantee.
///
/// `since_refresh` is the app's own elapsed time since the status document
/// arrived; adding it to the returned sample age gives the conservative display
/// age. The controller's declared maximum is capped at one second, so an
/// arbitrary document value can never keep a stale sample on screen. The
/// process identity and refusal reason in the document are deliberately not
/// read or rendered.
fn controller_working_set(status: &Value, verified: bool, since_refresh: Duration) -> Option<String> {
    if !verified || status["loaded"].as_bool() != Some(true) {
        return None;
    }
    // Only a known steady controller state is displayable: an in-flight
    // transition, a retirement or an unreported field stays unknown.
    if status.get("transition") != Some(&Value::Null) || status.get("retiring") != Some(&Value::Bool(false)) {
        return None;
    }
    let observation = status.pointer("/load_memory_guard/working_set_observation")?;
    if observation["state"].as_str() != Some("fresh") || observation["fresh"].as_bool() != Some(true) {
        return None;
    }
    let bytes = observation["working_set_bytes"].as_u64()?;
    let age = observation["age_seconds"].as_f64().filter(|age| age.is_finite() && *age >= 0.)?;
    let maximum = observation["maximum_age_seconds"].as_f64().filter(|maximum| maximum.is_finite() && *maximum > 0.)?;
    let age = age + since_refresh.as_secs_f64();
    if age > maximum.min(1.) {
        return None;
    }
    Some(format!("{} bytes · sampled {age:.2} s ago", exact_bytes(bytes)))
}

fn state_color(verified: bool) -> Color32 {
    if verified {
        Color32::from_rgb(146, 208, 168)
    } else {
        Color32::from_rgb(224, 186, 128)
    }
}

fn memory_rows(ui: &mut egui::Ui) {
    for kind in ["RAM", "VRAM"] {
        ui.label(RichText::new(format!("{kind}: {MEMORY_UNAVAILABLE}")).weak());
    }
}

fn stop_restart(ui: &mut egui::Ui, engine: &str) {
    for action in ["Stop", "Restart"] {
        ui.add_enabled(false, egui::Button::new(action)).on_disabled_hover_text(format!(
            "Unresolved: {engine} needs a managed owner adapter before the app can {} it safely.",
            action.to_lowercase()
        ));
    }
}

impl App {
    pub(super) fn engines_page(
        &mut self,
        ui: &mut egui::Ui,
        ctx: &egui::Context,
        online: bool,
        loaded: bool,
        active: bool,
        transitioning: bool,
    ) {
        let controller = controller_facts(&self.snap.status, online);
        let official = official_facts(&self.snap.official);
        ui.label(
            RichText::new(
                "Only the shared controller can be stopped here, and it can be restarted only while unloaded, each through its exact confirmed owner identity. A Restart never loads a model or switches engines. Starts reuse the existing guarded paths.",
            )
            .weak(),
        );
        ui.add_space(10.);
        if ui.available_width() >= 720. {
            ui.columns(2, |columns| {
                self.controller_card(&mut columns[0], ctx, &controller, online);
                self.official_card(&mut columns[1], ctx, &official, loaded, active, transitioning);
            });
        } else {
            self.controller_card(ui, ctx, &controller, online);
            ui.add_space(10.);
            self.official_card(ui, ctx, &official, loaded, active, transitioning);
        }
        ui.add_space(12.);
        self.installed_engines(ui);
        ui.add_space(12.);
        self.bounded_log_preview(ui);
    }

    fn controller_card(&mut self, ui: &mut egui::Ui, ctx: &egui::Context, facts: &ControllerFacts, online: bool) {
        ui.group(|ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.heading("Shared controller");
                ui.label(RichText::new(&facts.state).color(state_color(facts.verified)));
            });
            ui.label(RichText::new(format!("Model serving · {}", controller_endpoint())).monospace());
            ui.label(RichText::new(format!("Private backend · {}", backend_endpoint())).monospace().weak());
            ui.add_space(6.);
            ui.label(format!("Loaded model: {}", facts.loaded_model));
            ui.label(format!("Activity: {}", facts.activity));
            if let Some(version) = &facts.version {
                ui.label(format!("Version: {version}"));
            }
            memory_rows(ui);
            if let Some(sample) = controller_working_set(&self.snap.status, facts.verified, self.refreshed.elapsed()) {
                ui.add_space(4.);
                ui.label(RichText::new(WORKING_SET_LABEL).strong());
                ui.label(RichText::new(sample).monospace());
                ui.label(
                    RichText::new("One controller sample, not a current RAM guarantee. Hidden once it is more than a second old.")
                        .weak(),
                );
            }
            ui.add_space(8.);
            ui.horizontal(|ui| {
                if online {
                    ui.add_enabled(false, egui::Button::new("Controller is running"));
                } else if ui
                    .add_enabled(!self.busy, egui::Button::new("Start controller"))
                    .on_hover_text("Starts the owned controller without loading a model.")
                    .clicked()
                {
                    self.connect(ctx);
                }
            });
            self.controller_stop_controls(ui, online);
            if let Some(error) = self.snap.error.as_deref() {
                ui.add_space(4.);
                ui.label(RichText::new(error).color(Color32::from_rgb(228, 174, 180)));
            }
        });
    }

    fn official_card(
        &mut self,
        ui: &mut egui::Ui,
        ctx: &egui::Context,
        facts: &OfficialFacts,
        controller_loaded: bool,
        controller_active: bool,
        controller_transitioning: bool,
    ) {
        ui.group(|ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.heading("Official Strata engine");
                ui.label(RichText::new(&facts.state).color(state_color(facts.verified)));
            });
            ui.label(RichText::new(format!("Model serving · {}", official_endpoint())).monospace());
            ui.add_space(6.);
            // Endpoint claims stay attributed to the endpoint, never to the
            // app's own ownership verification.
            ui.label(&facts.loaded_model);
            if let Some(version) = &facts.version {
                ui.label(format!("Version: {version}"));
            }
            memory_rows(ui);
            ui.add_space(8.);
            let refusal = if facts.running {
                Some("The official endpoint is already serving. This page never stops the official engine.".to_string())
            } else if !facts.verified {
                Some(
                    official::state_reason(&self.snap.official)
                        .unwrap_or("The official engine endpoint is not verified.")
                        .to_string(),
                )
            } else if controller_loaded {
                Some("The shared controller has a model loaded. Unload it first; this page never unloads it.".to_string())
            } else if controller_active || controller_transitioning {
                Some("The shared controller is busy. Wait for it to become idle.".to_string())
            } else {
                None
            };
            ui.horizontal(|ui| {
                let start = ui.add_enabled(!self.busy && refusal.is_none(), egui::Button::new("Start official engine"));
                let start = match &refusal {
                    Some(reason) => start.on_disabled_hover_text(reason),
                    None => start.on_hover_text("Starts the official engine through its verified launcher and waits for its model."),
                };
                if start.clicked() {
                    self.official_toggle(ctx);
                }
                stop_restart(ui, "the official engine");
            });
            ui.add_space(4.);
            ui.label(
                RichText::new(
                    "Stop and restart are unresolved until a managed owner adapter exists. The broad official process stop is not offered here.",
                )
                .weak(),
            );
        });
    }

    fn installed_engines(&mut self, ui: &mut egui::Ui) {
        ui.heading("Installed engine configurations");
        ui.label(RichText::new("From the existing official-engine inventory. No launcher is offered here.").weak());
        let components = installed_components(&self.snap.official);
        if components.is_empty() {
            ui.label(RichText::new("None discovered in the owned runtime.").weak());
            return;
        }
        for component in components {
            ui.horizontal(|ui| {
                ui.monospace(component.model.as_str());
                ui.label(RichText::new(format!("· context {}", component.context)).weak());
                let startable = component.mapping.starts_with("Configured");
                ui.label(RichText::new(&component.mapping).weak());
                let id = format!("official:{}", component.model);
                if startable
                    && !self.is_loaded(&id)
                    && ui
                        .small_button("Start…")
                        .on_hover_text("Opens the existing guarded confirmation for this exact installed model.")
                        .clicked()
                {
                    self.confirm = Some(id);
                }
            });
            ui.separator();
        }
    }

    fn bounded_log_preview(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.heading("Shared controller bounded log");
            egui::ComboBox::from_id_salt("engines-log-source")
                .selected_text(LOG_SOURCES[self.log_source])
                .show_ui(ui, |ui| {
                    for (index, name) in LOG_SOURCES.iter().enumerate() {
                        if ui.selectable_value(&mut self.log_source, index, *name).changed() {
                            self.log_dirty = true;
                        }
                    }
                });
            if ui.small_button("Open Logs").clicked() {
                self.view = 2;
            }
        });
        // No official-engine log stream is read or offered here: only the
        // shared controller's existing sources are shown.
        ui.label(
            RichText::new("Last lines of the shared controller's existing bounded read (128 KB, at most 1,500 lines). Only Bearer tokens are masked; other log content can be sensitive.")
                .weak(),
        );
        let lines = safe_log_lines(&self.logs, 6);
        ui.group(|ui| {
            ui.set_width(ui.available_width());
            if lines.is_empty() {
                ui.label(RichText::new("No output yet. New engine events appear here.").weak());
            } else {
                for line in lines {
                    ui.monospace(line);
                }
            }
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn endpoints_are_the_existing_exact_ports() {
        assert_eq!(controller_endpoint(), "192.168.0.13:8082");
        assert_eq!(backend_endpoint(), "127.0.0.1:19082");
        assert_eq!(official_endpoint(), "127.0.0.1:8083");
    }

    #[test]
    fn version_is_shown_only_when_the_engine_reports_it() {
        assert_eq!(reported_version(&Value::Null), None);
        assert_eq!(reported_version(&json!({})), None);
        assert_eq!(reported_version(&json!({"version": ""})), None);
        assert_eq!(reported_version(&json!({"version": "   "})), None);
        assert_eq!(reported_version(&json!({"version": 7})), None);
        assert_eq!(reported_version(&json!({"version": " 0.1.75.1 "})), Some("0.1.75.1"));
    }

    #[test]
    fn controller_facts_are_verified_only_while_online_with_the_owned_identity() {
        let status = json!({"service":"strata","controller":1,"loaded":true,"loaded_model":"cybertiel-profile",
            "transition":null,"retiring":false,"activity":{"in_flight":0}});
        let facts = controller_facts(&status, true);
        assert!(facts.verified);
        assert!(facts.state.starts_with("Verified"));
        assert_eq!(facts.activity, "Idle · no transition");
        assert_eq!(facts.loaded_model, "cybertiel-profile · Loaded");
        assert_eq!(facts.version, None);

        let stale = controller_facts(&status, false);
        assert!(!stale.verified);
        assert!(stale.state.starts_with("Unverified"));
        assert_eq!(stale.activity, "Not observed");
        assert_eq!(stale.loaded_model, "Last observed: cybertiel-profile · Loaded");

        let offline = controller_facts(&Value::Null, false);
        assert!(!offline.verified);
        assert!(offline.state.starts_with("Offline"));
        assert_eq!(offline.loaded_model, "Not observed");

        let foreign = controller_facts(&json!({"service":"other","controller":1,"loaded":false}), true);
        assert!(!foreign.verified);
        assert!(foreign.state.contains("identity mismatch"));

        // An incomplete activity document is unknown, never idle.
        let incomplete = controller_facts(&json!({"service":"strata","controller":1,"loaded":false,
            "loaded_model":null,"transition":null,"retiring":false}), true);
        assert_eq!(incomplete.activity, "Unknown · activity not reported");
        let incomplete = controller_facts(&json!({"service":"strata","controller":1,"loaded":false,
            "loaded_model":null,"retiring":false,"activity":{"in_flight":0}}), true);
        assert_eq!(incomplete.activity, "Unknown · transition state not reported");
        let incomplete = controller_facts(&json!({"service":"strata","controller":1,"loaded":false,
            "loaded_model":null,"transition":null,"activity":{"in_flight":0}}), true);
        assert_eq!(incomplete.activity, "Unknown · retirement state not reported");
    }

    #[test]
    fn official_status_is_claimed_only_from_a_verified_observation() {
        let live = json!({"up":true,"state":"live","models":[{"id":"qwen4","status":{"value":"loaded"}}],
            "installed":[],"reason":null});
        let facts = official_facts(&live);
        // Something answered, but that is not proof it is the owned engine.
        assert!(!facts.verified && facts.running);
        assert_eq!(facts.state, "Endpoint responding · ownership unverified");
        assert_eq!(facts.loaded_model, "Endpoint reports: qwen4 · Loaded");
        assert_eq!(facts.version, None);

        let stopped = json!({"up":false,"state":"stopped","models":[],"installed":[],"reason":null});
        let facts = official_facts(&stopped);
        assert!(facts.verified && !facts.running);
        assert_eq!(facts.loaded_model, "No model loaded");

        for state in ["occupied", "unknown"] {
            let facts = official_facts(&json!({"up":false,"state":state,"models":[],"installed":[],
                "reason":"it answered HTTP 401"}));
            assert!(!facts.verified);
            assert!(!facts.running);
            assert_eq!(facts.loaded_model, "Not observed");
        }
    }

    #[test]
    fn installed_components_only_use_trusted_inventory_entries() {
        let inventory = json!({"installed":[
            {"model":"fixture-model","context":131072,"startable":true,"launcher":"hidden","unavailable":null},
            {"model":"unmapped","context":0,"startable":false,"unavailable":"The official engine launcher binds another configuration."},
            {"context":4096,"startable":true}
        ]});
        let components = installed_components(&inventory);
        assert_eq!(components.len(), 2);
        assert_eq!(
            components[0],
            InstalledComponent {
                model: "fixture-model".into(),
                context: "128K".into(),
                mapping: "Configured · mapped to the existing launcher".into()
            }
        );
        assert_eq!(components[1].model, "unmapped");
        assert_eq!(components[1].context, "not reported");
        assert!(components[1].mapping.contains("binds another configuration"));
    }

    fn working_set_observation() -> Value {
        json!({
            "state": "fresh",
            "fresh": true,
            "reason": null,
            "working_set_bytes": 536_870_912_u64,
            "age_seconds": 0.25,
            "maximum_age_seconds": 1.0,
            "process": {"pid": 4321, "created": 1_700_000_000.25},
            "adapter": "windows-pageable-working-set-v1",
            "source": "physical_residency.observed",
            "scope": "Working set of the exact Job-owned backend process; not host RAM, not a working-set limit and not VRAM.",
        })
    }

    fn controller_status(observation: Value) -> Value {
        json!({
            "service": "strata",
            "controller": 1,
            "loaded": true,
            "loaded_model": "fixture-model",
            "transition": null,
            "retiring": false,
            "activity": {"in_flight": 0},
            "load_memory_guard": {"working_set_observation": observation},
        })
    }

    #[test]
    fn fresh_controller_sample_is_exact_and_hides_process_identity() {
        // The label names the backend process and the last sample, never a
        // live working set, while the age guard stays in the value path.
        assert_eq!(WORKING_SET_LABEL, "Backend process working set · last controller sample");
        let status = controller_status(working_set_observation());
        let shown = controller_working_set(&status, true, Duration::ZERO).expect("a fresh sample is shown");
        assert_eq!(shown, "536,870,912 bytes · sampled 0.25 s ago");
        // The recorded PID, creation time, refusal reason and scope stay out
        // of the card: only the engine-scoped bytes and their age are shown.
        for hidden in ["4321", "1700000000", "pid", "created", "reason", "scope", "host RAM", "VRAM"] {
            assert!(!shown.contains(hidden), "{hidden} leaked into {shown}");
        }
        // The display age grows with the app's own refresh clock.
        assert_eq!(
            controller_working_set(&status, true, Duration::from_millis(250)),
            Some("536,870,912 bytes · sampled 0.50 s ago".into())
        );
    }

    #[test]
    fn a_dto_maximum_cannot_extend_display_freshness_past_one_second() {
        let mut generous = controller_status(working_set_observation());
        generous["load_memory_guard"]["working_set_observation"]["maximum_age_seconds"] = json!(3600.0);
        assert!(controller_working_set(&generous, true, Duration::from_millis(700)).is_some());
        assert_eq!(controller_working_set(&generous, true, Duration::from_millis(800)), None);
        // A smaller controller maximum is still honoured.
        let mut strict = controller_status(working_set_observation());
        strict["load_memory_guard"]["working_set_observation"]["maximum_age_seconds"] = json!(0.3);
        assert!(controller_working_set(&strict, true, Duration::from_millis(40)).is_some());
        assert_eq!(controller_working_set(&strict, true, Duration::from_millis(60)), None);
    }

    #[test]
    fn missing_refused_or_wrong_working_set_state_is_omitted() {
        let mut cases = vec![
            ("no observation", Value::Null),
            ("refused", json!({"state": "refused", "fresh": false, "reason": "stale", "scope": "x"})),
            ("unknown state", json!({"state": "other", "fresh": true})),
        ];
        for field in ["state", "fresh"] {
            let mut observation = working_set_observation();
            observation.as_object_mut().expect("fixture object").remove(field);
            cases.push((field, observation));
        }
        let mut inconsistent = working_set_observation();
        inconsistent["fresh"] = json!(false);
        cases.push(("fresh false", inconsistent));
        let mut wrong_type = working_set_observation();
        wrong_type["state"] = json!(1);
        cases.push(("state not text", wrong_type));
        for (name, observation) in cases {
            assert_eq!(controller_working_set(&controller_status(observation), true, Duration::ZERO), None, "{name}");
        }
        let mut without_guard = controller_status(working_set_observation());
        without_guard.as_object_mut().expect("fixture object").remove("load_memory_guard");
        assert_eq!(controller_working_set(&without_guard, true, Duration::ZERO), None);
    }

    #[test]
    fn future_or_expired_working_set_sample_is_omitted() {
        let mut future = working_set_observation();
        future["age_seconds"] = json!(-0.01);
        assert_eq!(controller_working_set(&controller_status(future), true, Duration::ZERO), None);
        let mut expired = working_set_observation();
        expired["age_seconds"] = json!(0.9);
        assert_eq!(controller_working_set(&controller_status(expired.clone()), true, Duration::from_millis(200)), None);
        assert!(controller_working_set(&controller_status(expired), true, Duration::from_millis(50)).is_some());
        let mut stale_at_source = working_set_observation();
        stale_at_source["age_seconds"] = json!(0.5);
        stale_at_source["maximum_age_seconds"] = json!(0.4);
        assert_eq!(controller_working_set(&controller_status(stale_at_source), true, Duration::ZERO), None);
    }

    #[test]
    fn malformed_working_set_fields_are_omitted() {
        for (field, value) in [
            ("working_set_bytes", json!(-1)),
            ("working_set_bytes", json!("512")),
            ("working_set_bytes", json!(1.5)),
            ("working_set_bytes", Value::Null),
            ("age_seconds", json!("0.1")),
            ("age_seconds", Value::Null),
            ("maximum_age_seconds", json!(0)),
            ("maximum_age_seconds", json!(-1.0)),
            ("maximum_age_seconds", json!("1")),
        ] {
            let mut observation = working_set_observation();
            observation[field] = value;
            assert_eq!(
                controller_working_set(&controller_status(observation), true, Duration::ZERO),
                None,
                "{field} must be a valid number"
            );
        }
    }

    #[test]
    fn unverified_unknown_or_model_less_controller_states_are_omitted() {
        let fresh = || controller_status(working_set_observation());
        assert_eq!(controller_working_set(&fresh(), false, Duration::ZERO), None);
        let mut no_model = fresh();
        no_model["loaded"] = json!(false);
        assert_eq!(controller_working_set(&no_model, true, Duration::ZERO), None);
        let mut missing_model = fresh();
        missing_model.as_object_mut().expect("fixture object").remove("loaded");
        assert_eq!(controller_working_set(&missing_model, true, Duration::ZERO), None);
        let mut loading = fresh();
        loading["transition"] = json!("loading");
        assert_eq!(controller_working_set(&loading, true, Duration::ZERO), None);
        let mut unknown_transition = fresh();
        unknown_transition.as_object_mut().expect("fixture object").remove("transition");
        assert_eq!(controller_working_set(&unknown_transition, true, Duration::ZERO), None);
        let mut retiring = fresh();
        retiring["retiring"] = json!(true);
        assert_eq!(controller_working_set(&retiring, true, Duration::ZERO), None);
        let mut unknown_retirement = fresh();
        unknown_retirement.as_object_mut().expect("fixture object").remove("retiring");
        assert_eq!(controller_working_set(&unknown_retirement, true, Duration::ZERO), None);
    }

    #[test]
    fn log_preview_is_bounded_ordered_and_redacted() {
        let log = (1..=10)
            .map(|number| format!("line {number}"))
            .chain(["Authorization: Bearer super-secret".to_string()])
            .collect::<Vec<_>>()
            .join("\n");
        assert_eq!(
            safe_log_lines(&log, 4),
            vec!["line 8", "line 9", "line 10", "Authorization: Bearer [redacted]"]
        );
        assert!(safe_log_lines(&log, 0).is_empty());
        // Every case variant of the scheme is redacted, and the secret is
        // never echoed into the preview.
        let variants = [
            "Authorization: Bearer upper-secret",
            "authorization: bearer lower-secret",
            "AUTHORIZATION: BEARER upper-case-secret",
            "Authorization: bEaReR mixed-secret",
        ]
        .join("\n");
        let lines = safe_log_lines(&variants, 4);
        assert_eq!(lines.len(), 4);
        for line in &lines {
            assert!(line.to_lowercase().ends_with("bearer [redacted]"), "{line}");
        }
        for secret in ["upper-secret", "lower-secret", "upper-case-secret", "mixed-secret"] {
            assert!(lines.iter().all(|line| !line.contains(secret)), "{secret} leaked");
        }
    }
}
