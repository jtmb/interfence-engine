use super::*;
use egui::{pos2, vec2, Align2, FontId, Rect, Sense, Stroke, UiBuilder};

const CANVAS: Color32 = Color32::from_rgb(21,21,23);
const SURFACE: Color32 = Color32::from_rgb(29,29,32);
const TEXT: Color32 = Color32::from_rgb(237,237,240);
const MUTED: Color32 = Color32::from_rgb(151,153,167);
const LINE: Color32 = Color32::from_rgb(48,48,55);
const BLUE: Color32 = Color32::from_rgb(166,190,255);

pub(super) fn configure(ctx: &egui::Context) {
    let mut style=egui::Style::default();
    style.visuals=egui::Visuals::dark();
    style.visuals.panel_fill=CANVAS; style.visuals.window_fill=SURFACE;
    style.visuals.extreme_bg_color=Color32::from_rgb(25,25,29);
    style.visuals.override_text_color=Some(TEXT);
    style.visuals.selection.bg_fill=Color32::from_rgb(48,59,80);
    for widget in [&mut style.visuals.widgets.inactive,&mut style.visuals.widgets.hovered,&mut style.visuals.widgets.active] {
        widget.rounding=egui::Rounding::same(5.);
        widget.bg_stroke=Stroke::new(1_f32,Color32::from_rgb(60,60,69));
    }
    style.visuals.widgets.inactive.bg_fill=Color32::from_rgb(38,38,43);
    style.visuals.widgets.hovered.bg_fill=Color32::from_rgb(49,49,57);
    style.visuals.widgets.active.bg_fill=Color32::from_rgb(48,59,80);
    style.spacing.item_spacing=vec2(10.,8.); style.spacing.button_padding=vec2(13.,9.);
    style.text_styles.insert(egui::TextStyle::Body,FontId::proportional(14.));
    style.text_styles.insert(egui::TextStyle::Button,FontId::proportional(13.));
    style.text_styles.insert(egui::TextStyle::Small,FontId::proportional(12.));
    ctx.set_style(style);
}
#[derive(Clone,Copy)]
enum Icon { Server, Model, Logs, Search, Copy, Refresh, Play, Stop, Settings, Chart, Engine }
fn icon(p: &egui::Painter, rect: Rect, kind: Icon, color: Color32) {
    let s=Stroke::new(1.3_f32,color);
    let at=|x:f32,y:f32|pos2(rect.left()+rect.width()*x/24.,rect.top()+rect.height()*y/24.);
    let line=|a:(f32,f32),b:(f32,f32)| {p.line_segment([at(a.0,a.1),at(b.0,b.1)],s);};
    match kind {
        Icon::Server => {for y in [3.,14.] {p.rect_stroke(Rect::from_min_max(at(4.,y),at(20.,y+7.)),2.,s);line((8.,y+3.5),(9.,y+3.5));line((13.,y+3.5),(17.,y+3.5));}},
        Icon::Engine => {p.rect_stroke(Rect::from_min_max(at(6.,6.),at(18.,18.)),2.,s);for v in [9.,12.,15.] {line((v,3.),(v,6.));line((v,18.),(v,21.));line((3.,v),(6.,v));line((18.,v),(21.,v));}},
        Icon::Model => {for (a,b) in [((12.,3.),(20.,7.5)),((20.,7.5),(20.,16.5)),((20.,16.5),(12.,21.)),((12.,21.),(4.,16.5)),((4.,16.5),(4.,7.5)),((4.,7.5),(12.,3.)),((4.,7.5),(12.,12.)),((12.,12.),(20.,7.5)),((12.,12.),(12.,21.))] {line(a,b);}},
        Icon::Logs => {line((5.,7.),(10.,12.));line((10.,12.),(5.,17.));line((13.,17.),(20.,17.));},
        Icon::Search => {p.circle_stroke(at(10.,10.),rect.width()*0.27,s);line((15.,15.),(21.,21.));},
        Icon::Copy => {p.rect_stroke(Rect::from_min_max(at(8.,8.),at(20.,20.)),2.,s);line((15.,8.),(15.,4.));line((15.,4.),(4.,4.));line((4.,4.),(4.,15.));},
        Icon::Refresh => {p.circle_stroke(at(12.,12.),rect.width()*0.3,s);line((19.,4.),(19.,10.));line((19.,10.),(13.,10.));},
        Icon::Play => {p.add(egui::Shape::closed_line(vec![at(7.,4.),at(20.,12.),at(7.,20.)],s));},
        Icon::Stop => {p.rect_stroke(Rect::from_min_max(at(5.,5.),at(19.,19.)),2.,s);},
        Icon::Settings => {line((3.,7.),(21.,7.));line((3.,17.),(21.,17.));p.circle_filled(at(9.,7.),3.,SURFACE);p.circle_stroke(at(9.,7.),3.,s);p.circle_filled(at(16.,17.),3.,SURFACE);p.circle_stroke(at(16.,17.),3.,s);},
        Icon::Chart => {line((4.,3.),(4.,21.));line((4.,21.),(22.,21.));for (x,y) in [(8.,13.),(13.,8.),(18.,4.)] {p.rect_filled(egui::Rect::from_min_max(at(x,y),at(x+2.5,18.)),0.,color);}},
    }
}
fn label(p:&egui::Painter, at:egui::Pos2, value:&str, size:f32, color:Color32) {
    p.text(at,Align2::LEFT_TOP,value,FontId::proportional(size),color);
}
fn mono(p:&egui::Painter, at:egui::Pos2, value:&str, size:f32, color:Color32) {
    p.text(at,Align2::LEFT_TOP,value,FontId::monospace(size),color);
}
fn box_at(x:f32,y:f32,w:f32,h:f32)->Rect {Rect::from_min_size(pos2(x,y),vec2(w,h))}
fn button(ui:&mut egui::Ui, rect:Rect, title:&str, glyph:Icon, primary:bool, enabled:bool) -> egui::Response {
    let response=ui.interact(rect,ui.id().with((title,rect.min.x.to_bits(),rect.min.y.to_bits())),if enabled {Sense::click()} else {Sense::hover()});
    response.widget_info(||egui::WidgetInfo::labeled(egui::WidgetType::Button,enabled,title));
    let fill=if !enabled {Color32::from_rgb(31,31,36)} else if primary {if response.hovered() {Color32::from_rgb(100,143,235)} else {ACCENT}} else if response.hovered() {Color32::from_rgb(49,49,57)} else {Color32::from_rgb(38,38,43)};
    ui.painter().rect(rect,6.,fill,Stroke::new(1_f32,if primary && enabled {Color32::from_rgb(112,151,236)} else {Color32::from_rgb(58,58,67)}));
    let color=if enabled {TEXT} else {Color32::from_rgb(103,105,118)};
    icon(ui.painter(),box_at(rect.left()+11.,rect.center().y-8.,16.,16.),glyph,color);
    ui.painter().text(pos2(rect.left()+35.,rect.center().y),Align2::LEFT_CENTER,title,FontId::proportional(13.),color);
    if response.has_focus() {ui.painter().rect_stroke(rect.expand(2.),7.,Stroke::new(1_f32,BLUE));}
    if enabled {response.on_hover_cursor(egui::CursorIcon::PointingHand)} else {response}
}
fn child(ui:&mut egui::Ui, id:&str, rect:Rect) -> egui::Ui {
    let mut child=ui.new_child(UiBuilder::new().id_salt(id).max_rect(rect).layout(egui::Layout::top_down(egui::Align::Min)));
    child.set_clip_rect(rect.intersect(ui.clip_rect())); child
}
fn clipped(p:&egui::Painter, rect:Rect, value:&str, size:f32, color:Color32) {
    let mut job=egui::text::LayoutJob::simple(value.into(),FontId::proportional(size),color,rect.width().max(1.));
    job.wrap.max_rows=1;
    let galley=p.layout_job(job);
    p.with_clip_rect(rect).galley(rect.min,galley,color);
}

/// The workspace pages in navigation order. The array index is the `view`
/// value, so appending a page never renumbers an existing one.
const PAGES: [(&str,&str,Icon);7] = [
    ("Model server","Load a profile, monitor throughput and inspect engine output.",Icon::Server),
    ("Model library","Inspect the profiles already registered with your engine.",Icon::Model),
    ("Logs","Search engine and controller output in one workspace.",Icon::Logs),
    ("Backends & startup","Manage isolated storage, backend updates and optional startup loading.",Icon::Settings),
    ("Memory guards","See and configure interactive RAM, commit, GPU and paging limits.",Icon::Settings),
    ("Benchmarking","Performance, quality, and evidence — beautifully compared without hiding failures.",Icon::Chart),
    ("Engines","Monitor the shared controller and the official engine; start only through their guarded paths.",Icon::Engine),
];

