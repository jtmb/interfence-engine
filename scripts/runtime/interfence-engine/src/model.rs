use super::*;

#[derive(Clone, Default)]
pub(super) struct Model {
    pub id: String, pub name: String, pub title: String, pub engine: String,
    pub quant: String, pub context: String, pub cache: String, pub mtp: String,
    pub vision: String, pub cfg: Value,
}
pub(super) fn arg(cfg: &Value, flags: &[&str]) -> String {
    cfg["args"].as_array().and_then(|a| a.windows(2).find(|w| flags.contains(&w[0].as_str().unwrap_or(""))).and_then(|w| w[1].as_str())).unwrap_or("—").into()
}
impl Model {
    fn new(id: &str, name: &str, cfg: Value) -> Self {
        let engine = cfg["engine"].as_str().unwrap_or(if cfg.is_null() {"Unavailable"} else {"Strata"}).to_string();
        let weights = arg(&cfg, &["-m", "--model", "--native"]);
        let quant_re=regex::Regex::new(r"(?i)(?:UD-)?(?:IQ[1-6]_[A-Z0-9]+|Q[2-8]_[A-Z0-9_]+)").unwrap();
        let quant=quant_re.find(&weights).or_else(||quant_re.find(name)).map(|m|m.as_str().trim_end_matches('.').to_uppercase()).unwrap_or("—".into());
        let context=cfg["max_context"].as_u64().map(|v|v.to_string()).unwrap_or_else(||arg(&cfg,&["--ctx-size","--max-context"]));
        let k=arg(&cfg,&["--cache-type-k","--kv"]); let v=arg(&cfg,&["--cache-type-v","--kv"]);
        let cache=if k=="—" && v=="—" {"—".into()} else {format!("{} / {}", k.to_uppercase(),v.to_uppercase())};
        let mut mtp=arg(&cfg,&["--spec-draft-n-max","--spec"]);
        if mtp=="—" { let value=arg(&cfg,&["--mtp"]); if value.parse::<u32>().is_ok() {mtp=value;} }
        let projector=arg(&cfg,&["--mmproj"]);
        let vision=if projector!="—" {
            let device=if cfg["args"].as_array().is_some_and(|a|a.iter().any(|v|v.as_str()==Some("--no-mmproj-offload"))) {"CPU"} else {"GPU"};
            let precision=if projector.to_uppercase().contains("BF16") {" · BF16"} else {""};
            format!("{device}{precision}")
        } else {"—".into()};
        let title=cfg["display_name"].as_str().unwrap_or_else(||name.split(" — ").next().unwrap_or(name)).to_string();
        Self {id:id.into(),name:name.into(),title,engine,quant,context,cache,mtp,vision,cfg}
    }
}
fn official_shell(id: &str, context: u64) -> Model {
    Model {
        id: format!("official:{id}"),
        name: id.to_string(),
        title: id.to_string(),
        engine: "Strata engine".into(),
        quant: "—".into(),
        context: if context > 0 { context.to_string() } else { "—".into() },
        cache: "—".into(),
        mtp: "auto".into(),
        vision: "—".into(),
        cfg: Value::Null,
    }
}
/// A model served by the official Strata engine on 8083. It has no controller
/// profile, so it carries only what the engine reports about itself.
pub(super) fn official_model(id: &str, context: u64) -> Model {
    let mut model = official_shell(id, context);
    model.cfg = json!({"engine": "strata-official", "official": true, "model": id, "live": true});
    model
}
/// An installed official-engine configuration discovered while 8083 is stopped
/// (or not serving this model). `startable` records whether the existing
/// launcher actually references this configuration.
pub(super) fn installed_official_model(entry: &Value) -> Model {
    let id = entry["model"].as_str().unwrap_or_default();
    let context = entry["context"].as_u64().unwrap_or(0);
    let mut model = official_shell(id, context);
    model.cfg = json!({
        "engine": "strata-official",
        "official": true,
        "model": id,
        "installed": true,
        "startable": entry["startable"].clone(),
        "launcher": entry["launcher"].clone(),
        "config": entry["config"].clone(),
        "unavailable": entry["unavailable"].clone(),
    });
    model
}
pub(super) fn engine_log(status: &Value, models: &[Model]) -> Option<PathBuf> {
    let id=status["model"].as_str()?;
    let model=models.iter().find(|m|m.id==id)?;
    if model.engine=="lmstudio" || model.cfg.is_null() { return None; }
    let owned=|value:&str| {
        let p=PathBuf::from(value);
        (p.starts_with(Path::new(ROOT)) && !p.components().any(|c|matches!(c,std::path::Component::ParentDir))).then_some(p)
    };
    if let Some(p)=status.pointer("/load_memory_guard/report").and_then(Value::as_str).and_then(owned) {
        return p.parent().map(|p|p.join("stderr.log"));
    }
    if let Some(p)=model.cfg["log"].as_str().and_then(owned) { return Some(p); }
    if model.engine=="llamacpp" && model.cfg["qwen_guard"].is_null() {
        return Some(Path::new(ROOT).join("runtime/llama9b.stderr.log"));
    }
    None
}
pub(super) fn local_models() -> Vec<Model> {
    let catalog: Value=fs::read_to_string(Path::new(ROOT).join("models.json")).ok().and_then(|s|serde_json::from_str(&s).ok()).unwrap_or(Value::Null);
    let mut models=Vec::new();
    let library=PathBuf::from(catalog["model_library_root"].as_str().unwrap_or(r"F:\Strata-data\models"));
    if let Some(entries)=catalog["models"].as_object() {
        for (id,entry) in entries {
            let cfg=entry["profile"].as_str().map(PathBuf::from)
                .filter(|p|p.starts_with(Path::new(ROOT)) && !p.components().any(|c|matches!(c,std::path::Component::ParentDir)))
                .and_then(|p|fs::read_to_string(p).ok()).and_then(|s|serde_json::from_str(&s).ok()).unwrap_or(Value::Null);
            if !id.to_lowercase().starts_with("lmstudio:") && profile_in_library(&cfg,&library) {
                models.push(Model::new(id,entry["name"].as_str().unwrap_or(id),cfg));
            }
        }
    }
    models.sort_by_key(|m|(m.title.to_lowercase(),m.id.clone()));
    models
}
fn profile_in_library(cfg:&Value,library:&Path)->bool {
    if cfg.is_null() || !["strata","llamacpp"].contains(&cfg["engine"].as_str().unwrap_or("strata").to_lowercase().as_str()) {return false;}
    let Some(args)=cfg["args"].as_array() else {return false;};
    let paths:Vec<_>=args.windows(2).filter(|pair|["-m","--model","--native"].contains(&pair[0].as_str().unwrap_or(""))).filter_map(|pair|pair[1].as_str()).collect();
    if paths.len()!=1 {return false;}
    let (Ok(root),Ok(model))=(library.canonicalize(),Path::new(paths[0]).canonicalize()) else {return false;};
    model.is_file() && model.starts_with(root)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn model_titles_follow_metadata_not_model_identity() {
        let model=Model::new("cybertiel-not-special","User supplied name — F16",json!({"engine":"llamacpp"}));
        assert_eq!(model.title,"User supplied name");
        let model=Model::new("unseen-future-model","Fallback",json!({"display_name":"Configured label"}));
        assert_eq!(model.title,"Configured label");
    }
    #[test] fn library_excludes_lmstudio_external_missing_and_prefix_lookalikes() {
        let root=std::env::temp_dir().join(format!("interfence-library-{}",std::process::id()));
        fs::create_dir(&root).unwrap();let library=root.join("models");let other=root.join("models-other");
        fs::create_dir(&library).unwrap();fs::create_dir(&other).unwrap();
        let good=library.join("same-format.gguf");let bad=other.join("same-format.gguf");
        fs::write(&good,b"GGUF").unwrap();fs::write(&bad,b"GGUF").unwrap();
        assert!(profile_in_library(&json!({"engine":"llamacpp","args":["-m",good]}),&library));
        assert!(!profile_in_library(&json!({"engine":"lmstudio","args":["-m",good]}),&library));
        assert!(!profile_in_library(&json!({"engine":"llamacpp","args":["-m",bad]}),&library));
        assert!(!profile_in_library(&json!({"engine":"llamacpp","args":["-m",library.join("missing.gguf")]}),&library));
        fs::remove_file(good).unwrap();fs::remove_file(bad).unwrap();fs::remove_dir(library).unwrap();fs::remove_dir(other).unwrap();fs::remove_dir(root).unwrap();
    }
    #[test] fn integrated_mtp_and_profile_metadata() {
        let m=Model::new("cybertiel-test","CyberTiel",json!({"engine":"llamacpp","max_context":131072,"args":["-m","Cyber-Tiel-MTP-UD-Q4_K_XL.gguf","--spec-draft-n-max","3","--cache-type-k","q8_0","--cache-type-v","q8_0","--mmproj","mmproj-BF16.gguf"]}));
        assert_eq!(m.mtp,"3"); assert_eq!(m.quant,"UD-Q4_K_XL"); assert_eq!(m.context,"131072"); assert_eq!(m.cache,"Q8_0 / Q8_0"); assert_eq!(m.vision,"GPU · BF16");
    }
    #[test] fn absent_metadata_is_not_fabricated() {
        let m=Model::new("lmstudio:test","Test",json!({"engine":"lmstudio","max_context":51152}));
        assert_eq!(m.quant,"—"); assert_eq!(m.mtp,"—"); assert_eq!(m.context,"51152");
        assert_eq!(arg(&json!({"args":["--mtp","F:\\mtp\\head"]}),&["--spec"]),"—");
        assert_eq!(Model::new("broken","Unavailable",Value::Null).engine,"Unavailable");
        assert_eq!(Model::new("vision","Vision",json!({"args":["--mmproj","projector.gguf"]})).vision,"GPU");
    }
    #[test] fn log_routing_tracks_the_backend_not_a_previous_model() {
        let lm=Model::new("lmstudio:test","Test",json!({"engine":"lmstudio"}));
        let status=json!({"model":"lmstudio:test","load_memory_guard":{"report":format!(r"{}\runtime\old\result.json",ROOT)}});
        assert!(engine_log(&status,&[lm]).is_none());
        let coder=Model::new("coder","Coder",json!({"log":format!(r"{}\runtime\coder.log",ROOT)}));
        assert_eq!(engine_log(&json!({"model":"coder"}),&[coder]),Some(Path::new(ROOT).join("runtime/coder.log")));
    }
}
