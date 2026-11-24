use super::*;
use egui::{vec2,Align2,FontId,Sense,Stroke};
const GREEN:Color32=Color32::from_rgb(107,199,160);
const RED:Color32=Color32::from_rgb(225,132,145);
const AMBER:Color32=Color32::from_rgb(224,183,112);
const MUTED:Color32=Color32::from_rgb(151,153,167);

pub(super) struct State {
    pub models:Vec<String>,pub suite:String,pub samples:usize,pub metric:usize,
    pub group:String,pub result:String,pub confirm:Option<(String,Value)>,pub message:String,
    pub model_filter:String,pub chart_model:String,
}
impl Default for State {
    fn default()->Self {Self {models:Vec::new(),suite:String::new(),samples:3,metric:0,group:String::new(),result:String::new(),confirm:None,message:String::new(),model_filter:String::new(),chart_model:String::new()}}
}
pub(super) fn group_key(row:&Value)->String {
    if row["historical"]==true {return row["suite"].as_str().unwrap_or("").into();}
    format!("{}:n{}:v{}:{}",row["suite"].as_str().unwrap_or(""),row["scheduled"],row["protocol"]["version"],row["comparison_key"].as_str().unwrap_or("legacy"))
}
pub(super) fn supports(model:&Value,suite:&str)->bool {
    model["available"]==true && model["supported_suites"].as_array().is_some_and(|suites|suites.iter().any(|id|id.as_str()==Some(suite)))
}
fn group_title(row:&Value)->String {
    let title=row["suite_name"].as_str().or(row["suite"].as_str()).unwrap_or("Saved benchmark");
    if row["historical"]==true {format!("{title} · unpaired")}
    else {format!("{title} · {} tasks · v{} · {}",row["scheduled"],row["protocol"]["version"],row["comparison_key"].as_str().unwrap_or("original settings"))}
}
fn metric(row:&Value,index:usize)->Option<f64> {
    let value=match index {0=>row["raw_tps"].as_f64(),1=>row["accuracy"].as_f64().map(|n|n*100.),
        2=>row["ttft_seconds"].as_f64().map(|n|n*1000.),3=>row["prefill_tps"].as_f64(),
        4=>row["host_extrema"]["peak_gpu_dedicated"].as_f64().map(|n|n/1_073_741_824.),_=>row["load_seconds"].as_f64()};
    value.filter(|n|n.is_finite() && *n>=0.)
}
fn color(row:&Value)->Color32 {
    if ["failed","cancelled","incomplete"].contains(&row["status"].as_str().unwrap_or("")) {return if row["status"]=="failed" {RED} else {AMBER};}
    match row["correct"].as_bool() {Some(true)=>GREEN,Some(false)=>RED,None=>ACCENT}
}
fn csv(rows:&[Value])->String {
    let quote=|s:&str|format!("\"{}\"",s.replace('"',"\"\""));
    let mut text="model,suite,status,correct,raw_decode_tps,accuracy,ttft_seconds,load_seconds\n".to_owned();
    for row in rows {text.push_str(&format!("{},{},{},{},{},{},{},{}\n",quote(row["name"].as_str().or(row["model"].as_str()).unwrap_or("")),quote(row["suite"].as_str().unwrap_or("")),quote(row["status"].as_str().unwrap_or("")),row["correct"],row["raw_tps"],row["accuracy"],row["ttft_seconds"],row["load_seconds"]));} text
}