impl App {
    pub(super) fn render(&mut self, ctx:&egui::Context, online:bool, loaded:bool, active:bool, transitioning:bool) {
        if self.confirm.is_none() {
            if ctx.input_mut(|i|i.consume_key(egui::Modifiers::CTRL,egui::Key::F)) {
                if self.view==2 {ctx.memory_mut(|m|m.request_focus(egui::Id::new("log-search")));}
                else {self.view=1;ctx.memory_mut(|m|m.request_focus(egui::Id::new("model-search")));}
            }
            if ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::F5)) {let _=self.refresh_tx.send(());}
        }
        egui::CentralPanel::default().frame(egui::Frame::none().fill(CANVAS)).show(ctx,|ui| {
            let screen=ui.max_rect(); let p=ui.painter().clone();
            let top=box_at(screen.left(),screen.top(),screen.width(),46.);
            p.rect_filled(top,0.,Color32::from_rgb(32,32,35));
            p.line_segment([top.left_bottom(),top.right_bottom()],Stroke::new(1_f32,LINE));
            p.image(self.logo.id(),box_at(16.,top.top()+7.,32.,32.),Rect::from_min_max(pos2(0.,0.),pos2(1.,1.)),Color32::WHITE);
            label(&p,pos2(53.,top.top()+13.),"Interfence Engine",14.,TEXT);
            if screen.width()>780. {label(&p,pos2(202.,top.top()+15.),"LOCAL INFERENCE",10.,MUTED);}
            let compact_nav=screen.width()<1100.;
            let sidebar=Rect::from_min_max(pos2(screen.left(),top.bottom()),pos2(screen.left()+if compact_nav {66.} else {194.},screen.bottom()));
            p.rect_filled(sidebar,0.,Color32::from_rgb(25,25,28)); p.line_segment([sidebar.right_top(),sidebar.right_bottom()],Stroke::new(1_f32,LINE));
            if !compact_nav {label(&p,pos2(23.,sidebar.top()+25.),"WORKSPACE",10.,MUTED);}
            for (i,(title,_,glyph)) in PAGES.iter().copied().enumerate() {
                let r=box_at(12.,sidebar.top()+51.+i as f32*44.,if compact_nav {42.} else {170.},38.);
                let response=ui.interact(r,ui.id().with(("nav",i)),Sense::click()).on_hover_text(title).on_hover_cursor(egui::CursorIcon::PointingHand);
                response.widget_info(||egui::WidgetInfo::labeled(egui::WidgetType::SelectableLabel,true,title));
                if response.clicked() {self.view=i;}
                let selected=self.view==i;
                if selected || response.hovered() {p.rect_filled(r,6.,if selected {Color32::from_rgb(48,48,55)} else {Color32::from_rgb(37,37,43)});}
                icon(&p,box_at(r.left()+12.,r.top()+11.,16.,16.),glyph,if selected {BLUE} else {MUTED});
                if !compact_nav {label(&p,pos2(r.left()+41.,r.top()+9.),title,13.,if selected {TEXT} else {MUTED});}
            }
            let y=sidebar.top()+396.;
            if !compact_nav {
            p.line_segment([pos2(23.,y-18.),pos2(171.,y-18.)],Stroke::new(1_f32,LINE));
            label(&p,pos2(23.,y),"CONNECTION",10.,MUTED);
            label(&p,pos2(23.,y+29.),"Windows host",13.,TEXT);
            mono(&p,pos2(23.,y+53.),&engines_ui::controller_endpoint(),11.,MUTED);
            label(&p,pos2(23.,y+86.),"Shared controller\nExisting model profiles\nNo engine overrides",12.,MUTED);
            if !online && button(ui,box_at(19.,y+161.,156.,36.),"Start controller",Icon::Play,false,!self.busy).clicked() {self.connect(ctx);}
            let official_state=official::state(&self.snap.official);
            let official_up=official_state=="live";
            let official_verified=official_up || official_state=="stopped";
            // A response on 8083 is not ownership proof: name the endpoint, never an owned engine.
            let official_label=match official_state {"live"=>"Endpoint responding · owner unverified","stopped"=>"Official engine · stopped","occupied"=>"Endpoint responding · unverified",_=>"Official engine · unreachable"};
            label(&p,pos2(23.,y+143.),official_label,9.,MUTED);
            // No managed stop exists for the official engine yet, so the legacy
            // broad process stop is never offered, on any page.
            let toggle=button(ui,box_at(19.,y+203.,156.,36.),if official_up {"Stop · unavailable"} else {"Start official engine"},if official_up {Icon::Stop} else {Icon::Play},false,official_verified && !self.busy && !official_up);
            let toggle=if official_up {toggle.on_disabled_hover_text("Safe process stop and restart are unresolved until a managed owner adapter exists.")} else if official_verified {toggle} else {toggle.on_hover_text(official::state_reason(&self.snap.official).unwrap_or("The official engine endpoint state is not verified."))};
            if toggle.clicked() {self.official_toggle(ctx);}
            if sidebar.height()>684. {
                label(&p,pos2(23.,sidebar.bottom()-49.),"Private, local inference",11.,MUTED);
                label(&p,pos2(23.,sidebar.bottom()-28.),"Rust desktop interface",11.,MUTED);
            }
            }

            let viewport=Rect::from_min_max(pos2(sidebar.right(),top.bottom()),screen.max);
            let mut workspace=child(ui,"workspace-page",viewport);
            egui::ScrollArea::vertical().id_salt("workspace-scroll").auto_shrink([false,false]).show(&mut workspace,|ui| {
            let narrow=ui.available_width()-56.<760.;
            let page_height=if self.view>=3 {ui.available_height()} else {ui.available_height().max(if narrow {940.} else {760.})};
            let (screen,_)=ui.allocate_exact_size(vec2(ui.available_width(),page_height),Sense::hover());
            let p=ui.painter().clone();
            let available=screen.width()-56.; let width=available.min(1560.);
            let left=screen.left()+28.+(available-width)*0.5; let right=left+width; let start=screen.top()+26.;
            let stacked=width<860.;
            let actions_y=start+if stacked {67.} else {5.};
            label(&p,pos2(left,start),PAGES[self.view].0,28.,TEXT);
            clipped(&p,box_at(left,start+40.,width,21.),PAGES[self.view].1,13.,MUTED);
            if self.view>=3 {
                let mut settings=child(ui,"backend-settings",Rect::from_min_max(pos2(left,start+84.),pos2(right,screen.bottom()-20.)));
                egui::ScrollArea::vertical().id_salt(("settings-scroll",self.view)).auto_shrink([false,false]).show(&mut settings,|ui| {
                    match self.view {
                        3 => self.backend_settings(ui,ctx,online,loaded,active,transitioning),
                        4 => self.guard_settings(ui,ctx,online,loaded,active,transitioning),
                        5 => self.benchmark_page(ui,ctx,online,loaded,active,transitioning),
                        _ => self.engines_page(ui,ctx,online,loaded,active,transitioning),
                    }
                });return;
            }
            let official_selected=official::is_official(&self.selected);
            let selected_loaded=self.is_loaded(&self.selected);
            let official_blocker=self.snap.models.iter().find(|m|m.id==self.selected).and_then(|m|official::start_blocker(&self.snap.official,m));
            let enabled=!self.busy && !active && !transitioning && !self.selected.is_empty() && !selected_loaded;
            let action_label=if selected_loaded {"Loaded"} else if official_selected {"Start engine"} else if online {"Load model"} else {"Start & load"};
            let action_hint=if selected_loaded {"This exact model is already loaded.".to_string()} else if official_selected {official_blocker.clone().unwrap_or_else(||"Start the official Strata engine on 8083. It loads its own model; nothing is sent through the controller.".to_string())} else {"Load this exact saved profile through the shared controller.".to_string()};
            if button(ui,box_at(right-146.,actions_y,146.,38.),action_label,Icon::Play,true,enabled).on_hover_text(action_hint).clicked() {self.confirm=Some(self.selected.clone());}
            let can_unload=!official_selected && online && loaded;
            let unload_hint=if official_selected {"The official engine cannot be stopped from this app yet. Stop it from its own owner."} else {"Free the loaded model while keeping the controller running."};
            if button(ui,box_at(right-253.,actions_y,96.,38.),if official_selected {"Unavailable"} else {"Unload"},Icon::Stop,false,can_unload && !active && !self.busy && !transitioning).on_hover_text(unload_hint).clicked() {self.action(None,ctx);}
            if button(ui,box_at(right-367.,actions_y,103.,38.),"Refresh",Icon::Refresh,false,!self.busy).on_hover_text("Refresh controller status · F5").clicked() {let _=self.refresh_tx.send(());}

            let status=box_at(left,start+if stacked {124.} else {81.},width,48.);
            p.rect(status,8.,SURFACE,Stroke::new(1_f32,LINE));
            let loaded_name=self.snap.models.iter().find(|m|Some(m.id.as_str())==self.snap.status["loaded_model"].as_str()).map(|m|m.title.as_str()).unwrap_or("Model");
            let state=if self.busy || self.action_error {self.message.clone()} else if transitioning {"Engine transition in progress".into()} else if !online {"Controller not connected".into()} else if loaded {format!("Loaded · {loaded_name}")} else {"Connected · no model loaded".into()};
            p.circle_filled(pos2(left+19.,status.center().y),3.,if online {BLUE} else {MUTED});
            clipped(&p,box_at(left+33.,status.top()+14.,(width-if width<950. {210.} else {330.}).max(100.),24.),&state,13.,TEXT);
            ui.interact(status,ui.id().with("status-detail"),Sense::hover()).on_hover_text(self.snap.error.as_deref().unwrap_or(&state));
            if !self.busy {
                if !online {if button(ui,box_at(right-175.,status.top()+7.,163.,34.),"Start controller",Icon::Play,false,true).clicked() {self.connect(ctx);}}
                else if width<950. {if button(ui,box_at(right-123.,status.top()+7.,111.,34.),"Profile",Icon::Settings,false,true).clicked() {self.inspect=true;}}
                else {mono(&p,pos2(right-285.,status.top()+17.),&engines_ui::controller_endpoint(),11.,MUTED);if button(ui,box_at(right-123.,status.top()+7.,111.,34.),"Copy URL",Icon::Copy,false,true).clicked() {ui.output_mut(|o|o.copied_text=format!("http://{}",engines_ui::controller_endpoint()));}}
            }
            let mut y=status.bottom()+24.;
            if self.view==0 {
                let selected=self.snap.models.iter().find(|m|m.id==self.selected);
                let rate=if online && active {self.snap.metrics.pointer("/live/tok_s").and_then(Value::as_f64).map(|n|format!("{n:.2}"))} else {None};
                let context=if loaded {self.snap.status["max_context"].as_u64().map(|n|number(&n.to_string()))} else {selected.map(|m|number(&m.context))};
                let activity=if online {self.snap.status.pointer("/activity/in_flight").and_then(Value::as_u64).map(|v|v.to_string()).unwrap_or("—".into())} else {"—".into()};
                let values:[(&str,String,String,String);4]=[("Decode rate",rate.unwrap_or("—".into()),"tokens / s".into(),format!("Last decode: {}",self.last_decode)),("Last prefill",self.prefill.trim_end_matches(" tok/s").into(),"tokens / s".into(),"Last engine measurement".into()),("Context capacity",context.unwrap_or("—".into()),"tokens".into(),if loaded {"Loaded profile · not occupied"} else {"Selected profile · not occupied"}.into()),("Active requests",activity,"active + queued".into(),"Reported by the controller".into())];
                let columns=if narrow {2} else {4};
                for (i,(title,value,unit,hint)) in values.into_iter().enumerate() {
                    let x=left+(i%columns) as f32*width/columns as f32+if i%columns>0 {22.} else {0.};
                    let my=y+(i/columns) as f32*108.;
                    if i%columns>0 {p.line_segment([pos2(x-22.,my),pos2(x-22.,my+88.)],Stroke::new(1_f32,LINE));}
                    label(&p,pos2(x,my),title,12.,MUTED); mono(&p,pos2(x,my+28.),&value,29.,TEXT);
                    let value_width=p.layout_no_wrap(value,FontId::monospace(29.),TEXT).size().x;
                    label(&p,pos2(x+value_width+9.,my+43.),&unit,10.,MUTED);label(&p,pos2(x,my+76.),&hint,11.,MUTED);
                }
                y+=if narrow {223.} else {115.};
            }
            let footer_y=screen.bottom()-28.;
            let bottom=footer_y-16.;
            let remaining=bottom-y;
            if self.view!=2 {
                let logs_height=if self.view==0 {(remaining*0.33).clamp(166.,260.)} else {0.};
                let workspace_height=(remaining-logs_height-if self.view==0 {20.} else {0.}).max(150.);
                let inspector_width=288.; let show_inspector=width>=950.; let library_right=if show_inspector {right-inspector_width-22.} else {right};
                self.library(ui,Rect::from_min_max(pos2(left,y),pos2(library_right,y+workspace_height)),loaded);
                if show_inspector {self.inspector(ui,box_at(right-inspector_width,y,inspector_width,workspace_height));}
                y+=workspace_height+20.;
            }
            if self.view!=1 {self.log_reader(ui,Rect::from_min_max(pos2(left,y),pos2(right,bottom.max(y+90.))));}
            let notice=if self.action_error {self.message.as_str()} else if self.busy {self.message.as_str()} else if !online {"Controller is offline. Start it here, or choose Start & load. No model is loaded by browsing."} else {self.message.as_str()};
            clipped(&p,box_at(left,footer_y,width-140.,24.),notice,11.,if self.action_error {Color32::from_rgb(228,174,180)} else {MUTED});
            label(&p,pos2(right-109.,footer_y),"Local / protected",10.,MUTED);
            });
        });
    }
    pub(super) fn official_toggle(&mut self, ctx:&egui::Context) {
        let up=official::state(&self.snap.official)=="live";
        if up {
            // No managed owner adapter exists, so the app cannot stop the
            // official engine and never falls back to a broad process kill.
            self.busy=false; self.action_error=true;
            self.message="The official engine cannot be stopped from this app: no managed owner adapter exists yet. Stop it from its own owner, then refresh.".into();
            return;
        }
        self.busy=true; self.action_error=false;
        self.message="Starting the official engine. It loads its own model…".into();
        let tx=self.tx.clone(); let refresh=self.refresh_tx.clone(); let ctx=ctx.clone();
        thread::spawn(move || {
            let r=official_start_action(None);
            let _=tx.send(Event::Action(r)); let _=refresh.send(()); ctx.request_repaint();
        });
    }
    fn library(&mut self, ui:&mut egui::Ui, rect:Rect, _loaded:bool) {
        let p=ui.painter().clone(); let title_y=rect.top()+8.;
        label(&p,pos2(rect.left(),title_y),"Available models",14.,TEXT);
        label(&p,pos2(rect.left()+125.,title_y+2.),&self.snap.models.len().to_string(),11.,MUTED);
        let sr=box_at(rect.right()-216.,rect.top(),216.,34.);
        p.rect(sr,6.,Color32::from_rgb(30,30,34),Stroke::new(1_f32,Color32::from_rgb(52,52,60)));
        icon(&p,box_at(sr.left()+9.,sr.top()+9.,15.,15.),Icon::Search,MUTED);
        ui.put(Rect::from_min_max(pos2(sr.left()+31.,sr.top()+6.),pos2(sr.right()-6.,sr.bottom()-4.)),egui::TextEdit::singleline(&mut self.filter).id(egui::Id::new("model-search")).hint_text("Search models…").frame(false).font(FontId::proportional(12.))).on_hover_text("Find a model · Ctrl+F");
        let headings_y=rect.top()+49.;
        label(&p,pos2(rect.left()+13.,headings_y),"Model",11.,MUTED);
        let show_context=rect.width()>=660.; let show_quant=rect.width()>=500.;
        let quant_x=rect.right()-if show_context {236.} else {174.}; let context_x=rect.right()-129.;
        if show_quant {label(&p,pos2(quant_x,headings_y),"Quantization",11.,MUTED);}
        if show_context {label(&p,pos2(context_x,headings_y),"Context",11.,MUTED);}
        label(&p,pos2(rect.right()-54.,headings_y),"State",11.,MUTED);
        p.line_segment([pos2(rect.left(),headings_y+25.),pos2(rect.right(),headings_y+25.)],Stroke::new(1_f32,LINE));
        let body=Rect::from_min_max(pos2(rect.left(),headings_y+31.),rect.max);
        let mut list=child(ui,"model-library",body); let query=self.filter.to_lowercase();
        egui::ScrollArea::vertical().id_salt("model-rows").auto_shrink([false,false]).show(&mut list,|ui| {
            let mut count=0;
            for m in &self.snap.models {
                if !format!("{} {} {}",m.name,m.id,m.quant).to_lowercase().contains(&query) {continue;} count+=1;
                let (r,response)=ui.allocate_exact_size(vec2(body.width()-2.,64.),Sense::click());
                let selected=self.selected==m.id;
                let fill=if selected {Color32::from_rgb(38,42,52)} else if response.hovered() {Color32::from_rgb(35,35,41)} else {Color32::TRANSPARENT};
                ui.painter().rect(r,6.,fill,Stroke::new(1_f32,if selected {Color32::from_rgb(57,69,89)} else {Color32::TRANSPARENT}));
                if selected {ui.painter().rect_filled(box_at(r.left(),r.top()+18.,2.,28.),2.,BLUE);}
                let glyph=box_at(r.left()+13.,r.top()+16.,31.,32.);
                ui.painter().rect(glyph,6.,Color32::from_rgb(42,43,49),Stroke::new(1_f32,if selected {Color32::from_rgb(76,89,112)} else {Color32::from_rgb(62,62,72)}));
                icon(ui.painter(),glyph.shrink(7.),Icon::Model,if selected {BLUE} else {MUTED});
                let text_right=if show_quant {quant_x-16.} else {r.right()-92.};
                clipped(ui.painter(),Rect::from_min_max(pos2(r.left()+55.,r.top()+12.),pos2(text_right,r.top()+34.)),&m.title,14.,TEXT);
                clipped(ui.painter(),Rect::from_min_max(pos2(r.left()+55.,r.top()+37.),pos2(text_right,r.bottom()-5.)),&format!("{} · {}",m.engine,m.id),11.,MUTED);
                if show_quant {mono(ui.painter(),pos2(quant_x,r.top()+24.),&m.quant,11.,MUTED);}
                if show_context {mono(ui.painter(),pos2(context_x,r.top()+24.),&short_context(&m.context),11.,MUTED);}
                let installed=m.cfg["installed"].as_bool()==Some(true);
                let official_state=official::state(&self.snap.official);
                let state=if self.is_loaded(m.id.as_str()) {"Loaded"} else if installed {if official_state=="stopped" || official_state=="live" {"Stopped"} else {"Unverified"}} else if selected {"Selected"} else {"Available"};
                ui.painter().text(pos2(r.right()-11.,r.center().y),Align2::RIGHT_CENTER,state,FontId::proportional(11.),if selected {BLUE} else {MUTED});
                response.widget_info(||egui::WidgetInfo::labeled(egui::WidgetType::SelectableLabel,true,&m.name));
                if response.double_clicked() {self.inspect=true;}
                let mut hint=format!("{}\nDouble-click to inspect settings",m.name);
                if !self.is_loaded(m.id.as_str()) {if let Some(reason)=official::start_blocker(&self.snap.official,m) {hint=format!("{hint}\n{reason}");}}
                if response.on_hover_text(hint).on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {self.selected=m.id.clone();}
                ui.add_space(1.);
            }
            if count==0 {ui.add_space(35.);ui.label(RichText::new("No matching profiles. Try a name or quantization.").color(MUTED));}
        });
    }
    fn inspector(&mut self,ui:&mut egui::Ui,rect:Rect) {
        ui.painter().rect(rect,9.,SURFACE,Stroke::new(1_f32,LINE));
        let Some(model)=self.snap.models.iter().find(|m|m.id==self.selected).cloned() else {label(ui.painter(),rect.min+vec2(18.,20.),"Select a model to inspect its profile",12.,MUTED);return;};
        let p=ui.painter().clone();let x=rect.left()+18.;
        label(&p,pos2(x,rect.top()+21.),"Selected profile",11.,MUTED);
        if button(ui,box_at(rect.right()-49.,rect.top()+10.,32.,32.),"",Icon::Copy,false,true).on_hover_text("Copy model identifier").clicked() {ui.output_mut(|o|o.copied_text=model.id.clone());}
        let glyph=box_at(x,rect.top()+57.,36.,38.);p.rect_filled(glyph,6.,Color32::from_rgb(41,43,50));icon(&p,glyph.shrink(8.),Icon::Model,BLUE);
        clipped(&p,box_at(x+46.,rect.top()+57.,rect.width()-81.,23.),&model.title,15.,TEXT);
        label(&p,pos2(x+46.,rect.top()+83.),&model.engine,11.,MUTED);
        let compact=rect.height()<360.;
        if !compact {
            let mut tags=vec!["PROFILE"];if model.mtp!="—" {tags.push("MTP");}if model.vision!="—" {tags.push("VISION");}
            for (i,tag) in tags.iter().enumerate() {let r=box_at(x+i as f32*60.,rect.top()+112.,53.,21.);p.rect_stroke(r,3.,Stroke::new(1_f32,Color32::from_rgb(60,60,70)));label(&p,r.min+vec2(6.,3.),tag,9.,MUTED);}
        }
        let content=Rect::from_min_max(pos2(x,rect.top()+if compact {107.} else {147.}),pos2(rect.right()-18.,rect.bottom()-48.));
        let mut details=child(ui,"profile-facts",content);
        egui::ScrollArea::vertical().id_salt("profile-facts-scroll").auto_shrink([false,false]).show(&mut details,|ui| {
            ui.spacing_mut().item_spacing.y=0.;
            for (title,value) in [("Quantization",model.quant.clone()),("Context",number(&model.context)),("KV cache",model.cache.clone()),("MTP depth",model.mtp.clone()),("Vision encoder",model.vision.clone()),("CPU threads",model::arg(&model.cfg,&["--threads"]))] {
                let (r,_)=ui.allocate_exact_size(vec2(content.width()-4.,if compact {22.} else {28.}),Sense::hover());
                label(ui.painter(),r.min,title,12.,MUTED);ui.painter().text(r.right_top(),Align2::RIGHT_TOP,value,FontId::monospace(11.),TEXT);
            }
        });
        if button(ui,box_at(x,rect.bottom()-45.,rect.width()-36.,32.),"Inspect profile settings",Icon::Settings,false,true).clicked() {self.inspect=true;}
    }
    fn log_reader(&mut self,ui:&mut egui::Ui,rect:Rect) {
        let p=ui.painter().clone();p.rect(rect,8.,Color32::from_rgb(18,18,20),Stroke::new(1_f32,LINE));
        let bar=box_at(rect.left()+1.,rect.top()+1.,rect.width()-2.,46.);p.rect_filled(bar,7.,Color32::from_rgb(33,33,37));
        icon(&p,box_at(bar.left()+13.,bar.top()+15.,16.,16.),Icon::Logs,MUTED);label(&p,pos2(bar.left()+39.,bar.top()+13.),"Server logs",13.,TEXT);
        if self.paused {label(&p,pos2(bar.left()+131.,bar.top()+15.),"Paused",11.,BLUE);}
        let compact=rect.width()<820.;
        let tools=Rect::from_min_max(pos2(if compact {rect.left()+10.} else {rect.right()-575.},bar.top()+if compact {46.} else {6.}),pos2(rect.right()-10.,bar.top()+if compact {86.} else {41.}));
        let mut toolbar=child(ui,"log-toolbar",tools);
        toolbar.horizontal(|ui| {
            egui::ComboBox::from_id_salt("log-source").width(118.).selected_text(["Engine","Controller errors","Controller output"][self.log_source]).show_ui(ui,|ui| {
                for (i,name) in ["Engine","Controller errors","Controller output"].into_iter().enumerate() {if ui.selectable_value(&mut self.log_source,i,name).changed() {self.log_dirty=true;}}
            });
            ui.add(egui::TextEdit::singleline(&mut self.log_filter).id(egui::Id::new("log-search")).desired_width(if compact {100.} else {132.}).hint_text("Filter logs…").font(FontId::proportional(12.)));
            ui.checkbox(&mut self.follow,"Follow");ui.checkbox(&mut self.paused,"Pause");
            if ui.button("Copy").clicked() {ui.output_mut(|o|o.copied_text=self.filtered_logs().join("\n"));}
        });
        p.line_segment([bar.left_bottom(),bar.right_bottom()],Stroke::new(1_f32,LINE));
        let body=Rect::from_min_max(pos2(rect.left()+14.,bar.bottom()+if compact {51.} else {10.}),rect.max-vec2(14.,12.));
        let mut reader=child(ui,"log-output",body);
        egui::ScrollArea::both().id_salt(("actual-logs",self.log_source)).auto_shrink([false,false]).stick_to_bottom(self.follow).show(&mut reader,|ui| {
            let lines=self.filtered_logs();
            if lines.is_empty() {ui.add_space(12.);ui.label(RichText::new(if self.log_source==0 && self.engine_path().is_none() {"No native log stream for this backend. Choose Controller output or Controller errors."} else if self.logs.is_empty() {"No output yet. New engine events will appear here."} else {"No lines match your filter."}).color(MUTED));}
            for line in lines {
                let lower=line.to_lowercase();let color=if lower.contains("error") || lower.contains("failed") {Color32::from_rgb(214,160,166)} else if lower.contains("warn") {Color32::from_rgb(198,177,138)} else if lower.contains("tokens per second") {BLUE} else {Color32::from_rgb(182,182,198)};
                ui.add(egui::Label::new(RichText::new(line).monospace().size(12.).color(color)).extend());
            }
        });
    }
    fn filtered_logs(&self)->Vec<String> {
        let hide=REDACT.get_or_init(||regex::Regex::new(r"(?i)Bearer\s+\S+").unwrap());
        let query=self.log_filter.to_lowercase();
        self.logs.lines().rev().take(1500).collect::<Vec<_>>().into_iter().rev().filter(|l|l.to_lowercase().contains(&query)).map(|l|hide.replace_all(l,"Bearer [redacted]").into_owned()).collect()
    }
    pub(super) fn dialogs(&mut self,ctx:&egui::Context,online:bool,active:bool,transitioning:bool) {
        if self.inspect {
            let cfg=self.selected_profile();
            let mut inspect=true;
            let mut edit_requested=false;
            egui::Window::new("Profile settings · read-only").open(&mut inspect).default_width(640.).show(ctx,|ui| {
                ui.label(&self.selected);ui.add_space(8.);ui.label(RichText::new(cfg["tradeoff"].as_str().unwrap_or("Existing configuration. No overrides are applied.")).color(MUTED));
                egui::ScrollArea::both().max_height(350.).show(ui,|ui| {ui.monospace(cfg["args"].as_array().map(|a|a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("\n")).unwrap_or("This profile is managed by LM Studio; no native command-line overrides.".into()));});
                ui.add_space(8.);
                if official::is_official(&self.selected) {
                    ui.label(RichText::new("The official engine owns this model's configuration; no editor is offered here.").color(MUTED));
                } else if ui.add_enabled(online && !self.busy,egui::Button::new("Edit load settings…")).on_hover_text("Edit controller-declared sampling settings. It applies on the next load and never modifies a resident model.").clicked() {
                    edit_requested=true;
                }
            });
            self.inspect = inspect && !edit_requested;
            if edit_requested { self.profile_editor_open(ctx); }
        }
        if let Some(target)=self.confirm.clone() {
            let official_target=official::is_official(&target);
            let official_blocker=if official_target {self.snap.models.iter().find(|m|m.id==target).and_then(|m|official::start_blocker(&self.snap.official,m))} else {None};
            if ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape)) {self.confirm=None;return;}
            let screen=ctx.screen_rect();let painter=ctx.layer_painter(egui::LayerId::new(egui::Order::Middle,egui::Id::new("load-backdrop")));painter.rect_filled(screen,0.,Color32::from_black_alpha(155));
            egui::Area::new(egui::Id::new("modal-input-blocker")).order(egui::Order::Middle).fixed_pos(screen.min).show(ctx,|ui|{ui.allocate_exact_size(screen.size(),Sense::click());});
            egui::Window::new("Load model profile").order(egui::Order::Foreground).collapsible(false).resizable(false).fixed_size([480.,220.]).anchor(Align2::CENTER_CENTER,[0.,0.]).show(ctx,|ui| {
                ui.add_space(9.);ui.label(RichText::new(self.snap.models.iter().find(|m|m.id==target).map(|m|m.title.as_str()).unwrap_or(&target)).size(21.));
                ui.add_space(8.);ui.label(RichText::new(&target).monospace().size(11.).color(MUTED));ui.add_space(12.);
                ui.label(if official_target {official_blocker.as_deref().unwrap_or("Start the official Strata engine on 8083. It loads its own model; the shared controller is not used.")} else if online {"Load this exact saved profile through the shared controller."} else {"Start the owned controller, then load this saved profile."});
                ui.label(RichText::new(if official_target {"The controller's model is never unloaded automatically. If one is loaded, unload it in the controller panel first."} else {"Existing context, caches and memory guards remain in force. A model switch waits for safe retirement."}).size(12.).color(MUTED));
                ui.add_space(18.);ui.horizontal(|ui| {if ui.button("Cancel").clicked() {self.confirm=None;}if ui.add_enabled(!active && !transitioning && !self.busy && official_blocker.is_none(),egui::Button::new(if official_target {"Start engine"} else if online {"Load model"} else {"Start & load"}).fill(ACCENT)).clicked() {self.confirm=None;self.action(Some(target.clone()),ctx);}});
            });
        }
        self.controller_stop_dialog(ctx,online);
        self.profile_editor_window(ctx,online,active,transitioning);
    }
}
fn number(value:&str)->String {if value=="—" {return value.into();}value.chars().rev().enumerate().flat_map(|(i,c)|if i>0 && i%3==0 {vec![',',c]} else {vec![c]}).collect::<String>().chars().rev().collect()}
fn short_context(value:&str)->String {value.parse::<u64>().map(|n|if n%1024==0 {format!("{}K",n/1024)} else {number(value)}).unwrap_or("—".into())}

