use super::*;

pub(super) struct LoadOverlayState {
    pub target:String,
    pub label:String,
    pub elapsed:f64,
    pub fraction:Option<f32>,
}

impl App {
    pub(super) fn update_guard_notice(&mut self,online:bool,loaded:bool,transitioning:bool) {
        if !online || transitioning {return;}
        let guard=&self.snap.status["load_memory_guard"];
        if (loaded && guard["state"]=="ready") || (!loaded && guard["state"]=="unloaded") {
            self.last_guard_failure.clear();
            if self.message.starts_with("Model stopped:") || self.message=="Model loaded. Ready for inference." {
                self.action_error=false;self.message=if loaded {"Model loaded. Ready for inference."} else {"Model unloaded. Choose Load model when ready."}.into();
            }
        } else if !loaded && guard["state"]=="stopped" && guard["reason"].is_string() {
            let failure=format!("{}:{}",guard["report"],guard["reason"]);
            if failure!=self.last_guard_failure {
                self.last_guard_failure=failure;self.action_error=true;
                self.message=format!("Model stopped: {}",guard["reason"].as_str().unwrap_or("Unknown stop"));
            }
        }
    }

    pub(super) fn load_overlay_state(&self,online:bool)->Option<LoadOverlayState> {
        // Benchmark loading is shown inline so its Cancel control stays reachable.
        if self.load_target.is_none() && matches!(self.snap.benchmarks["job"]["state"].as_str(),Some("starting"|"running")) {return None;}
        let transition=self.snap.status["transition"].as_str();
        let remote=online && matches!(transition,Some("loading"|"switching"));
        let target=self.load_target.clone().or_else(||if remote {self.snap.status["model"].as_str().map(str::to_owned)} else {None})?;
        let progress=&self.snap.status["loading_progress"];
        let label=if !online {"Waiting for the controller; do not retry the load".into()}
            else if transition==Some("switching") {"Safely retiring the previous backend".into()}
            else if remote {progress["label"].as_str().unwrap_or("Loading model; waiting for backend progress").into()}
            else {"Connecting and waiting for the shared load queue".into()};
        let fraction=if remote {progress["fraction"].as_f64().filter(|n|n.is_finite() && (0.0..=1.0).contains(n)).map(|n|n as f32)} else {None};
        let elapsed=self.load_started.map(|start|start.elapsed().as_secs_f64())
            .or_else(||progress["elapsed_seconds"].as_f64()).unwrap_or(0.0);
        Some(LoadOverlayState {target,label,elapsed,fraction})
    }

    pub(super) fn loading_overlay(&mut self,ctx:&egui::Context,online:bool) {
        let Some(state)=self.load_overlay_state(online) else {return;};
        let rect=ctx.screen_rect();
        let layer=egui::LayerId::new(egui::Order::Middle,egui::Id::new("model-loading-backdrop"));
        ctx.layer_painter(layer).rect_filled(rect,0.,Color32::from_black_alpha(165));
        egui::Area::new(egui::Id::new("model-loading-input-blocker")).order(egui::Order::Middle).fixed_pos(rect.min).show(ctx,|ui| {
            ui.allocate_exact_size(rect.size(),egui::Sense::click());
        });
        egui::Window::new("Loading model").order(egui::Order::Foreground).collapsible(false).resizable(false)
            .default_width(470.).anchor(egui::Align2::CENTER_CENTER,[0.,0.]).show(ctx,|ui| {
                ui.add_space(8.);
                let title=self.snap.models.iter().find(|model|model.id==state.target).map(|model|model.title.as_str()).unwrap_or(&state.target);
                ui.label(RichText::new(title).size(21.));
                ui.add_space(12.);ui.label(&state.label);ui.add_space(10.);
                if let Some(fraction)=state.fraction {
                    ui.add(egui::ProgressBar::new(fraction).show_percentage().animate(true));
                } else {
                    let (track,_)=ui.allocate_exact_size(egui::vec2(ui.available_width(),12.),egui::Sense::hover());
                    ui.painter().rect_filled(track,6.,Color32::from_rgb(44,47,56));
                    let segment=track.width()*0.24;
                    let position=ctx.input(|input|input.time*0.75).fract() as f32;
                    let left=track.left()+(track.width()-segment)*position;
                    ui.painter().rect_filled(egui::Rect::from_min_size(egui::pos2(left,track.top()),egui::vec2(segment,track.height())),6.,ACCENT);
                    ui.small("Progress percentage is not reported by this backend.");
                }
                ui.add_space(8.);ui.label(format!("Elapsed: {:.0} seconds",state.elapsed));
                ui.small("The shared controller owns this load. Model switching stays locked until it finishes or safely stops.");
                ui.add_space(8.);
            });
        ctx.request_repaint_after(Duration::from_millis(40));
    }
}