impl App {
    fn benchmark_action(&mut self,route:&'static str,payload:Value,ctx:&egui::Context) {
        self.busy=true;self.bench.message="Submitting the explicit request…".into();
        let tx=self.tx.clone();let refresh=self.refresh_tx.clone();let ctx=ctx.clone();
        thread::spawn(move || {let result=api("POST",route,Some(payload)).map_err(String::from);let _=tx.send(Event::Benchmark(result));let _=refresh.send(());ctx.request_repaint();});
    }
    pub(super) fn benchmark_page(&mut self,ui:&mut egui::Ui,ctx:&egui::Context,online:bool,loaded:bool,active:bool,transitioning:bool) {
        let doc=self.snap.benchmarks.clone();let rows=doc["results"].as_array().cloned().unwrap_or_default();let suites=doc["suites"].as_array().cloned().unwrap_or_default();
        let models=doc["models"].as_array().cloned().unwrap_or_default();
        if doc["suites"].is_array() && !suites.iter().any(|suite|suite["id"].as_str()==Some(self.bench.suite.as_str())) {self.bench.suite=suites.first().and_then(|suite|suite["id"].as_str()).unwrap_or("").into();}
        if doc["models"].is_array() {self.bench.models.retain(|id|models.iter().any(|model|model["id"].as_str()==Some(id.as_str())));}
        let compatible=models.iter().filter(|model|supports(model,&self.bench.suite)).count();
        let columns=if ui.available_width()>=840. {3} else if ui.available_width()>=560. {2} else {1};
        let card_width=(ui.available_width()-(columns-1) as f32*10.)/columns as f32;
        egui::Grid::new("benchmark-summary-cards").num_columns(columns).spacing(vec2(10.,10.)).show(ui,|ui| {
            for (index,(title,value,note,tint)) in [("COMPATIBLE MODELS",if doc["models"].is_array() {compatible.to_string()} else {"—".into()},if doc["models"].is_array() {format!("{} registered · discovered dynamically",models.len())} else {"Connect to discover registered models".into()},GREEN),
                ("BENCHMARK SUITES",if doc["suites"].is_array() {suites.len().to_string()} else {"—".into()},"Capability-driven · no model-name lock".into(),ACCENT),
                ("SAVED RESULTS",if doc["results"].is_array() {rows.len().to_string()} else {"—".into()},"All models · original receipts retained".into(),ACCENT)].into_iter().enumerate() {
                egui::Frame::none().fill(Color32::from_rgb(29,29,33)).stroke(Stroke::new(1_f32,Color32::from_rgb(49,50,58))).rounding(9.).inner_margin(16.).show(ui,|ui| {
                    ui.set_width((card_width-34.).max(150.));
                    ui.vertical(|ui| {ui.small(RichText::new(title).color(MUTED));ui.label(RichText::new(value).size(27.).color(tint));ui.small(note);});
                });
                if (index+1)%columns==0 {ui.end_row();}
            }
        });
        ui.add_space(14.);if let Some(error)=doc["api_error"].as_str() {ui.colored_label(AMBER,error);}
        ui.heading("Run a benchmark");ui.label("Choose owned models; every completed, failed and cancelled result is retained.");
        ui.horizontal_wrapped(|ui| {
            egui::ComboBox::from_id_salt("benchmark-suite").selected_text(suites.iter().find(|s|s["id"].as_str()==Some(self.bench.suite.as_str())).and_then(|s|s["name"].as_str()).unwrap_or("Choose a suite")).show_ui(ui,|ui| {
                for suite in &suites {if let Some(id)=suite["id"].as_str() {ui.selectable_value(&mut self.bench.suite,id.into(),suite["name"].as_str().unwrap_or(id));}}
            });
            let suite=suites.iter().find(|s|s["id"].as_str()==Some(self.bench.suite.as_str()));
            let max=suite.and_then(|s|s["max_samples"].as_u64()).map(|n|n as usize).unwrap_or(self.bench.samples.max(1)).max(1);self.bench.samples=self.bench.samples.clamp(1,max);
            ui.label(suite.and_then(|s|s["count_label"].as_str()).unwrap_or("Samples/model"));ui.add(egui::DragValue::new(&mut self.bench.samples).range(1..=max));
        });
        let suite=suites.iter().find(|s|s["id"].as_str()==Some(self.bench.suite.as_str()));
        if let Some(suite)=suite {ui.small(suite["description"].as_str().unwrap_or(""));}
        ui.horizontal_wrapped(|ui| {
            ui.add(egui::TextEdit::singleline(&mut self.bench.model_filter).hint_text("Search registered models…").desired_width(240.));
            if ui.button("Select all compatible").clicked() {self.bench.models=models.iter().filter(|model|supports(model,&self.bench.suite)).filter_map(|model|model["id"].as_str().map(str::to_owned)).collect();}
            if ui.button("Clear selection").clicked() {self.bench.models.clear();}
        });
        let query=self.bench.model_filter.to_lowercase();
        egui::ScrollArea::vertical().id_salt("benchmark-discovered-models").max_height(150.).show(ui,|ui| {
            let filtered:Vec<_>=models.iter().filter(|model|supports(model,&self.bench.suite) && format!("{} {}",model["id"],model["name"]).to_lowercase().contains(&query)).collect();
            let columns=if ui.available_width()>=800. {3} else if ui.available_width()>=480. {2} else {1};
            ui.columns(columns,|columns| {let count=columns.len();for (index,model) in filtered.iter().enumerate() {
                let Some(id)=model["id"].as_str() else {continue;};let mut checked=self.bench.models.iter().any(|selected|selected==id);
                let response=columns[index%count].checkbox(&mut checked,model["name"].as_str().unwrap_or(id));
                if response.changed() {if checked {self.bench.models.push(id.into());} else {self.bench.models.retain(|selected|selected!=id);}}
                response.on_hover_text(format!("{id}\nBackend: {}\nParameters: {}",model["engine"],model["effective_parameters"]));
            }});
        });
        let unavailable:Vec<_>=models.iter().filter(|model|!supports(model,&self.bench.suite)).collect();
        if !unavailable.is_empty() {egui::CollapsingHeader::new(format!("Unavailable for this suite ({}) — show reasons",unavailable.len())).show(ui,|ui| {
            for model in unavailable {ui.label(format!("{}: {}",model["name"].as_str().unwrap_or("Model"),model["reason"].as_str().or_else(||model["suite_reasons"][self.bench.suite.as_str()].as_str()).unwrap_or("Required capability is unavailable")));}
        });}
        ui.small(format!("{} models selected · no fixed model-count cap",self.bench.models.len()));
        let running=matches!(doc["job"]["state"].as_str(),Some("starting"|"running"));let downloading=doc["setup"]["state"]=="downloading";
        let ready=suite.map(|s|s["ready"]==true).unwrap_or(false);
        if !ready {if let Some(dataset)=suite.and_then(|s|s["dataset"].as_str()) {
            let description=suite.and_then(|s|s["setup_description"].as_str()).unwrap_or("Download and verify the registered dataset.");
            if ui.add_enabled(online && !self.busy && !running && !downloading,egui::Button::new("Download & verify dataset")).clicked() {self.bench.confirm=Some(("dataset".into(),json!({"dataset":dataset,"description":description})));}
            ui.small(description);
        }
        }
        if downloading {ui.horizontal(|ui| {ui.spinner();ui.label("Downloading and verifying; setup never starts inference.");});}
        if let Some(error)=doc["setup"]["error"].as_str() {ui.colored_label(RED,error);}
        ui.horizontal_wrapped(|ui| {
            let compatible=self.bench.models.iter().all(|id|models.iter().any(|model|model["id"].as_str()==Some(id.as_str()) && supports(model,&self.bench.suite)));
            if ui.add_enabled(online && ready && compatible && !loaded && !active && !transitioning && !self.busy && !running && !downloading && !self.bench.models.is_empty(),egui::Button::new("Run benchmark").fill(ACCENT)).clicked() {
                self.bench.confirm=Some(("run".into(),json!({"models":self.bench.models,"suite":self.bench.suite,"samples":self.bench.samples,"confirm":true})));
            }
            if loaded {ui.colored_label(AMBER,"Unload the existing model first; it will never be replaced silently.");if ui.add_enabled(!active && !transitioning && !self.busy,egui::Button::new("Unload current model")).clicked() {self.action(None,ctx);}}
            if ui.button("Refresh results").clicked() {let _=self.refresh_tx.send(());}
        });
        ui.small("Shared controller exclusively · model capabilities determine request options/output limits · no profile/default changes. Explicit disk and time guards apply, not a fixed model list.");
        ui.small("Read each suite's protocol before comparing scores. Results never automatically qualify or promote a model.");
        if !self.bench.message.is_empty() {ui.label(&self.bench.message);}
        if doc["job"].is_object() {
            ui.horizontal_wrapped(|ui| {if running {ui.spinner();}ui.label(doc["job"]["phase"].as_str().unwrap_or(""));
                if running && ui.add_enabled(!self.busy,egui::Button::new("Cancel benchmark")).clicked() {self.benchmark_action("/v1/benchmarks/cancel",json!({"id":doc["job"]["id"]}),ctx);}
            });
            if running {if let Some(label)=self.snap.status["loading_progress"]["label"].as_str() {ui.small(label);}}
            if running {let done=doc["job"]["completed"].as_f64().unwrap_or(0.);let total=doc["job"]["total"].as_f64().unwrap_or(1.).max(1.);ui.add(egui::ProgressBar::new((done/total) as f32).text(format!("{done:.0} / {total:.0} measured tasks")));ui.small("Cancellation waits for this job's verified retirement; other clients are not killed.");}
        }
        ui.add_space(18.);ui.separator();ui.heading("Compare results");
        let mut groups:Vec<(String,String)>=Vec::new();
        for row in &rows {let key=group_key(row);if !groups.iter().any(|(id,_)|id==&key) {
            groups.push((key,group_title(row)));
        }}
        if !groups.iter().any(|(id,_)|id==&self.bench.group) {self.bench.group=groups.first().map(|(id,_)|id.clone()).unwrap_or_default();}
        ui.horizontal_wrapped(|ui| {
            egui::ComboBox::from_id_salt("benchmark-group").selected_text(groups.iter().find(|(id,_)|id==&self.bench.group).map(|(_,title)|title.as_str()).unwrap_or("No saved runs yet")).show_ui(ui,|ui| {for (id,title) in &groups {ui.selectable_value(&mut self.bench.group,id.clone(),title);}});
            let names=["Raw decode · tok/s","Accuracy · %","First token · ms","Mean prefill · tok/s","Peak VRAM · GiB","Cold load · seconds"];
            egui::ComboBox::from_id_salt("benchmark-metric").selected_text(names[self.bench.metric]).show_ui(ui,|ui| {for (index,name) in names.iter().enumerate() {ui.selectable_value(&mut self.bench.metric,index,*name);}});
        });
        ui.small(if matches!(self.bench.metric,2|4|5) {"Lower is better. Missing measurements are —, never zero."} else {"Higher is better. Raw decode includes reasoning; it is not correct-code throughput."});
        ui.horizontal_wrapped(|ui| {ui.colored_label(GREEN,"● Correct");ui.colored_label(RED,"● Failed / incorrect");ui.colored_label(AMBER,"● Incomplete / cancelled");ui.colored_label(ACCENT,"● Speed only");});
        let grouped:Vec<_>=rows.iter().filter(|r|group_key(r)==self.bench.group).collect();
        let mut names:Vec<(String,String)>=Vec::new();
        for row in &grouped {if let Some(id)=row["model"].as_str() {if !names.iter().any(|(key,_)|key==id) {names.push((id.into(),row["name"].as_str().unwrap_or(id).into()));}}}
        if !names.iter().any(|(id,_)|id==&self.bench.chart_model) {self.bench.chart_model.clear();}
        egui::ComboBox::from_id_salt("benchmark-model-filter").selected_text(names.iter().find(|(id,_)|id==&self.bench.chart_model).map(|(_,name)|name.as_str()).unwrap_or("All models in this comparison")).show_ui(ui,|ui| {
            ui.selectable_value(&mut self.bench.chart_model,String::new(),"All models");for (id,name) in &names {ui.selectable_value(&mut self.bench.chart_model,id.clone(),name);}
        });
        let selected:Vec<Value>=grouped.into_iter().filter(|row|self.bench.chart_model.is_empty() || row["model"].as_str()==Some(self.bench.chart_model.as_str())).cloned().collect();
        if selected.is_empty() {ui.label("No saved results yet. Choose models and explicitly start a run above.");}
        let max=selected.iter().filter_map(|r|metric(r,self.bench.metric)).fold(0_f64,f64::max).max(1.);
        for row in &selected {
            let (rect,response)=ui.allocate_exact_size(vec2(ui.available_width(),61.),Sense::click());
            ui.painter().rect(rect,7.,if self.bench.result==row["id"].as_str().unwrap_or("") {Color32::from_rgb(36,41,52)} else {Color32::from_rgb(28,29,33)},Stroke::new(1_f32,Color32::from_rgb(47,49,57)));
            let name=row["name"].as_str().or(row["model"].as_str()).unwrap_or("Model");let title=format!("{name} · {}",row["created"].as_str().unwrap_or(""));
            let label_rect=egui::Rect::from_min_max(rect.min+vec2(12.,6.),egui::pos2(rect.right()-90.,rect.top()+24.));
            let mut job=egui::text::LayoutJob::simple(title,FontId::proportional(12.),Color32::from_rgb(224,225,233),label_rect.width());job.wrap.max_rows=1;
            let galley=ui.painter().layout_job(job);ui.painter().with_clip_rect(label_rect).galley(label_rect.min,galley,Color32::WHITE);
            let value=metric(row,self.bench.metric);ui.painter().text(egui::pos2(rect.right()-12.,rect.top()+14.),Align2::RIGHT_CENTER,value.map(|n|format!("{n:.2}")).unwrap_or("—".into()),FontId::monospace(13.),color(row));
            let track=egui::Rect::from_min_size(rect.min+vec2(12.,31.),vec2((rect.width()-24.).max(1.),8.));ui.painter().rect_filled(track,4.,Color32::from_rgb(43,45,52));
            if let Some(value)=value {ui.painter().rect_filled(egui::Rect::from_min_size(track.min,vec2(track.width()*(value/max) as f32,8.)),4.,color(row));}
            ui.painter().text(rect.min+vec2(12.,45.),Align2::LEFT_TOP,row["qualification"].as_str().unwrap_or("Local screen"),FontId::proportional(10.),MUTED);
            if response.clicked() {self.bench.result=row["id"].as_str().unwrap_or("").into();}response.on_hover_text(format!("{}\nStatus: {}\nClick for provenance and measured details.",row["id"],row["status"]));ui.add_space(5.);
        }
        if !selected.is_empty() && ui.button("Copy comparison CSV").clicked() {ui.output_mut(|o|o.copied_text=csv(&selected));}
        if let Some(row)=rows.iter().find(|r|r["id"].as_str()==Some(self.bench.result.as_str())) {
            ui.heading("Run details");ui.small("Suites/sample counts/protocols are separate chart groups. Historical pilots are unpaired.");
            if ui.button("Copy result JSON").clicked() {ui.output_mut(|o|o.copied_text=serde_json::to_string_pretty(row).unwrap_or_default());}
            egui::ScrollArea::both().id_salt("benchmark-details").max_height(240.).show(ui,|ui| {ui.monospace(serde_json::to_string_pretty(row).unwrap_or_default());});
        }
        ui.add_space(20.);
    }
    pub(super) fn benchmark_dialog(&mut self,ctx:&egui::Context) {
        let Some((kind,payload))=self.bench.confirm.clone() else {return;};
        if ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape)) {self.bench.confirm=None;return;}
        let screen=ctx.screen_rect();ctx.layer_painter(egui::LayerId::new(egui::Order::Middle,egui::Id::new("benchmark-confirm-backdrop"))).rect_filled(screen,0.,Color32::from_black_alpha(155));
        egui::Area::new(egui::Id::new("benchmark-confirm-blocker")).order(egui::Order::Middle).fixed_pos(screen.min).show(ctx,|ui| {ui.allocate_exact_size(screen.size(),Sense::click());});
        egui::Window::new(if kind=="run" {"Confirm benchmark run"} else {"Confirm dataset setup"}).collapsible(false).resizable(false).default_width(500.).anchor(Align2::CENTER_CENTER,[0.,0.]).show(ctx,|ui| {
            if kind=="run" {
                ui.label(format!("Suite: {} · {} tasks/model",payload["suite"],payload["samples"]));for model in payload["models"].as_array().into_iter().flatten() {ui.monospace(model.as_str().unwrap_or(""));}
                ui.label("This starts real inference and reserves the shared controller until completion/cancellation. Existing loaded models or active work cause refusal. Models are unloaded afterward.");
                ui.label("Unpaired, sampled screens only. No default, profile, context or precision change.");
            } else {ui.label(format!("Download the pinned {} dataset.",payload["dataset"]));ui.label(payload["description"].as_str().unwrap_or("Download and verify dataset; no model inference starts."));}
            ui.horizontal(|ui| {if ui.button("Cancel").clicked() {self.bench.confirm=None;}
                if ui.add_enabled(!self.busy,egui::Button::new(if kind=="run" {"Start confirmed benchmark"} else {"Download & verify"}).fill(ACCENT)).clicked() {self.bench.confirm=None;let body=if kind=="run" {payload.clone()} else {json!({"dataset":payload["dataset"]})};self.benchmark_action(if kind=="run" {"/v1/benchmarks/run"} else {"/v1/benchmarks/datasets"},body,ctx);}
            });
        });
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn failed_speed_is_not_green_and_missing_is_not_zero() {let r=json!({"correct":false,"status":"failed","raw_tps":140.7,"historical":true,"suite":"old"});assert_eq!(color(&r),RED);assert_eq!(metric(&r,0),Some(140.7));assert!(metric(&r,1).is_none());assert_eq!(group_key(&r),"old");assert_ne!(group_key(&json!({"suite":"mmlu","scheduled":25})),group_key(&json!({"suite":"mmlu","scheduled":100})));}
    #[test] fn csv_quotes_names_and_preserves_unknowns() {let s=csv(&[json!({"model":"Name, \"quoted\""})]);assert!(s.contains("\"Name, \"\"quoted\"\"\""));assert!(s.contains("null"));}
    #[test] fn discovered_models_and_suite_requirements_are_not_identity_based() {
        for id in ["unseen-8th","future-72b-f16","anything-added-later"] {
            assert!(supports(&json!({"id":id,"available":true,"supported_suites":["new-suite"]}),"new-suite"));
        }
        assert!(!supports(&json!({"available":false,"supported_suites":["new-suite"]}),"new-suite"));
        assert_eq!(group_title(&json!({"suite_name":"Imported custom results","historical":true})),"Imported custom results · unpaired");
        assert_ne!(group_key(&json!({"suite":"same","scheduled":2,"comparison_key":"a"})),group_key(&json!({"suite":"same","scheduled":2,"comparison_key":"b"})));
    }
}
