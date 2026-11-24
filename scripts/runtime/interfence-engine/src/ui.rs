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
enum Icon { Server, Model, Logs, Search, Copy, Refresh, Play, Stop, Settings, Chart }
fn icon(p: &egui::Painter, rect: Rect, kind: Icon, color: Color32) {
    let s=Stroke::new(1.3_f32,color);
    let at=|x:f32,y:f32|pos2(rect.left()+rect.width()*x/24.,rect.top()+rect.height()*y/24.);
    let line=|a:(f32,f32),b:(f32,f32)| {p.line_segment([at(a.0,a.1),at(b.0,b.1)],s);};
    match kind {
        Icon::Server => {for y in [3.,14.] {p.rect_stroke(Rect::from_min_max(at(4.,y),at(20.,y+7.)),2.,s);line((8.,y+3.5),(9.,y+3.5));line((13.,y+3.5),(17.,y+3.5));}},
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
            label(&p,pos2(53.,top.top()+13.),"interfence-engine",14.,TEXT);
            if screen.width()>780. {label(&p,pos2(186.,top.top()+15.),"LOCAL INFERENCE",10.,MUTED);}
            let compact_nav=screen.width()<1100.;
            let sidebar=Rect::from_min_max(pos2(screen.left(),top.bottom()),pos2(screen.left()+if compact_nav {66.} else {194.},screen.bottom()));
            p.rect_filled(sidebar,0.,Color32::from_rgb(25,25,28)); p.line_segment([sidebar.right_top(),sidebar.right_bottom()],Stroke::new(1_f32,LINE));
            if !compact_nav {label(&p,pos2(23.,sidebar.top()+25.),"WORKSPACE",10.,MUTED);}
            for (i,(title,glyph)) in [("Model server",Icon::Server),("Model library",Icon::Model),("Logs",Icon::Logs),("Backends",Icon::Settings),("Memory guards",Icon::Settings),("Benchmarks",Icon::Chart)].into_iter().enumerate() {
                let r=box_at(12.,sidebar.top()+51.+i as f32*44.,if compact_nav {42.} else {170.},38.);
                let response=ui.interact(r,ui.id().with(("nav",i)),Sense::click()).on_hover_text(title).on_hover_cursor(egui::CursorIcon::PointingHand);
                response.widget_info(||egui::WidgetInfo::labeled(egui::WidgetType::SelectableLabel,true,title));
                if response.clicked() {self.view=i;}
                let selected=self.view==i;
                if selected || response.hovered() {p.rect_filled(r,6.,if selected {Color32::from_rgb(48,48,55)} else {Color32::from_rgb(37,37,43)});}
                icon(&p,box_at(r.left()+12.,r.top()+11.,16.,16.),glyph,if selected {BLUE} else {MUTED});
                if !compact_nav {label(&p,pos2(r.left()+41.,r.top()+9.),title,13.,if selected {TEXT} else {MUTED});}
            }
            let y=sidebar.top()+352.;
            if !compact_nav {
            p.line_segment([pos2(23.,y-18.),pos2(171.,y-18.)],Stroke::new(1_f32,LINE));
            label(&p,pos2(23.,y),"CONNECTION",10.,MUTED);
            label(&p,pos2(23.,y+29.),"Windows host",13.,TEXT);
            mono(&p,pos2(23.,y+53.),"192.168.0.13:8082",11.,MUTED);
            label(&p,pos2(23.,y+86.),"Shared controller\nExisting model profiles\nNo engine overrides",12.,MUTED);
            if !online && button(ui,box_at(19.,y+161.,156.,36.),"Start controller",Icon::Play,false,!self.busy).clicked() {self.connect(ctx);}
            label(&p,pos2(23.,sidebar.bottom()-49.),"Private, local inference",11.,MUTED);
            label(&p,pos2(23.,sidebar.bottom()-28.),"Rust desktop interface",11.,MUTED);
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
            label(&p,pos2(left,start),["Model server","Model library","Engine logs","Backends & startup","Memory guards","Benchmarking"][self.view],28.,TEXT);
            clipped(&p,box_at(left,start+40.,width,21.),["Load a profile, monitor throughput and inspect engine output.","Inspect the profiles already registered with your engine.","Search engine and controller output in one workspace.","Manage isolated storage, backend updates and optional startup loading.","See and configure interactive RAM, commit, GPU and paging limits.","Performance, quality, and evidence — beautifully compared without hiding failures."][self.view],13.,MUTED);
            if self.view>=3 {
                let mut settings=child(ui,"backend-settings",Rect::from_min_max(pos2(left,start+84.),pos2(right,screen.bottom()-20.)));
                egui::ScrollArea::vertical().id_salt(("settings-scroll",self.view)).auto_shrink([false,false]).show(&mut settings,|ui| {
                    if self.view==3 {self.backend_settings(ui,ctx,online,loaded,active,transitioning);}
                    else if self.view==4 {self.guard_settings(ui,ctx,online,loaded,active,transitioning);}
                    else {self.benchmark_page(ui,ctx,online,loaded,active,transitioning);}
                });return;
            }
            let selected_loaded=loaded && self.snap.status["loaded_model"].as_str()==Some(self.selected.as_str());
            let enabled=!self.busy && !active && !transitioning && !self.selected.is_empty() && !selected_loaded;
            if button(ui,box_at(right-146.,actions_y,146.,38.),if selected_loaded {"Loaded"} else if online {"Load model"} else {"Start & load"},Icon::Play,true,enabled).on_hover_text(if selected_loaded {"This exact model is already loaded."} else {"Load this exact saved profile through the shared controller."}).clicked() {self.confirm=Some(self.selected.clone());}
            if button(ui,box_at(right-253.,actions_y,96.,38.),"Unload",Icon::Stop,false,online && loaded && !active && !self.busy && !transitioning).on_hover_text("Free the loaded model while keeping the controller running.").clicked() {self.action(None,ctx);}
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
                else {mono(&p,pos2(right-285.,status.top()+17.),"192.168.0.13:8082",11.,MUTED);if button(ui,box_at(right-123.,status.top()+7.,111.,34.),"Copy URL",Icon::Copy,false,true).clicked() {ui.output_mut(|o|o.copied_text="http://192.168.0.13:8082".into());}}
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
    fn library(&mut self, ui:&mut egui::Ui, rect:Rect, loaded:bool) {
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
                ui.painter().text(pos2(r.right()-11.,r.center().y),Align2::RIGHT_CENTER,if loaded && self.snap.status["loaded_model"].as_str()==Some(m.id.as_str()) {"Loaded"} else if selected {"Selected"} else {"Available"},FontId::proportional(11.),if selected {BLUE} else {MUTED});
                response.widget_info(||egui::WidgetInfo::labeled(egui::WidgetType::SelectableLabel,true,&m.name));
                if response.double_clicked() {self.inspect=true;}
                if response.on_hover_text(format!("{}\nDouble-click to inspect settings",m.name)).on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {self.selected=m.id.clone();}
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
            egui::Window::new("Profile settings · read-only").open(&mut self.inspect).default_width(640.).show(ctx,|ui| {
                ui.label(&self.selected);ui.add_space(8.);ui.label(RichText::new(cfg["tradeoff"].as_str().unwrap_or("Existing configuration. No overrides are applied.")).color(MUTED));
                egui::ScrollArea::both().max_height(350.).show(ui,|ui| {ui.monospace(cfg["args"].as_array().map(|a|a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("\n")).unwrap_or("This profile is managed by LM Studio; no native command-line overrides.".into()));});
            });
        }
        if let Some(target)=self.confirm.clone() {
            if ctx.input_mut(|i|i.consume_key(egui::Modifiers::NONE,egui::Key::Escape)) {self.confirm=None;return;}
            let screen=ctx.screen_rect();let painter=ctx.layer_painter(egui::LayerId::new(egui::Order::Middle,egui::Id::new("load-backdrop")));painter.rect_filled(screen,0.,Color32::from_black_alpha(155));
            egui::Area::new(egui::Id::new("modal-input-blocker")).order(egui::Order::Middle).fixed_pos(screen.min).show(ctx,|ui|{ui.allocate_exact_size(screen.size(),Sense::click());});
            egui::Window::new("Load model profile").order(egui::Order::Foreground).collapsible(false).resizable(false).fixed_size([480.,220.]).anchor(Align2::CENTER_CENTER,[0.,0.]).show(ctx,|ui| {
                ui.add_space(9.);ui.label(RichText::new(self.snap.models.iter().find(|m|m.id==target).map(|m|m.title.as_str()).unwrap_or(&target)).size(21.));
                ui.add_space(8.);ui.label(RichText::new(&target).monospace().size(11.).color(MUTED));ui.add_space(12.);
                ui.label(if online {"Load this exact saved profile through the shared controller."} else {"Start the owned controller, then load this saved profile."});
                ui.label(RichText::new("Existing context, caches and memory guards remain in force. A model switch waits for safe retirement.").size(12.).color(MUTED));
                ui.add_space(18.);ui.horizontal(|ui| {if ui.button("Cancel").clicked() {self.confirm=None;}if ui.add_enabled(!active && !transitioning && !self.busy,egui::Button::new(if online {"Load model"} else {"Start & load"}).fill(ACCENT)).clicked() {self.confirm=None;self.action(Some(target.clone()),ctx);}});
            });
        }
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
        App {bench:benchmarks::State::default(),load_target:None,load_started:None,last_guard_failure:String::new(),guard_draft:Value::Null,guard_revision:String::new(),guard_dirty:false,preferences:json!({"start_llamacpp":false,"startup_model":""}),startup_pending:false,backend_updates:[Value::Null,Value::Null],backend_confirm:None,view:0,inspect:false,action_error:false,logo:brand::texture(ctx),
            snap:Snapshot {models,..Default::default()}, selected:"requested-id".into(),filter:String::new(),
            log_filter:String::new(),log_source:0,logs:String::new(),follow:true,paused:false,log_dirty:false,
            busy:false,message:String::new(),confirm:None,tx,rx,refresh_tx,refreshed:Instant::now(),
            last_log_read:Instant::now(),prefill:"—".into(),last_decode:"—".into() }
    }
    fn frame(ctx: &egui::Context, app: &mut App, size: egui::Vec2) -> egui::FullOutput {
        ctx.run(egui::RawInput {screen_rect:Some(Rect::from_min_size(pos2(0.,0.),size)),..Default::default()},|ctx| {
            app.render(ctx,false,false,false,false);app.dialogs(ctx,false,false,false);app.loading_overlay(ctx,false);app.benchmark_dialog(ctx);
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
        app.snap.status=json!({"loaded":true,"load_memory_guard":{"residency":{
            "state":"waiting_for_headroom","message":"Model stays loaded; new requests wait.",
            "effective_gpu_request_headroom_bytes":800000000},
            "allocation_policy":{"effective_mode":"mmap","explanation":"Read-only file-backed CPU weights."}}});
        let _=frame(&ctx,&mut app,vec2(1320.,860.));let output=frame(&ctx,&mut app,vec2(1320.,860.));
        assert!(!text_rects(&output,"Residency feedback: waiting_for_headroom").is_empty());
        assert!(!text_rects(&output,"Model stays loaded; new requests wait.").is_empty());
        assert!(!text_rects(&output,"Effective weight loading: mmap").is_empty());
        assert!(!text_rects(&output,"Live request GPU target: 800.000 MB · load-admission reserve unchanged").is_empty());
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
}