#[cfg(test)]
mod tests {
    use super::*;

    // CPU-only egui frames: no native window, controller worker or GPU context.
    fn fixture(ctx: &egui::Context) -> App {
        let (tx,rx)=mpsc::channel(); let (refresh_tx,_)=mpsc::channel();
        let models=["requested-id","other-id"].into_iter().map(|id|Model {
            id:id.into(),name:format!("Profile {id}"),title:format!("Profile {id}"),context:"131072".into(),..Default::default()
        }).collect();
        App {bench:benchmarks::State::default(),profile:profile_editor::State::default(),load_target:None,load_started:None,last_guard_failure:String::new(),guard_draft:Value::Null,guard_revision:String::new(),guard_dirty:false,preferences:json!({"start_llamacpp":false,"startup_model":""}),startup_pending:false,backend_updates:[Value::Null,Value::Null],backend_confirm:None,view:0,inspect:false,action_error:false,logo:brand::texture(ctx),controller_stop:controller_stop_ui::State::default(),
            snap:Snapshot {models,..Default::default()}, selected:"requested-id".into(),filter:String::new(),
            log_filter:String::new(),log_source:0,logs:String::new(),follow:true,paused:false,log_dirty:false,
            busy:false,message:String::new(),confirm:None,tx,rx,refresh_tx,refreshed:Instant::now(),
            last_log_read:Instant::now(),prefill:"—".into(),last_decode:"—".into() }
    }
    fn frame(ctx: &egui::Context, app: &mut App, size: egui::Vec2) -> egui::FullOutput {
        frame_with_controller(ctx, app, size, false)
    }
    fn frame_with_controller(ctx: &egui::Context, app: &mut App, size: egui::Vec2, online: bool) -> egui::FullOutput {
        let loaded = online && app.snap.status["loaded"].as_bool().unwrap_or(false);
        ctx.run(egui::RawInput {screen_rect:Some(Rect::from_min_size(pos2(0.,0.),size)),..Default::default()},|ctx| {
            app.render(ctx,online,loaded,false,false);app.dialogs(ctx,online,false,false);app.loading_overlay(ctx,online);app.benchmark_dialog(ctx);
        })
    }
    fn text_rects(output: &egui::FullOutput, value: &str) -> Vec<Rect> {
        output.shapes.iter().filter_map(|shape| match &shape.shape {
            egui::epaint::Shape::Text(text) if text.galley.job.text==value => Some(text.galley.rect.translate(text.pos.to_vec2())),
            _ => None,
        }).collect()
    }
    #[test]
    fn benchmark_page_renders_actual_results_and_confirmation_keeps_exact_models_without_actions() {
        for size in [vec2(1320.,1000.),vec2(1024.,700.),vec2(682.,466.)] {
            let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);app.view=5;
            app.snap.benchmarks=json!({"suites":[{"id":"speed-v1","name":"Generation performance","ready":true,"max_samples":10,"count_label":"Repeats/model"}],
                "models":(0..12).map(|index|json!({"id":format!("unseen-model-{index}"),"name":format!("New family {index}"),"available":true,"supported_suites":["speed-v1"]})).collect::<Vec<_>>(),
                "results":[{"id":"saved-pilot","model":"Ornith 9B","suite":"ornith-interval-pilot","historical":true,"raw_tps":85.46,"correct":true,"status":"passed"}]});
            let _=frame(&ctx,&mut app,size);let output=frame(&ctx,&mut app,size);
            assert!(!text_rects(&output,"Run a benchmark").is_empty());
            let summary=text_rects(&output,"COMPATIBLE MODELS");assert!(!summary.is_empty());
            assert!(summary.iter().all(|rect|rect.right()<=size.x && rect.left()>=0.),"Summary must fit the viewport at {size:?}");
            assert!(text_rects(&output,"85.46").iter().all(|rect|rect.right()<=size.x),"Chart values must fit the viewport");
            assert!(!text_rects(&output,"12").is_empty());
            if size.y>=700. {assert!(!text_rects(&output,"Select all compatible").is_empty(),"Model selection controls at {size:?}");}
            assert!(!app.busy);assert!(app.rx.try_recv().is_err());
            app.bench.confirm=Some(("run".into(),json!({"models":["requested-id"],"suite":"speed-v1","samples":1,"confirm":true})));
            app.bench.models=vec!["other-id".into()];let _=frame(&ctx,&mut app,size);
            let output=frame(&ctx,&mut app,size);assert!(!text_rects(&output,"requested-id").is_empty());assert!(!app.busy);
        }
    }
    #[test]
    fn benchmark_selection_survives_a_transient_inventory_failure() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);app.view=5;
        app.bench.models=vec!["future-model".into()];app.bench.suite="future-suite".into();app.bench.samples=6;
        app.snap.benchmarks=json!({"api_error":"Temporary connection failure"});
        let _=frame(&ctx,&mut app,vec2(1320.,860.));
        assert_eq!(app.bench.models,vec!["future-model"]);assert_eq!(app.bench.suite,"future-suite");assert_eq!(app.bench.samples,6);
        assert!(!app.busy);assert!(app.rx.try_recv().is_err());
    }
    #[test]
    fn successful_external_retry_clears_only_the_stale_guard_banner() {
        let ctx=egui::Context::default();let mut app=fixture(&ctx);
        app.snap.status=json!({"load_memory_guard":{"state":"stopped","reason":"Actual Windows event","report":"saved-report"}});
        app.update_guard_notice(true,false,false);assert!(app.action_error);
        assert_eq!(app.message,"Model stopped: Actual Windows event");
        app.snap.status=json!({"loaded":true,"load_memory_guard":{"state":"ready"}});
        app.update_guard_notice(false,true,false);assert!(app.action_error);
        app.update_guard_notice(true,true,false);assert!(!app.action_error);
        assert_eq!(app.message,"Model loaded. Ready for inference.");assert!(app.last_guard_failure.is_empty());
        app.snap.status=json!({"loaded":false,"load_memory_guard":{"state":"unloaded"}});
        app.update_guard_notice(true,false,false);assert!(!app.action_error);
        assert_eq!(app.message,"Model unloaded. Choose Load model when ready.");
        app.message="Backend update failed".into();app.action_error=true;
        app.update_guard_notice(true,true,false);assert!(app.action_error);assert_eq!(app.message,"Backend update failed");
    }
    #[test]
    fn loading_overlay_appears_for_local_and_external_loads_without_fabricated_percent() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
        app.load_target=Some("requested-id".into());app.load_started=Some(Instant::now());
        let _=frame(&ctx,&mut app,vec2(1024.,700.));let output=frame(&ctx,&mut app,vec2(1024.,700.));
        assert!(!text_rects(&output,"Loading model").is_empty());
        app.load_target=None;app.load_started=None;
        app.snap.status=json!({"transition":"loading","model":"requested-id","loading_progress":{"phase":"weights","label":"Loading model weights","fraction":null,"elapsed_seconds":2.0}});
        assert!(app.load_overlay_state(true).is_some());
        let state=app.load_overlay_state(true).unwrap();assert_eq!(state.label,"Loading model weights");assert!(state.fraction.is_none());
        app.snap.benchmarks=json!({"job":{"state":"running"}});assert!(app.load_overlay_state(true).is_none());
        app.snap.benchmarks=Value::Null;
        app.snap.status=json!({"transition":null,"loaded":false,"load_memory_guard":{"state":"stopped","reason":"Load failed"}});
        assert!(app.load_overlay_state(true).is_none());
        app.snap.status=json!({"transition":null,"loaded":true});assert!(app.load_overlay_state(true).is_none());
    }
    #[test]
    fn residency_feedback_is_visible_without_implying_a_model_reload_or_hot_resize() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);app.view=4;
        app.snap.guard_settings=json!({"values":{},"fields":[]});
        app.snap.status=json!({"loaded":true,"load_memory_guard":{
            "state":"ready",
            "allocation_policy":{"original_mode":"none","effective_mode":"mmap"},
            "residency":{
                "state":"waiting_for_headroom","message":"Model stays loaded; new requests wait. Physical residency: 1100 MB.",
                "effective_gpu_request_headroom_bytes":800000000,
                "physical_residency":{
                    "adapter":"windows-pageable-working-set-v1","state":"bounded",
                    "target_free_ram_bytes":2000000000,"effective_maximum_working_set_bytes":1100000000,
                    "verified_adjustments":2,"recent_adjustments":[
                        {"operation":"bound","maximum_bytes":1200000000},
                        {"operation":"bound","maximum_bytes":1100000000}
                    ]
                }
            }
        }});
        let size = vec2(1320., 860.);
        let _ = frame_with_controller(&ctx, &mut app, size, true);
        let output = frame_with_controller(&ctx, &mut app, size, true);
        for text in [
            "Shared controller · current load", "Saved weight loading: none", "Effective weight loading: mmap",
            "RAM adaptation support: Supported", "RAM adaptation enabled: Yes",
            "RAM adaptation state: Active · working set capped", "Target free RAM: 2000.000 MB",
            "Working-set cap: 1100.000 MB", "Last RAM adjustment: Set cap to 1100.000 MB",
            "Request admission", "Request admission state: waiting_for_headroom",
            "Request GPU target: 800.000 MB · load-admission reserve unchanged",
        ] {
            assert!(!text_rects(&output, text).is_empty(), "Expected status label: {text}");
        }
        assert!(text_rects(&output, "GPU request admission").is_empty());
        assert!(text_rects(&output, "Model stays loaded; new requests wait. Physical residency: 1100 MB.").is_empty());

        // The old ready snapshot remains after the connection or its freshness expires.
        let output = frame_with_controller(&ctx, &mut app, size, false);
        for text in [
            "Shared controller · stale load record",
            "RAM adaptation state: Unknown · controller status is stale",
            "Last observed working-set cap: 1100.000 MB",
            "Last reported request admission state: waiting_for_headroom",
            "Last reported request GPU target: 800.000 MB · load-admission reserve unchanged",
        ] {
            assert!(!text_rects(&output, text).is_empty(), "Expected stale status label: {text}");
        }
        assert!(text_rects(&output, "RAM adaptation state: Active · working set capped").is_empty());
        assert!(text_rects(&output, "Working-set cap: 1100.000 MB").is_empty());

        app.snap.status["loaded"] = json!(false);
        app.snap.status["load_memory_guard"]["state"] = json!("unloaded");
        let output = frame_with_controller(&ctx, &mut app, size, true);
        assert!(!text_rects(&output, "RAM adaptation state: Inactive · last load only").is_empty());
        assert!(!text_rects(&output, "Last observed working-set cap: 1100.000 MB").is_empty());
        assert!(text_rects(&output, "RAM adaptation state: Active · working set capped").is_empty());
        app.snap.status["loaded"] = json!(true);
        app.snap.status["load_memory_guard"]["state"] = json!("ready");

        app.snap.guard_settings = json!({"api_error":"Settings are temporarily unavailable."});
        app.snap.status["load_memory_guard"]["residency"]["physical_residency"] = json!({"supported":false,"enabled":false,"active":false,
            "unavailable_reason":"This runtime has no reviewed working-set adapter."});
        let combined = "Memory headroom is low; new requests wait. This runtime has no reviewed working-set adapter.";
        app.snap.status["load_memory_guard"]["residency"]["message"] = json!(combined);
        let output = frame_with_controller(&ctx, &mut app, size, true);
        assert!(!text_rects(&output, "RAM adaptation support: Unsupported").is_empty());
        assert_eq!(text_rects(&output, "RAM adaptation unavailable: This runtime has no reviewed working-set adapter.").len(), 1);
        assert!(text_rects(&output, combined).is_empty());
        assert!(text_rects(&output, "GPU request admission").is_empty());
        assert!(text_rects(&output, "RAM adaptation state: Active · working set capped").is_empty());
        assert!(!text_rects(&output, "Request admission state: waiting_for_headroom").is_empty());

        app.snap.status["load_memory_guard"]["residency"]["physical_residency"] = Value::Null;
        let output = frame_with_controller(&ctx, &mut app, size, true);
        assert!(!text_rects(&output, "RAM adaptation support: Unknown").is_empty());
        assert!(!text_rects(&output, "RAM adaptation state: Unknown").is_empty());
        assert!(text_rects(&output, "RAM adaptation support: Unsupported").is_empty());
        assert!(!app.busy);assert!(app.rx.try_recv().is_err());
    }
    #[test]
    fn guard_page_exposes_units_and_does_not_replace_unsaved_edits() {
        for size in [vec2(1320.,860.),vec2(1024.,700.),vec2(682.,466.)] {
            let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);app.view=4;
            let document=json!({"revision":"a","values":{"commit_stop_bytes":200000000},
                "fields":[{"key":"commit_stop_bytes","label":"Available Windows commit before stopping","kind":"bytes","minimum":0,"maximum":1099511627776_u64,"default":200000000}],
                "fixed_checks":"Telemetry and ownership stay required"});
            app.accept_guard_document(&document);app.snap.guard_settings=document.clone();
            let _=frame(&ctx,&mut app,size);let output=frame(&ctx,&mut app,size);
            assert!(!text_rects(&output,"Available Windows commit before stopping").is_empty());
            assert!(!text_rects(&output,"Save memory guards").is_empty());
            app.guard_draft["commit_stop_bytes"]=json!(300000000);app.guard_dirty=true;
            app.accept_guard_document(&json!({"revision":"b","values":{"commit_stop_bytes":400000000}}));
            assert_eq!(app.guard_draft["commit_stop_bytes"],300000000);
            assert_eq!(app.guard_revision,"a");assert!(!app.busy);assert!(app.rx.try_recv().is_err());
        }
    }
    #[test]
    fn backend_page_exposes_both_updaters_and_opt_in_startup_without_model_actions() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);app.view=3;
        let _=frame(&ctx,&mut app,vec2(1320.,1000.));let output=frame(&ctx,&mut app,vec2(1320.,1000.));
        assert!(!text_rects(&output,"llama.cpp · Windows Vulkan x64").is_empty());
        assert!(!text_rects(&output,"Strata · Windows HIP RDNA3").is_empty());
        assert!(!text_rects(&output,"Start llama.cpp on app startup").is_empty());
        assert!(!app.busy);assert!(app.rx.try_recv().is_err());
    }
    #[test]
    fn backend_release_results_and_status_remain_reachable_by_scrolling() {
        for size in [vec2(1320.,860.),vec2(1024.,700.),vec2(682.,466.)] {
            let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);app.view=3;
            app.backend_updates=[json!({"version":"b123","installed":false}),json!({"version":"v123","installed":false})];
            app.message="Backend results remain reachable".into();
            let _=frame(&ctx,&mut app,size);let _=frame(&ctx,&mut app,size);
            for _ in 0..3 {
                let _=ctx.run(egui::RawInput {screen_rect:Some(Rect::from_min_size(pos2(0.,0.),size)),
                    events:vec![egui::Event::PointerMoved(pos2(size.x-100.,size.y-100.))],..Default::default()},|ctx| {
                    ctx.input_mut(|input|input.smooth_scroll_delta=vec2(0.,-10000.));
                    app.render(ctx,false,false,false,false);
                });
            }
            let output=frame(&ctx,&mut app,size);
            let status=text_rects(&output,"Backend results remain reachable");
            let rect=status.first().expect("scrolled status");
            assert!(rect.top()>=46. && rect.bottom()<=size.y,"backend status clipped at {size:?}: {rect:?}");
            assert!(!app.busy);assert!(app.rx.try_recv().is_err());
        }
    }
    #[test]
    fn header_actions_do_not_overlap_at_minimum_size_or_large_zoom() {
        for size in [vec2(1320.,860.),vec2(1024.,700.),vec2(682.,466.)] {
            let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
            let _=frame(&ctx,&mut app,size);let output=frame(&ctx,&mut app,size);
            let titles=text_rects(&output,"Model server");
            let title=titles.iter().max_by(|a,b|a.height().total_cmp(&b.height())).expect("workspace title");
            let actions=text_rects(&output,"Start & load");let action=actions.first().expect("load action");
            assert!(!title.intersects(*action),"header overlap at {size:?}");
            assert!(title.left()>=0. && action.right()<=size.x,"header outside viewport at {size:?}");
        }
    }
    #[test]
    fn confirmation_keeps_its_original_model_after_selection_changes() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
        app.confirm=Some("requested-id".into());app.selected="other-id".into();
        let _=frame(&ctx,&mut app,vec2(1320.,860.));
        let output=frame(&ctx,&mut app,vec2(1320.,860.));
        // The dialog renders a standalone identifier; library subtitles include
        // their engine prefix, so they cannot satisfy this assertion.
        assert!(!text_rects(&output,"requested-id").is_empty());
        assert!(text_rects(&output,"other-id").is_empty());
    }
    #[test]
    fn installed_official_rows_render_stopped_and_keep_their_selection() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
        let entry=json!({"model":"installed-model","context":4096,"config":"strata-installed-model.json","startable":true,"launcher":"run-qwen4-installed-model.bat","unavailable":null});
        let row=model::installed_official_model(&entry);
        app.snap.official=json!({"up":false,"state":"stopped","models":[],"installed":[entry],"reason":null});
        app.snap.models.push(row);
        app.selected="official:installed-model".into();
        let output=frame(&ctx,&mut app,vec2(1320.,860.));
        assert!(!text_rects(&output,"Stopped").is_empty());
        assert!(!text_rects(&output,"Start engine").is_empty());
        assert_eq!(app.selected,"official:installed-model");
        let models=app.snap.models.clone();
        app.reconcile_selection(&models,&Value::Null);
        assert_eq!(app.selected,"official:installed-model");
        // An unverified endpoint is not rendered as a verified stopped state.
        app.snap.official["state"]=json!("occupied");
        app.snap.official["reason"]=json!("it answered HTTP 401");
        let output=frame(&ctx,&mut app,vec2(1320.,860.));
        assert!(text_rects(&output,"Stopped").is_empty());
        assert!(!text_rects(&output,"Unverified").is_empty());
    }
    #[test]
    fn refused_or_already_loaded_official_start_touches_no_peer_and_spawns_nothing() {
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
        let entry=json!({"model":"installed-model","context":4096,"config":"strata-installed-model.json","startable":true,"launcher":"run-qwen4-installed-model.bat","unavailable":null});
        let row=model::installed_official_model(&entry);
        app.snap.models.push(row);
        app.snap.official=json!({"up":false,"state":"occupied","models":[],"installed":[entry],"reason":"it answered HTTP 401"});
        app.action(Some("official:installed-model".into()),&ctx);
        assert!(app.action_error);
        assert!(app.message.contains("not verified"));
        assert!(!app.busy);
        assert!(app.rx.try_recv().is_err());
        app.snap.official=json!({"up":true,"state":"live","models":[{"id":"installed-model","status":{"value":"loaded"}}],"installed":[],"reason":null});
        app.action_error=false;app.message.clear();
        app.action(Some("official:installed-model".into()),&ctx);
        assert!(!app.action_error);
        assert!(app.message.contains("already Loaded"));
        assert!(!app.busy);
        assert!(app.rx.try_recv().is_err());
    }
    #[test]
    fn workspace_pages_keep_their_existing_indexes() {
        let titles: Vec<_> = PAGES.iter().map(|page| page.0).collect();
        assert_eq!(titles, ["Model server", "Model library", "Logs", "Backends & startup", "Memory guards", "Benchmarking", "Engines"]);
        // The --memory-guards and --benchmarks presets still address the same pages.
        assert_eq!(PAGES[4].0, "Memory guards");
        assert_eq!(PAGES[5].0, "Benchmarking");
    }
    #[test]
    fn engines_page_is_safe_at_minimum_and_wide_sizes() {
        for size in [vec2(1024., 700.), vec2(2560., 1440.)] {
            let ctx = egui::Context::default();
            configure(&ctx);
            let mut app = fixture(&ctx);
            app.view = 6;
            app.snap.status = json!({"service":"strata","controller":1,"loaded":true,"loaded_model":"requested-id",
                "transition":null,"retiring":false,"activity":{"in_flight":0}});
            app.snap.official = json!({"up":true,"state":"live",
                "models":[{"id":"official-live","status":{"value":"loaded"}}],
                "installed":[{"model":"installed-model","context":131072,"config":"strata-installed-model.json",
                    "startable":true,"launcher":"run-qwen4-installed-model.bat","unavailable":null}],
                "reason":null});
            let _ = frame_with_controller(&ctx, &mut app, size, true);
            let output = frame_with_controller(&ctx, &mut app, size, true);
            for text in [
                "Engines", "Shared controller", "Official Strata engine",
                "Model serving · 192.168.0.13:8082", "Private backend · 127.0.0.1:19082",
                "Model serving · 127.0.0.1:8083",
                "Loaded model: requested-id · Loaded", "Endpoint reports: official-live · Loaded",
                "installed-model",
            ] {
                assert!(!text_rects(&output, text).is_empty(), "missing {text} at {size:?}");
            }
            for memory in [
                "RAM: Unavailable · no engine-specific memory evidence is reported",
                "VRAM: Unavailable · no engine-specific memory evidence is reported",
            ] {
                assert_eq!(text_rects(&output, memory).len(), 2, "both engines must state {memory} at {size:?}");
            }
            let texts: Vec<_> = output.shapes.iter().filter_map(|shape| match &shape.shape {
                egui::epaint::Shape::Text(text) => Some(text.galley.job.text.clone()),
                _ => None,
            }).collect();
            assert!(texts.iter().all(|text| !text.starts_with("Version:")), "an unreported version was rendered at {size:?}");
            // The legacy broad official process stop is not offered here, and the
            // unresolved safe stop/restart is stated instead of claimed as done.
            assert!(text_rects(&output, "Stop official engine").is_empty(), "the broad official stop leaked at {size:?}");
            assert!(!text_rects(&output, "Stop and restart are unresolved until a managed owner adapter exists. The broad official process stop is not offered here.").is_empty());
            if size.x > 1100. {
                // The persistent sidebar is visible at this width; it never
                // offers the broad stop.
                assert!(!text_rects(&output, "Stop · unavailable").is_empty(), "the sidebar control was not neutralized at {size:?}");
                // A live endpoint is named as an endpoint with unverified
                // ownership, and the old ownership claim is gone.
                let live_label = text_rects(&output, "Endpoint responding · owner unverified");
                let rect = live_label.first().expect("ownership-neutral live sidebar label");
                assert!(rect.right() <= 194., "the live sidebar label overflows the sidebar: {rect:?}");
                assert!(text_rects(&output, "Official engine · running").is_empty(), "the old ownership claim is still rendered at {size:?}");
            }
            // Every other page neutralizes the same control: no broad stop is
            // offered from the sidebar, and the prior stop path now refuses.
            app.view = 0;
            app.selected = "official:installed-model".into();
            let _ = frame_with_controller(&ctx, &mut app, size, true);
            let output = frame_with_controller(&ctx, &mut app, size, true);
            assert!(text_rects(&output, "Stop official engine").is_empty(), "the broad official stop leaked off the Engines page at {size:?}");
            assert!(!text_rects(&output, "Unavailable").is_empty(), "the official Unload is not declared unavailable at {size:?}");
            assert!(text_rects(&output, "Unload").is_empty(), "an official Unload control was offered at {size:?}");
            if size.x > 1100. {
                assert!(!text_rects(&output, "Stop · unavailable").is_empty(), "the sidebar stop was not neutralized at {size:?}");
            }
            app.busy = false;
            app.action_error = false;
            app.message.clear();
            app.official_toggle(&ctx);
            assert!(app.action_error, "the sidebar stop path must refuse");
            assert!(app.message.contains("cannot be stopped"), "{}", app.message);
            assert!(!app.busy);
            assert!(app.rx.try_recv().is_err(), "the sidebar stop path must not start a worker at {size:?}");
            app.view = 6;
            // An offline controller still offers its existing guarded start.
            let offline = frame_with_controller(&ctx, &mut app, size, false);
            assert!(!text_rects(&offline, "Start controller").is_empty());
            // A reported version is shown exactly; it is never invented.
            app.snap.status["version"] = json!("0.1.75.2");
            app.snap.official["version"] = json!("0.1.75.1");
            let output = frame_with_controller(&ctx, &mut app, size, true);
            assert!(!text_rects(&output, "Version: 0.1.75.2").is_empty());
            assert!(!text_rects(&output, "Version: 0.1.75.1").is_empty());
            assert!(!app.busy);
            assert!(app.rx.try_recv().is_err());
        }
    }
    #[test]
    fn profile_editor_renders_only_declared_typed_controls() {
        fn profile_document() -> Value {
            json!({
                "model": "requested-id", "editable": true,
                "capability": {"version": 1, "settings": [{"name": "temperature", "flag": "--temp", "minimum": 0.0, "maximum": 2.0}]},
                "profile_sha256": "a".repeat(64), "base_profile_sha256": "b".repeat(64), "catalog_sha256": "c".repeat(64),
                "history": [], "values": {"temperature": 0.7}, "resident": false,
                "applies": "Next load; a resident model is never hot-modified."
            })
        }
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
        app.profile=profile_editor::State::synthetic("requested-id",profile_document());
        let _=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);let output=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);
        for text in ["Edit load settings","temperature","--temp","Allowed 0–2","Save","Next load; a resident model is never hot-modified."] {
            assert!(!text_rects(&output,text).is_empty(),"missing {text}");
        }
        // A declared setting without an implemented typed control is shown
        // disabled, never rendered as a free-form argument.
        let mut unsupported=profile_document();
        unsupported["capability"]["settings"].as_array_mut().unwrap().push(json!({"name":"top_p","flag":"--top-p","minimum":0.0,"maximum":1.0}));
        unsupported["values"]=json!({"temperature":0.7,"top_p":0.9});
        app.profile=profile_editor::State::synthetic("requested-id",unsupported);
        let _=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);let output=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);
        assert!(!text_rects(&output,"This app has no typed control for this setting yet; it is shown, never guessed.").is_empty());
        // The backend's read-only reason replaces the controls.
        let mut read_only=profile_document();
        read_only["editable"]=json!(false);
        read_only["reason"]=json!("This profile does not declare an editable sampling capability.");
        read_only["values"]=json!({});
        read_only.as_object_mut().unwrap().remove("capability");
        app.profile=profile_editor::State::synthetic("requested-id",read_only);
        let _=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);let output=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);
        assert!(!text_rects(&output,"This profile does not declare an editable sampling capability.").is_empty());
        assert!(text_rects(&output,"Save").is_empty());
        assert!(!app.busy);assert!(app.rx.try_recv().is_err());
    }
    #[test]
    fn engines_stop_is_bound_to_the_verified_controller_identity_only() {
        fn stop_identity() -> controller_stop_ui::Identity {
            controller_stop_ui::Identity {
                pid: 4321,
                start_utc: "2026-12-08T06:33:23.5030000Z".into(),
                created_100ns: 134_411_852_035_030_000,
                executable: PathBuf::from(r"D:\Codex\strata\candidate-0.1.75.2\control\python\python.exe"),
                config_flag: controller_engine::ConfigFlag::Catalog,
                config: PathBuf::from(r"D:\Codex\strata\models.json"),
            }
        }
        let ctx = egui::Context::default();
        configure(&ctx);
        let mut app = fixture(&ctx);
        app.view = 6;
        // No declaration from the controller: the control is present but
        // unavailable, and nothing is read, spawned or stopped.
        app.snap.status = json!({"service":"strata","controller":1,"loaded":false,"loaded_model":null,
            "transition":null,"retiring":false,"activity":{"in_flight":0}});
        let output = frame_with_controller(&ctx, &mut app, vec2(1320., 900.), true);
        assert!(!text_rects(&output, "Stop controller…").is_empty());
        assert!(app.controller_stop.confirm.is_none());
        assert!(!app.busy);
        assert!(app.rx.try_recv().is_err());

        let status = json!({"service":"strata","controller":1,"strict_retirement":1,"loaded":false,
            "loaded_model":null,"transition":null,"retiring":false,"activity":{"in_flight":0}});
        app.snap.status = status.clone();
        // An unverifiable helper is shown as conditional, never as supported.
        app.controller_stop = controller_stop_ui::State::injected(
            Err("helper bytes differ".into()),
            Ok(stop_identity()),
        );
        let output = frame_with_controller(&ctx, &mut app, vec2(1320., 900.), true);
        assert!(!text_rects(&output, "Stop capability: conditional").is_empty());
        assert!(app.controller_stop.confirm.is_none());
        assert!(app.rx.try_recv().is_err());

        // A verified identity makes the control ready, but it still starts
        // nothing by itself.
        app.controller_stop = controller_stop_ui::State::injected(Ok(()), Ok(stop_identity()));
        let confirmation = match app.controller_stop.availability(&status, true) {
            controller_stop_ui::Availability::Ready(confirmation) => confirmation,
            other => panic!("{other:?}"),
        };
        let output = frame_with_controller(&ctx, &mut app, vec2(1320., 900.), true);
        assert!(!text_rects(&output, "Stop controller…").is_empty());
        assert!(app.rx.try_recv().is_err());

        app.controller_stop.confirm = Some(confirmation);
        // A new egui window paints on its second frame; the app repaints
        // continuously, so this is the normal dialog appearance delay.
        let _ = frame_with_controller(&ctx, &mut app, vec2(1320., 900.), true);
        let output = frame_with_controller(&ctx, &mut app, vec2(1320., 900.), true);
        let texts: Vec<String> = output
            .shapes
            .iter()
            .filter_map(|shape| match &shape.shape {
                egui::epaint::Shape::Text(text) => Some(text.galley.job.text.clone()),
                _ => None,
            })
            .collect();
        for text in [
            "Process ID: 4321",
            "Process start: 2026-12-08T06:33:23.5030000Z",
            "Memory release is not proven by stopping a process; it is reported separately only when measured.",
        ] {
            assert!(
                !text_rects(&output, text).is_empty(),
                "missing {text}; rendered texts: {texts:?}"
            );
        }
        // Opening the dialog is not a stop: no worker runs and nothing is busy.
        assert!(!app.busy);
        assert!(app.rx.try_recv().is_err());
        assert!(app.controller_stop.confirm.is_some());
    }

    #[test]
    fn profile_editor_is_unavailable_offline_and_never_opens_for_the_official_engine() {
        fn profile_document() -> Value {
            json!({
                "model": "requested-id", "editable": true,
                "capability": {"version": 1, "settings": [{"name": "temperature", "flag": "--temp", "minimum": 0.0, "maximum": 2.0}]},
                "profile_sha256": "a".repeat(64), "base_profile_sha256": "b".repeat(64), "catalog_sha256": "c".repeat(64),
                "history": [], "values": {"temperature": 0.7}, "resident": false,
                "applies": "Next load; a resident model is never hot-modified."
            })
        }
        let ctx=egui::Context::default();configure(&ctx);let mut app=fixture(&ctx);
        app.profile=profile_editor::State::synthetic("requested-id",profile_document());
        let _=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),false);let output=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),false);
        assert!(!text_rects(&output,"The shared controller is offline. Saved values may still be shown, but no edit can be read or confirmed until it is connected.").is_empty());
        // An unknown state is stated, never guessed into a control.
        app.profile=profile_editor::State::synthetic_error("requested-id","Controller HTTP 404: Profile editing is not available");
        let _=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);let output=frame_with_controller(&ctx,&mut app,vec2(1024.,700.),true);
        assert!(!text_rects(&output,"Controller HTTP 404: Profile editing is not available").is_empty());
        assert!(!text_rects(&output,"No exact profile document is loaded. Choose Refresh profile; nothing is guessed.").is_empty());
        // Official-engine configurations have no editor entrypoint.
        app.profile=profile_editor::State::default();
        app.selected="official:installed-model".into();
        app.profile_editor_open(&ctx);
        assert!(!app.profile.open);
        assert!(!app.busy);assert!(app.rx.try_recv().is_err());
    }
}
