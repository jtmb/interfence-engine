//! Native editor for the controller's declared, typed model-profile settings.
//!
//! The controller owns every write. This module only builds the exact requests
//! for its authenticated API, keeps one document pinned to the model it was
//! read for, and refuses to guess a control type: a setting is editable only
//! when the backend declares it and this app knows its finite typed control.
//! Saving never starts, loads or unloads an engine; the controller applies an
//! accepted revision on the next load.

use super::*;
use std::collections::BTreeMap;

const RED: Color32 = Color32::from_rgb(228, 174, 180);
const AMBER: Color32 = Color32::from_rgb(224, 186, 128);
const GREEN: Color32 = Color32::from_rgb(146, 208, 168);
const DIGEST_LEN: usize = 64;

fn is_digest(value: &str) -> bool {
    value.len() == DIGEST_LEN
        && value.bytes().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'))
}

fn digest_field(value: &Value, name: &str) -> Result<String, String> {
    value[name]
        .as_str()
        .filter(|digest| is_digest(digest))
        .map(str::to_string)
        .ok_or_else(|| format!("{name} is not a lowercase SHA-256 digest"))
}

fn finite_number(value: &Value) -> Option<f64> {
    value.as_f64().filter(|number| number.is_finite())
}

/// RFC 3986 query-value encoding. The model id is data, never part of a path:
/// `:` `+` `/` and non-ASCII bytes all become `%XX`, and spaces become `%20`
/// (never `+`, which some parsers read as a space).
pub(super) fn percent_encode(value: &str) -> String {
    let mut encoded = String::with_capacity(value.len());
    for byte in value.bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => {
                encoded.push(byte as char)
            }
            _ => encoded.push_str(&format!("%{byte:02X}")),
        }
    }
    encoded
}

pub(super) fn fetch_route(model: &str) -> String {
    format!("/v1/profile-edits?model={}", percent_encode(model))
}

/// The exact save body accepted by `model_controller.py`. No extra fields.
/// An integer setting sends a JSON integer; it is never rounded to one.
pub(super) fn save_body(
    model: &str,
    setting: &str,
    value: EditValue,
    profile_sha256: &str,
    catalog_sha256: &str,
) -> Value {
    json!({
        "model": model,
        "profile_sha256": profile_sha256,
        "catalog_sha256": catalog_sha256,
        "setting": setting,
        "value": value.json(),
    })
}

/// The exact revert body accepted by `model_controller.py`. No extra fields.
pub(super) fn revert_body(
    model: &str,
    target: &str,
    profile_sha256: &str,
    catalog_sha256: &str,
) -> Value {
    json!({
        "model": model,
        "profile_sha256": profile_sha256,
        "catalog_sha256": catalog_sha256,
        "target": target,
    })
}

#[derive(Clone, Debug, PartialEq)]
pub(super) struct Setting {
    pub name: String,
    pub flag: String,
    pub minimum: f64,
    pub maximum: f64,
    /// The typed control this app implements for the declaration, or `None`
    /// when the backend's declaration cannot be safely edited here.
    pub kind: Option<SettingKind>,
}

impl Setting {
    fn parse(value: &Value) -> Result<Self, String> {
        let name = value["name"]
            .as_str()
            .map(str::trim)
            .filter(|name| !name.is_empty())
            .ok_or_else(|| "a declared setting has no name".to_string())?;
        let flag = value["flag"]
            .as_str()
            .map(str::trim)
            .filter(|flag| !flag.is_empty())
            .ok_or_else(|| format!("{name} has no command-line flag"))?;
        let minimum = finite_number(&value["minimum"])
            .ok_or_else(|| format!("{name} has no finite minimum"))?;
        let maximum = finite_number(&value["maximum"])
            .ok_or_else(|| format!("{name} has no finite maximum"))?;
        if minimum > maximum {
            return Err(format!("{name} has an inverted range"));
        }
        let declared = match value.get("kind") {
            Some(kind) => {
                let kind = kind
                    .as_str()
                    .ok_or_else(|| format!("{name} has a non-string kind"))?;
                Some(match kind {
                    "number" => SettingKind::Number,
                    "integer" => SettingKind::Integer,
                    other => return Err(format!("{name} declares an unsupported kind: {other}")),
                })
            }
            // Legacy documents declared no kind. Only temperature had a typed
            // control then, so only it is read as Number; every other name
            // stays unsupported until the controller declares its kind.
            None if name == "temperature" => Some(SettingKind::Number),
            None => None,
        };
        let implemented = setting_kind(name);
        if let (Some(implemented), Some(declared)) = (implemented, declared) {
            if implemented != declared {
                return Err(format!(
                    "{name} declares the {} kind but this app's control is {}",
                    declared.label(),
                    implemented.label()
                ));
            }
        }
        let kind = match (implemented, declared) {
            (Some(implemented), Some(_)) => Some(implemented),
            _ => None,
        };
        if kind == Some(SettingKind::Integer)
            && (minimum.fract() != 0.0 || maximum.fract() != 0.0)
        {
            return Err(format!(
                "{name} has fractional bounds for an exact integer setting"
            ));
        }
        Ok(Self {
            name: name.to_string(),
            flag: flag.to_string(),
            minimum,
            maximum,
            kind,
        })
    }
}

/// The finite control types this app actually implements. A backend setting
/// outside this list is shown as unsupported, never rendered as a free-form
/// argument. This is a capability branch, never a model-name branch.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum SettingKind {
    Number,
    Integer,
}

impl SettingKind {
    fn label(self) -> &'static str {
        match self {
            SettingKind::Number => "number",
            SettingKind::Integer => "integer",
        }
    }
}

pub(super) fn setting_kind(name: &str) -> Option<SettingKind> {
    match name {
        "temperature" | "top-p" | "repeat-penalty" => Some(SettingKind::Number),
        "top-k" => Some(SettingKind::Integer),
        _ => None,
    }
}

/// One validated edit value. Integer settings keep an exact integer so the
/// request body carries a JSON integer, never a rounded float.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum EditValue {
    Number(f64),
    Integer(i64),
}

impl EditValue {
    pub(super) fn format(self) -> String {
        match self {
            EditValue::Number(number) => format_number(number),
            EditValue::Integer(integer) => integer.to_string(),
        }
    }

    /// The exact JSON value sent to the controller.
    fn json(self) -> Value {
        match self {
            EditValue::Number(number) => json!(number),
            EditValue::Integer(integer) => json!(integer),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub(super) struct Document {
    pub model: String,
    pub editable: bool,
    pub reason: Option<String>,
    pub capability_version: Option<u64>,
    pub settings: Vec<Setting>,
    pub profile_sha256: String,
    pub base_profile_sha256: String,
    pub catalog_sha256: String,
    pub history: Vec<String>,
    pub values: BTreeMap<String, EditValue>,
    pub resident: bool,
    pub applies: String,
}

fn history_field(value: &Value) -> Result<Vec<String>, String> {
    let entries = value["history"]
        .as_array()
        .ok_or_else(|| "history is not a list".to_string())?;
    let mut history = Vec::with_capacity(entries.len());
    for entry in entries {
        let digest = entry
            .as_str()
            .filter(|digest| is_digest(digest))
            .ok_or_else(|| "history contains a non-digest".to_string())?;
        if history.iter().any(|existing| existing == digest) {
            return Err("history contains a duplicate revision".to_string());
        }
        history.push(digest.to_string());
    }
    Ok(history)
}

impl Document {
    pub(super) fn parse(value: &Value, requested: &str) -> Result<Self, String> {
        let model = value["model"]
            .as_str()
            .filter(|model| *model == requested)
            .ok_or_else(|| "it names a different model".to_string())?;
        let editable = value["editable"]
            .as_bool()
            .ok_or_else(|| "editable is not a boolean".to_string())?;
        let profile_sha256 = digest_field(value, "profile_sha256")?;
        let base_profile_sha256 = digest_field(value, "base_profile_sha256")?;
        let catalog_sha256 = digest_field(value, "catalog_sha256")?;
        let resident = value["resident"]
            .as_bool()
            .ok_or_else(|| "resident is not a boolean".to_string())?;
        let applies = value["applies"]
            .as_str()
            .map(str::trim)
            .filter(|applies| !applies.is_empty())
            .ok_or_else(|| "applies is missing".to_string())?
            .to_string();
        let history = history_field(value)?;
        if !history.is_empty() && !history.contains(&profile_sha256) {
            return Err("history does not contain the active revision".to_string());
        }

        let mut settings = Vec::new();
        let mut values = BTreeMap::new();
        let mut reason = None;
        let mut capability_version = None;
        if editable {
            let capability = &value["capability"];
            let version = capability["version"]
                .as_u64()
                .ok_or_else(|| "capability version is missing".to_string())?;
            if version != 1 {
                return Err(format!("capability version {version} is not supported"));
            }
            capability_version = Some(version);
            let declared = capability["settings"]
                .as_array()
                .ok_or_else(|| "capability settings are missing".to_string())?;
            for entry in declared {
                let setting = Setting::parse(entry)?;
                if settings
                    .iter()
                    .any(|existing: &Setting| existing.name == setting.name)
                {
                    return Err(format!("{} is declared twice", setting.name));
                }
                settings.push(setting);
            }
            let reported = value["values"]
                .as_object()
                .ok_or_else(|| "values are missing".to_string())?;
            if reported.len() != settings.len() {
                return Err("values do not match the declared settings".to_string());
            }
            for setting in &settings {
                let current = reported
                    .get(&setting.name)
                    .ok_or_else(|| format!("{} has no current value", setting.name))?;
                let value = match setting.kind {
                    // An exact integer is required: a fractional or
                    // float-encoded value is refused, never rounded.
                    Some(SettingKind::Integer) => {
                        let integer = current.as_i64().ok_or_else(|| {
                            format!("{} has no exact integer current value", setting.name)
                        })?;
                        if integer < setting.minimum as i64
                            || integer > setting.maximum as i64
                        {
                            return Err(format!(
                                "{} is outside its declared range",
                                setting.name
                            ));
                        }
                        EditValue::Integer(integer)
                    }
                    _ => {
                        let number = finite_number(current).ok_or_else(|| {
                            format!("{} has no finite current value", setting.name)
                        })?;
                        if number < setting.minimum || number > setting.maximum {
                            return Err(format!(
                                "{} is outside its declared range",
                                setting.name
                            ));
                        }
                        EditValue::Number(number)
                    }
                };
                values.insert(setting.name.clone(), value);
            }
        } else {
            reason = Some(
                value["reason"]
                    .as_str()
                    .map(str::trim)
                    .filter(|reason| !reason.is_empty())
                    .unwrap_or("The controller did not explain why this profile is read-only.")
                    .to_string(),
            );
            if value["values"]
                .as_object()
                .is_some_and(|reported| !reported.is_empty())
            {
                return Err("a read-only document declares editable values".to_string());
            }
        }

        Ok(Self {
            model: model.to_string(),
            editable,
            reason,
            capability_version,
            settings,
            profile_sha256,
            base_profile_sha256,
            catalog_sha256,
            history,
            values,
            resident,
            applies,
        })
    }
}

#[derive(Clone, Debug, PartialEq)]
pub(super) enum Operation {
    Fetch,
    Save { setting: String, value: EditValue },
    Revert { target: String },
}

/// One in-flight write together with the exact pins it was authorized
/// against: the active revision the request named and the inspected base pin.
#[derive(Clone, Debug, PartialEq)]
pub(super) struct Pending {
    operation: Operation,
    profile_sha256: String,
    base_profile_sha256: String,
}

/// The exact documented `ProfileEditor._result` receipt
/// (`editable_model_profiles.py:495-505`). Every field is required and typed.
/// The pending action supplies the expected model, setting, previous revision
/// and base pin. The catalog digest is not part of this receipt and is never
/// inferred from it.
#[derive(Clone, Debug, PartialEq)]
struct Receipt {
    current: String,
    history: Vec<String>,
}

const RECEIPT_FIELDS: [&str; 8] = [
    "model",
    "editable",
    "current",
    "previous",
    "base_profile_sha256",
    "history",
    "setting",
    "applies",
];

impl Receipt {
    fn parse(value: &Value, model: &str, pending: &Pending) -> Result<Self, String> {
        let fields = value
            .as_object()
            .ok_or_else(|| "receipt is not an object".to_string())?;
        if fields.len() != RECEIPT_FIELDS.len()
            || RECEIPT_FIELDS
                .iter()
                .any(|field| !fields.contains_key(*field))
        {
            return Err("receipt fields are not exactly the documented set".to_string());
        }
        if value["model"].as_str() != Some(model) {
            return Err("receipt names a different model".to_string());
        }
        if value["editable"].as_bool() != Some(true) {
            return Err("receipt does not confirm an editable profile".to_string());
        }
        let current = digest_field(value, "current")?;
        let previous = digest_field(value, "previous")?;
        let base = digest_field(value, "base_profile_sha256")?;
        let history = history_field(value)?;
        if value["applies"]
            .as_str()
            .map(str::trim)
            .filter(|text| !text.is_empty())
            .is_none()
        {
            return Err("receipt has no explicit applies scope".to_string());
        }
        if previous != pending.profile_sha256 {
            return Err(
                "receipt previous revision is not the requested active revision".to_string(),
            );
        }
        if base != pending.base_profile_sha256 {
            return Err("receipt base revision is not the inspected original".to_string());
        }
        if current == previous {
            return Err("receipt current revision did not change".to_string());
        }
        if !history.contains(&current) || !history.contains(&previous) {
            return Err("receipt history does not contain the verified revisions".to_string());
        }
        match &pending.operation {
            Operation::Save { setting, .. } => {
                if value["setting"].as_str() != Some(setting.as_str()) {
                    return Err("receipt setting is not the requested setting".to_string());
                }
            }
            Operation::Revert { target } => {
                if !value["setting"].is_null() {
                    return Err(
                        "receipt setting is not the backend's actual revert value".to_string()
                    );
                }
                if &current != target {
                    return Err(
                        "receipt current revision is not the requested revert target".to_string()
                    );
                }
            }
            Operation::Fetch => return Err("receipt belongs to no write".to_string()),
        }
        Ok(Self { current, history })
    }
}

#[derive(Clone, Debug)]
pub(super) struct Response {
    pub generation: u64,
    pub model: String,
    pub operation: Operation,
    pub result: Result<Value, String>,
}

#[derive(Clone, Debug)]
pub(super) struct Request {
    pub method: &'static str,
    pub route: String,
    pub body: Option<Value>,
    pub generation: u64,
    pub model: String,
    pub operation: Operation,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct Notice {
    pub ok: bool,
    pub text: String,
}

#[derive(Default)]
pub(super) struct State {
    pub open: bool,
    model: String,
    generation: u64,
    loading: bool,
    document: Option<Document>,
    error: Option<String>,
    draft: BTreeMap<String, String>,
    pending: Option<Pending>,
    history_target: Option<String>,
    confirm_revert: Option<String>,
    notice: Option<Notice>,
    values_stale: bool,
    pins_stale: bool,
}

pub(super) fn format_number(value: f64) -> String {
    if !value.is_finite() {
        return "Unavailable".to_string();
    }
    let text = value.to_string();
    if text == "-0" {
        "0".to_string()
    } else {
        text
    }
}

pub(super) fn parse_draft(setting: &Setting, text: &str) -> Result<EditValue, String> {
    match setting.kind {
        // Exact integer syntax only: a fractional or exponent form is
        // refused, never rounded to the nearest whole number.
        Some(SettingKind::Integer) => {
            let value = text
                .trim()
                .parse::<i64>()
                .map_err(|_| format!("Enter a whole number for {}.", setting.name))?;
            if value < setting.minimum as i64 || value > setting.maximum as i64 {
                return Err(format!(
                    "{} must be between {} and {}.",
                    setting.name,
                    format_number(setting.minimum),
                    format_number(setting.maximum)
                ));
            }
            Ok(EditValue::Integer(value))
        }
        Some(SettingKind::Number) => {
            let value = text
                .trim()
                .parse::<f64>()
                .map_err(|_| format!("Enter a number for {}.", setting.name))?;
            if !value.is_finite() {
                return Err(format!("{} must be a finite number.", setting.name));
            }
            if value < setting.minimum || value > setting.maximum {
                return Err(format!(
                    "{} must be between {} and {}.",
                    setting.name,
                    format_number(setting.minimum),
                    format_number(setting.maximum)
                ));
            }
            Ok(EditValue::Number(value))
        }
        None => Err(format!("{} has no typed control.", setting.name)),
    }
}

fn short_digest(digest: &str) -> String {
    let mut characters = digest.chars();
    let prefix: String = characters.by_ref().take(12).collect();
    if characters.next().is_some() {
        format!("{prefix}…")
    } else {
        prefix
    }
}

/// Everything that must be true before a write can be confirmed. It never
/// starts or loads anything; a resident or busy controller is refused, not
/// changed.
pub(super) fn write_gate(
    document: &Document,
    online: bool,
    active: bool,
    transitioning: bool,
) -> Result<(), String> {
    if !document.editable {
        return Err(document
            .reason
            .clone()
            .unwrap_or_else(|| "This profile is read-only.".to_string()));
    }
    if !online {
        return Err("The shared controller is offline; no edit can be confirmed.".to_string());
    }
    if document.resident {
        return Err("This model is resident. Unload it in the controller panel first; a resident process is never modified.".to_string());
    }
    if transitioning {
        return Err("The controller is transitioning. Wait for it to become idle.".to_string());
    }
    if active {
        return Err("The controller has in-flight work. Wait for it to become idle.".to_string());
    }
    Ok(())
}

impl State {
    pub(super) fn begin(&mut self, model: &str) {
        let generation = self.generation.wrapping_add(1);
        *self = Self::default();
        self.open = true;
        self.model = model.to_string();
        self.generation = generation;
    }

    /// A new selection invalidates every in-flight response. The generation is
    /// monotonic across resets so an old response for the same model cannot be
    /// accepted after a close/reopen or an A → B → A change.
    pub(super) fn bind_selection(&mut self, selection: &str) {
        if self.model == selection {
            return;
        }
        let generation = self.generation.wrapping_add(1);
        let open = self.open;
        *self = Self::default();
        self.open = open;
        self.model = selection.to_string();
        self.generation = generation;
        if open {
            self.error = Some(
                "The selection changed. Choose Refresh profile to read this model's editable settings."
                    .to_string(),
            );
        }
    }

    pub(super) fn begin_fetch(&mut self) -> Option<Request> {
        if self.model.is_empty() || self.loading || self.pending.is_some() {
            return None;
        }
        self.generation = self.generation.wrapping_add(1);
        self.loading = true;
        self.error = None;
        self.notice = None;
        Some(Request {
            method: "GET",
            route: fetch_route(&self.model),
            body: None,
            generation: self.generation,
            model: self.model.clone(),
            operation: Operation::Fetch,
        })
    }

    pub(super) fn begin_save(&mut self, setting_name: &str) -> Option<Request> {
        if self.loading || self.pending.is_some() || self.values_stale || self.pins_stale {
            return None;
        }
        let document = self.document.as_ref()?;
        let setting = document
            .settings
            .iter()
            .find(|setting| setting.name == setting_name)?;
        let value = parse_draft(setting, self.draft.get(setting_name)?).ok()?;
        if document.values.get(setting_name) == Some(&value) {
            return None;
        }
        let model = self.model.clone();
        let profile_sha256 = document.profile_sha256.clone();
        let catalog_sha256 = document.catalog_sha256.clone();
        self.generation = self.generation.wrapping_add(1);
        let operation = Operation::Save {
            setting: setting_name.to_string(),
            value,
        };
        self.pending = Some(Pending {
            operation: operation.clone(),
            profile_sha256: profile_sha256.clone(),
            base_profile_sha256: document.base_profile_sha256.clone(),
        });
        self.error = None;
        self.notice = None;
        self.confirm_revert = None;
        Some(Request {
            method: "POST",
            route: "/v1/profile-edits/save".to_string(),
            body: Some(save_body(
                &model,
                setting_name,
                value,
                &profile_sha256,
                &catalog_sha256,
            )),
            generation: self.generation,
            model,
            operation,
        })
    }

    /// First half of revert: authorize one exact revision from this model's
    /// controller-owned history and require a second, explicit confirmation.
    pub(super) fn confirm_revert(&mut self, target: &str) -> bool {
        if self.loading || self.pending.is_some() || self.values_stale || self.pins_stale {
            return false;
        }
        let Some(document) = &self.document else {
            return false;
        };
        if target == document.profile_sha256 || !document.history.iter().any(|entry| entry == target)
        {
            return false;
        }
        self.confirm_revert = Some(target.to_string());
        true
    }

    /// Second half of revert: build the exact request only for the revision
    /// that was just confirmed.
    pub(super) fn begin_revert(&mut self) -> Option<Request> {
        if self.loading || self.pending.is_some() || self.values_stale || self.pins_stale {
            return None;
        }
        let target = self.confirm_revert.clone()?;
        let document = self.document.as_ref()?;
        if target == document.profile_sha256 || !document.history.contains(&target) {
            return None;
        }
        let model = self.model.clone();
        let profile_sha256 = document.profile_sha256.clone();
        let catalog_sha256 = document.catalog_sha256.clone();
        self.generation = self.generation.wrapping_add(1);
        let operation = Operation::Revert {
            target: target.clone(),
        };
        self.pending = Some(Pending {
            operation: operation.clone(),
            profile_sha256: profile_sha256.clone(),
            base_profile_sha256: document.base_profile_sha256.clone(),
        });
        self.confirm_revert = None;
        self.error = None;
        self.notice = None;
        Some(Request {
            method: "POST",
            route: "/v1/profile-edits/revert".to_string(),
            body: Some(revert_body(
                &model,
                &target,
                &profile_sha256,
                &catalog_sha256,
            )),
            generation: self.generation,
            model,
            operation,
        })
    }

    pub(super) fn accepts_edits(&self) -> bool {
        self.pending.is_none() && !self.loading
    }

    /// Adopt a freshly read document. A draft that the owner changed is kept
    /// when it differs from the exact controller value; unchanged drafts are
    /// normalized so the field always shows the server's own representation.
    fn adopt_document(&mut self, document: Document) {
        let drafts = std::mem::take(&mut self.draft);
        self.draft = document
            .settings
            .iter()
            .map(|setting| {
                (
                    setting.name.clone(),
                    document.values[&setting.name].format(),
                )
            })
            .collect();
        for (name, text) in drafts {
            if document
                .values
                .get(&name)
                .map(|value| value.format())
                .as_deref()
                != Some(text.as_str())
            {
                self.draft.insert(name, text);
            }
        }
        self.document = Some(document);
        self.error = None;
        self.values_stale = false;
        self.pins_stale = false;
        self.history_target = None;
        self.confirm_revert = None;
    }

    /// Accept only the response to the current request for the current model.
    /// A stale response changes nothing; a failed write keeps the document and
    /// every draft exactly as they were.
    pub(super) fn accept(&mut self, response: Response, selection: &str) -> bool {
        if response.generation != self.generation
            || response.model != self.model
            || response.model != selection
        {
            return false;
        }
        if self
            .pending
            .as_ref()
            .is_some_and(|pending| pending.operation != response.operation)
        {
            return false;
        }
        let is_current = match &response.operation {
            Operation::Fetch => self.pending.is_none() && self.loading,
            operation => self
                .pending
                .as_ref()
                .is_some_and(|pending| &pending.operation == operation),
        };
        if !is_current {
            return false;
        }
        match response.operation {
            Operation::Fetch => {
                self.loading = false;
                match response.result {
                    Ok(value) => match Document::parse(&value, &self.model) {
                        Ok(document) => self.adopt_document(document),
                        Err(error) => {
                            self.error = Some(format!(
                                "The controller returned an incomplete profile document: {error}"
                            ));
                            if self.document.is_some() {
                                self.pins_stale = true;
                            } else {
                                self.draft.clear();
                            }
                        }
                    },
                    Err(error) => {
                        self.error = Some(error);
                        if self.document.is_some() {
                            self.pins_stale = true;
                        } else {
                            self.draft.clear();
                        }
                    }
                }
                true
            }
            Operation::Save { .. } => {
                self.finish_write(response.result);
                true
            }
            Operation::Revert { .. } => {
                self.finish_write(response.result);
                true
            }
        }
    }

    fn finish_write(&mut self, result: Result<Value, String>) {
        let Some(pending) = self.pending.take() else {
            return;
        };
        match result {
            Ok(value) => self.accept_write(value, pending),
            Err(error) => self.error = Some(error),
        }
    }

    fn invalidate_write_authority(&mut self, detail: String) {
        self.pins_stale = true;
        self.error = Some(format!(
            "The controller confirmed a write but its result could not be verified: {detail}. Choose Refresh profile before saving or reverting again; no write is retried automatically."
        ));
    }

    fn accept_write(&mut self, value: Value, pending: Pending) {
        // A no-op save answers with the full document instead of a receipt.
        if value.get("catalog_sha256").is_some() {
            let Operation::Save {
                setting,
                value: requested,
            } = &pending.operation
            else {
                self.invalidate_write_authority("a revert returned a profile document".to_string());
                return;
            };
            match Document::parse(&value, &self.model) {
                Ok(document) => {
                    if document.profile_sha256 != pending.profile_sha256
                        || document.base_profile_sha256 != pending.base_profile_sha256
                        || document.values.get(setting) != Some(requested)
                    {
                        self.invalidate_write_authority(
                            "the returned document does not match the pending save".to_string(),
                        );
                        return;
                    }
                    self.adopt_document(document);
                    self.notice = Some(Notice {
                        ok: true,
                        text: format!("{setting} was already at that value. Nothing changed."),
                    });
                }
                Err(error) => self.invalidate_write_authority(format!(
                    "the returned profile document is incomplete: {error}"
                )),
            }
            return;
        }
        match Receipt::parse(&value, &self.model, &pending) {
            Ok(receipt) => {
                let Some(document) = self.document.as_mut() else {
                    self.invalidate_write_authority("no inspected document is loaded".to_string());
                    return;
                };
                document.profile_sha256 = receipt.current.clone();
                document.history = receipt.history.clone();
                match &pending.operation {
                    Operation::Save {
                        setting,
                        value: number,
                    } => {
                        document.values.insert(setting.clone(), *number);
                        // An edit made while the write was pending is newer
                        // than the receipt; the receipt never overwrites it.
                        let server = number.format();
                        if self
                            .draft
                            .get(setting)
                            .map_or(true, |text| text == &server)
                        {
                            self.draft.insert(setting.clone(), server);
                        }
                        self.notice = Some(Notice {
                            ok: true,
                            text: format!(
                                "{setting} saved. It applies on the next load; the resident model was not modified."
                            ),
                        });
                    }
                    Operation::Revert { target } => {
                        self.values_stale = true;
                        self.draft.clear();
                        self.history_target = None;
                        self.notice = Some(Notice {
                            ok: true,
                            text: format!(
                                "Revision {target} is active. Refresh profile to read its exact values."
                            ),
                        });
                    }
                    // Receipt::parse refuses a Fetch operation.
                    Operation::Fetch => {}
                }
            }
            Err(error) => self.invalidate_write_authority(error),
        }
    }

    #[cfg(test)]
    pub(super) fn synthetic(model: &str, document: Value) -> Self {
        let mut state = Self::default();
        state.open = true;
        state.model = model.to_string();
        state.loading = true;
        state.accept(
            Response {
                generation: 0,
                model: model.to_string(),
                operation: Operation::Fetch,
                result: Ok(document),
            },
            model,
        );
        state
    }

    #[cfg(test)]
    pub(super) fn synthetic_error(model: &str, error: &str) -> Self {
        let mut state = Self::default();
        state.open = true;
        state.model = model.to_string();
        state.error = Some(error.to_string());
        state
    }
}

impl App {
    /// Open the editor for the selected model. Official-engine configurations
    /// are owned by that engine and are never offered here.
    pub(super) fn profile_editor_open(&mut self, ctx: &egui::Context) {
        if official::is_official(&self.selected) {
            return;
        }
        self.profile.begin(&self.selected);
        if let Some(request) = self.profile.begin_fetch() {
            self.dispatch_profile(ctx, request);
        }
    }

    fn dispatch_profile(&mut self, ctx: &egui::Context, request: Request) {
        let tx = self.tx.clone();
        let repaint = ctx.clone();
        let Request {
            method,
            route,
            body,
            generation,
            model,
            operation,
        } = request;
        thread::spawn(move || {
            let result = api(method, &route, body).map_err(String::from);
            let _ = tx.send(Event::Profile(Response {
                generation,
                model,
                operation,
                result,
            }));
            repaint.request_repaint();
        });
    }

    pub(super) fn profile_editor_window(
        &mut self,
        ctx: &egui::Context,
        online: bool,
        active: bool,
        transitioning: bool,
    ) {
        if !self.profile.open {
            return;
        }
        let mut open = true;
        egui::Window::new("Edit load settings")
            .open(&mut open)
            .default_width(640.)
            .show(ctx, |ui| {
                self.profile_editor_contents(ui, ctx, online, active, transitioning);
            });
        self.profile.open = open;
    }

    fn profile_editor_contents(
        &mut self,
        ui: &mut egui::Ui,
        ctx: &egui::Context,
        online: bool,
        active: bool,
        transitioning: bool,
    ) {
        let selected = self.selected.clone();
        self.profile.bind_selection(&selected);
        ui.horizontal(|ui| {
            ui.label(RichText::new(&self.profile.model).monospace().strong());
            if self.profile.loading {
                ui.spinner();
            }
            let idle = self.profile.accepts_edits();
            if ui
                .add_enabled(idle, egui::Button::new("Refresh profile"))
                .on_hover_text("Re-read the controller's exact profile document. Nothing is saved.")
                .clicked()
            {
                if let Some(request) = self.profile.begin_fetch() {
                    self.dispatch_profile(ctx, request);
                }
            }
        });
        if official::is_official(&self.profile.model) {
            ui.label(
                RichText::new(
                    "The official engine owns this model's configuration; this editor never modifies it.",
                )
                .weak(),
            );
            return;
        }
        if !online {
            ui.colored_label(
                AMBER,
                "The shared controller is offline. Saved values may still be shown, but no edit can be read or confirmed until it is connected.",
            );
        }
        if let Some(error) = &self.profile.error {
            ui.colored_label(RED, error);
        }
        if let Some(notice) = &self.profile.notice {
            ui.colored_label(if notice.ok { GREEN } else { RED }, &notice.text);
        }
        if self.profile.loading {
            ui.label("Reading the controller's exact profile document…");
            return;
        }
        let Some(document) = self.profile.document.clone() else {
            ui.label(
                RichText::new(
                    "No exact profile document is loaded. Choose Refresh profile; nothing is guessed.",
                )
                .weak(),
            );
            return;
        };

        ui.separator();
        ui.horizontal_wrapped(|ui| {
            ui.monospace(format!(
                "Active revision {}",
                short_digest(&document.profile_sha256)
            ))
            .on_hover_text(&document.profile_sha256);
            ui.monospace(format!(
                "Catalog {}",
                short_digest(&document.catalog_sha256)
            ))
            .on_hover_text(&document.catalog_sha256);
        });
        ui.label(
            RichText::new(
                "The catalog profile is never rewritten. An accepted edit becomes a controller-owned revision.",
            )
            .weak(),
        );
        ui.label(RichText::new(&document.applies).color(ACCENT));
        if !document.editable {
            ui.colored_label(
                AMBER,
                document
                    .reason
                    .as_deref()
                    .unwrap_or("This profile is read-only."),
            );
            ui.label(
                RichText::new(
                    "The controller exposes no editable setting for this profile. Its saved values are unchanged.",
                )
                .weak(),
            );
            return;
        }
        let gate = write_gate(&document, online, active, transitioning);
        if let Err(reason) = &gate {
            ui.colored_label(AMBER, reason);
        }
        if self.profile.pins_stale {
            ui.colored_label(
                AMBER,
                "The last write's exact result was incomplete, so the active revision is unverified. Choose Refresh profile before saving or reverting again; no write is retried automatically.",
            );
            return;
        }
        if self.profile.values_stale {
            ui.colored_label(
                AMBER,
                "Refresh profile to read the exact values of the active revision before editing again.",
            );
            return;
        }

        let mut requested_save = None;
        let accepting = self.profile.accepts_edits();
        for setting in &document.settings {
            ui.push_id(("profile-setting", &setting.name), |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(RichText::new(&setting.name).strong());
                    ui.monospace(&setting.flag);
                    ui.label(
                        RichText::new(format!(
                            "Allowed {}–{}",
                            format_number(setting.minimum),
                            format_number(setting.maximum)
                        ))
                        .weak(),
                    );
                });
                match setting.kind {
                    Some(kind) => {
                        let current = document.values.get(&setting.name).copied();
                        let mut edited = self
                            .profile
                            .draft
                            .get(&setting.name)
                            .cloned()
                            .unwrap_or_default();
                        ui.horizontal_wrapped(|ui| {
                            if ui
                                .add_enabled(
                                    accepting,
                                    egui::TextEdit::singleline(&mut edited).desired_width(110.),
                                )
                                .on_hover_text(match kind {
                                    SettingKind::Number => {
                                        "A finite number inside the declared range."
                                    }
                                    SettingKind::Integer => {
                                        "A whole number inside the declared range; fractions are refused, never rounded."
                                    }
                                })
                                .changed()
                            {
                                self.profile.draft.insert(setting.name.clone(), edited.clone());
                            }
                            match parse_draft(setting, &edited) {
                                Err(message) => {
                                    ui.colored_label(RED, message);
                                    ui.add_enabled(false, egui::Button::new("Save"));
                                }
                                Ok(value) if Some(value) == current => {
                                    ui.add_enabled(false, egui::Button::new("Save"))
                                        .on_disabled_hover_text("No change.");
                                }
                                Ok(_) => {
                                    let enabled = gate.is_ok() && accepting;
                                    if ui
                                        .add_enabled(enabled, egui::Button::new("Save"))
                                        .on_hover_text(
                                            "Validate and publish this declared setting. It applies on the next load.",
                                        )
                                        .clicked()
                                    {
                                        requested_save = Some(setting.name.clone());
                                    }
                                }
                            }
                        });
                    }
                    None => {
                        ui.add_enabled(
                            false,
                            egui::Label::new(
                                "This app has no typed control for this setting yet; it is shown, never guessed.",
                            ),
                        );
                    }
                }
            });
            ui.add_space(4.);
        }
        if let Some(name) = requested_save {
            if let Some(request) = self.profile.begin_save(&name) {
                self.dispatch_profile(ctx, request);
            }
        }

        if document.history.is_empty() {
            return;
        }
        ui.separator();
        ui.strong("Previously active revisions");
        ui.label(
            RichText::new(
                "Only revisions this model's controller-owned history retains are selectable.",
            )
            .weak(),
        );
        if document.history.len() <= 1 {
            ui.label(RichText::new("No earlier revision is retained yet.").weak());
            return;
        }
        let history_id = ("profile-history", self.profile.model.clone());
        ui.add_enabled_ui(accepting, |ui| {
            egui::ComboBox::from_id_salt(history_id)
                .selected_text(
                    self.profile
                        .history_target
                        .as_deref()
                        .map(short_digest)
                        .unwrap_or_else(|| "Choose a revision".to_string()),
                )
                .show_ui(ui, |ui| {
                    for digest in &document.history {
                        let label = if digest == &document.profile_sha256 {
                            format!("{} · active", short_digest(digest))
                        } else {
                            short_digest(digest)
                        };
                        ui.selectable_value(
                            &mut self.profile.history_target,
                            Some(digest.clone()),
                            label,
                        );
                    }
                });
        });
        if let Some(target) = &self.profile.history_target {
            ui.monospace(target);
        }
        if let Some(target) = self.profile.confirm_revert.clone() {
            ui.add_space(4.);
            ui.label(RichText::new("Revert to this exact revision?").strong());
            ui.monospace(&target);
            ui.label(
                "The controller reactivates a retained revision on the next load; the resident model is never modified.",
            );
            ui.horizontal(|ui| {
                if ui.button("Cancel").clicked() {
                    self.profile.confirm_revert = None;
                }
                let enabled = gate.is_ok() && accepting;
                if ui
                    .add_enabled(enabled, egui::Button::new("Revert revision"))
                    .clicked()
                {
                    if let Some(request) = self.profile.begin_revert() {
                        self.dispatch_profile(ctx, request);
                    }
                }
            });
        } else if let Some(target) = self.profile.history_target.clone() {
            if target != document.profile_sha256 {
                if ui
                    .add_enabled(
                        gate.is_ok() && accepting,
                        egui::Button::new("Revert to selected revision…"),
                    )
                    .clicked()
                {
                    self.profile.confirm_revert(&target);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn digest(character: char) -> String {
        character.to_string().repeat(DIGEST_LEN)
    }

    fn document() -> Value {
        json!({
            "model": "requested-id",
            "editable": true,
            "capability": {
                "version": 1,
                "settings": [
                    {"name": "temperature", "flag": "--temp", "minimum": 0.0, "maximum": 2.0}
                ]
            },
            "profile_sha256": digest('a'),
            "base_profile_sha256": digest('b'),
            "catalog_sha256": digest('c'),
            "history": [],
            "values": {"temperature": 0.7},
            "resident": false,
            "applies": "Next load; a resident model is never hot-modified."
        })
    }

    /// The backend's four reviewed sampling validators, all declared with the
    /// v1 kind field and exact values.
    fn sampling_document() -> Value {
        json!({
            "model": "requested-id",
            "editable": true,
            "capability": {
                "version": 1,
                "settings": [
                    {"name": "temperature", "flag": "--temp", "minimum": 0.0, "maximum": 2.0, "kind": "number"},
                    {"name": "top-p", "flag": "--top-p", "minimum": 0.0, "maximum": 1.0, "kind": "number"},
                    {"name": "top-k", "flag": "--top-k", "minimum": 0, "maximum": 1024, "kind": "integer"},
                    {"name": "repeat-penalty", "flag": "--repeat-penalty", "minimum": 0.5, "maximum": 2.0, "kind": "number"}
                ]
            },
            "profile_sha256": digest('a'),
            "base_profile_sha256": digest('b'),
            "catalog_sha256": digest('c'),
            "history": [],
            "values": {
                "temperature": 0.7,
                "top-p": 0.9,
                "top-k": 40,
                "repeat-penalty": 1.1
            },
            "resident": false,
            "applies": "Next load; a resident model is never hot-modified."
        })
    }

    fn keys(value: &Value) -> Vec<String> {
        let mut keys: Vec<_> = value
            .as_object()
            .expect("object")
            .keys()
            .cloned()
            .collect();
        keys.sort();
        keys
    }

    #[test]
    fn requests_bind_the_exact_model_and_payload() {
        assert_eq!(
            fetch_route("requested-id"),
            "/v1/profile-edits?model=requested-id"
        );
        // Model ids are query data: separators, spaces, plus signs and UTF-8
        // are percent-encoded, and a space is never a plus sign.
        assert_eq!(
            fetch_route("lmstudio:Model + ü/1"),
            "/v1/profile-edits?model=lmstudio%3AModel%20%2B%20%C3%BC%2F1"
        );
        let profile = digest('a');
        let catalog = digest('c');
        let save = save_body(
            "requested-id",
            "temperature",
            EditValue::Number(0.7),
            &profile,
            &catalog,
        );
        assert_eq!(
            save,
            json!({
                "model": "requested-id",
                "profile_sha256": profile,
                "catalog_sha256": catalog,
                "setting": "temperature",
                "value": 0.7
            })
        );
        assert_eq!(
            keys(&save),
            [
                "catalog_sha256",
                "model",
                "profile_sha256",
                "setting",
                "value"
            ]
        );
        let target = digest('d');
        let revert = revert_body("requested-id", &target, &profile, &catalog);
        assert_eq!(
            revert,
            json!({
                "model": "requested-id",
                "profile_sha256": profile,
                "catalog_sha256": catalog,
                "target": target
            })
        );
        assert_eq!(
            keys(&revert),
            ["catalog_sha256", "model", "profile_sha256", "target"]
        );
    }

    #[test]
    fn document_requires_typed_finite_controls_and_exact_pins() {
        let parsed = Document::parse(&document(), "requested-id").unwrap();
        assert!(parsed.editable);
        assert_eq!(parsed.settings.len(), 1);
        assert_eq!(setting_kind("temperature"), Some(SettingKind::Number));
        assert_eq!(setting_kind("top-p"), Some(SettingKind::Number));
        assert_eq!(setting_kind("top-k"), Some(SettingKind::Integer));
        assert_eq!(setting_kind("repeat-penalty"), Some(SettingKind::Number));
        assert_eq!(setting_kind("top_p"), None);
        assert_eq!(parsed.values["temperature"], EditValue::Number(0.7));

        let mut broken_pin = document();
        broken_pin["catalog_sha256"] = json!("short");
        let mut inverted = document();
        inverted["capability"]["settings"][0]["minimum"] = json!(2.0);
        inverted["capability"]["settings"][0]["maximum"] = json!(1.0);
        let mut outside = document();
        outside["values"]["temperature"] = json!(3.0);
        let mut foreign_history = document();
        foreign_history["history"] = json!([digest('d')]);
        let mut bad_resident = document();
        bad_resident["resident"] = json!("no");
        let mut duplicate = document();
        duplicate["capability"]["settings"]
            .as_array_mut()
            .unwrap()
            .push(json!({"name": "temperature", "flag": "--temp", "minimum": 0.0, "maximum": 2.0}));
        for broken in [
            broken_pin,
            inverted,
            outside,
            foreign_history,
            bad_resident,
            duplicate,
        ] {
            assert!(Document::parse(&broken, "requested-id").is_err());
        }
        assert!(Document::parse(&document(), "other-id").is_err());

        let mut read_only = document();
        read_only["editable"] = json!(false);
        read_only["reason"] = json!("This profile does not declare an editable sampling capability.");
        read_only["values"] = json!({});
        read_only.as_object_mut().unwrap().remove("capability");
        let read_only = Document::parse(&read_only, "requested-id").unwrap();
        assert!(!read_only.editable);
        assert!(read_only.settings.is_empty());
        assert!(write_gate(&read_only, true, false, false)
            .unwrap_err()
            .contains("does not declare"));
    }

    #[test]
    fn drafts_are_finite_and_inside_the_declared_range() {
        let setting = Setting {
            name: "temperature".into(),
            flag: "--temp".into(),
            minimum: 0.0,
            maximum: 2.0,
            kind: Some(SettingKind::Number),
        };
        assert_eq!(
            parse_draft(&setting, " 0.75 ").unwrap(),
            EditValue::Number(0.75)
        );
        assert_eq!(parse_draft(&setting, "0").unwrap(), EditValue::Number(0.0));
        assert_eq!(parse_draft(&setting, "2").unwrap(), EditValue::Number(2.0));
        for invalid in ["", "warm", "NaN", "inf", "1e999", "-0.1", "2.1"] {
            assert!(parse_draft(&setting, invalid).is_err(), "{invalid}");
        }
        assert_eq!(format_number(0.7), "0.7");
        assert_eq!(format_number(0.0), "0");
        assert_eq!(format_number(1.250000), "1.25");
        assert_eq!(format_number(-0.0), "0");
    }

    #[test]
    fn integer_drafts_are_exact_and_requests_carry_json_integers() {
        let setting = Setting {
            name: "top-k".into(),
            flag: "--top-k".into(),
            minimum: 0.0,
            maximum: 1024.0,
            kind: Some(SettingKind::Integer),
        };
        assert_eq!(parse_draft(&setting, " 40 ").unwrap(), EditValue::Integer(40));
        assert_eq!(parse_draft(&setting, "0").unwrap(), EditValue::Integer(0));
        assert_eq!(
            parse_draft(&setting, "1024").unwrap(),
            EditValue::Integer(1024)
        );
        assert_eq!(EditValue::Integer(40).format(), "40");
        // Fractional, exponent, negative and out-of-range text is refused,
        // never rounded to a neighbouring integer.
        for invalid in [
            "",
            "40.0",
            "40.5",
            "1e2",
            "-1",
            "1025",
            "9223372036854775808",
        ] {
            assert!(parse_draft(&setting, invalid).is_err(), "{invalid}");
        }
        let body = save_body(
            "requested-id",
            "top-k",
            EditValue::Integer(40),
            &digest('a'),
            &digest('c'),
        );
        assert_eq!(body["value"], json!(40));
        assert_eq!(body["value"].to_string(), "40", "a JSON integer, not 40.0");
        assert!(body["value"].is_i64());
        // The documented settings API keeps exactly its five fields.
        assert_eq!(
            keys(&body),
            [
                "catalog_sha256",
                "model",
                "profile_sha256",
                "setting",
                "value"
            ]
        );
    }

    #[test]
    fn declared_kinds_select_the_matching_typed_control_and_never_guess() {
        let parsed = Document::parse(&sampling_document(), "requested-id").unwrap();
        let kinds: Vec<_> = parsed
            .settings
            .iter()
            .map(|setting| (setting.name.as_str(), setting.kind))
            .collect();
        assert_eq!(
            kinds,
            [
                ("temperature", Some(SettingKind::Number)),
                ("top-p", Some(SettingKind::Number)),
                ("top-k", Some(SettingKind::Integer)),
                ("repeat-penalty", Some(SettingKind::Number)),
            ]
        );
        assert_eq!(parsed.values["top-k"], EditValue::Integer(40));
        assert_eq!(parsed.values["top-p"], EditValue::Number(0.9));

        // A declared kind that contradicts the implemented control is refused.
        for (name, kind) in [
            ("top-k", "number"),
            ("top-p", "integer"),
            ("temperature", "integer"),
            ("repeat-penalty", "integer"),
        ] {
            let mut mismatched = sampling_document();
            for entry in mismatched["capability"]["settings"].as_array_mut().unwrap() {
                if entry["name"] == json!(name) {
                    entry["kind"] = json!(kind);
                }
            }
            assert!(
                Document::parse(&mismatched, "requested-id").is_err(),
                "{name} must not be coerced to {kind}"
            );
        }
        // An unknown kind is never guessed into a control.
        let mut unknown = sampling_document();
        unknown["capability"]["settings"][0]["kind"] = json!("range");
        assert!(Document::parse(&unknown, "requested-id").is_err());

        // A missing kind is legacy Number only for temperature.
        let mut legacy = sampling_document();
        for entry in legacy["capability"]["settings"].as_array_mut().unwrap() {
            entry.as_object_mut().unwrap().remove("kind");
        }
        let parsed = Document::parse(&legacy, "requested-id").unwrap();
        assert_eq!(parsed.settings[0].kind, Some(SettingKind::Number));
        for setting in &parsed.settings[1..] {
            assert_eq!(setting.kind, None, "{} is not guessed", setting.name);
        }

        // Integer values must be exact JSON integers inside the declared range.
        for invalid in [json!(40.5), json!(40.0), json!(1025), json!(-1), json!("40")] {
            let mut broken = sampling_document();
            broken["values"]["top-k"] = invalid;
            assert!(Document::parse(&broken, "requested-id").is_err());
        }
        // Integer bounds must themselves be whole numbers.
        let mut fractional = sampling_document();
        fractional["capability"]["settings"][2]["minimum"] = json!(0.5);
        assert!(Document::parse(&fractional, "requested-id").is_err());
    }

    #[test]
    fn an_integer_save_binds_an_exact_integer_receipt() {
        let mut state = State::synthetic("requested-id", sampling_document());
        // The unchanged value is never saved again.
        state.draft.insert("top-k".into(), "40".into());
        assert!(state.begin_save("top-k").is_none());
        state.draft.insert("top-k".into(), "64".into());
        let request = state.begin_save("top-k").expect("changed integer draft");
        assert_eq!(
            request.operation,
            Operation::Save {
                setting: "top-k".into(),
                value: EditValue::Integer(64)
            }
        );
        assert_eq!(request.body.as_ref().unwrap()["value"], json!(64));
        assert!(request.body.as_ref().unwrap()["value"].is_i64());
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Ok(json!({
                    "model": "requested-id",
                    "editable": true,
                    "current": digest('d'),
                    "previous": digest('a'),
                    "base_profile_sha256": digest('b'),
                    "history": [digest('a'), digest('d')],
                    "setting": "top-k",
                    "applies": "Next load; a resident model is never hot-modified."
                })),
            },
            "requested-id"
        ));
        let document = state.document.as_ref().unwrap();
        assert_eq!(document.values["top-k"], EditValue::Integer(64));
        assert_eq!(state.draft["top-k"], "64");
    }

    #[test]
    fn writes_are_disabled_for_read_only_resident_offline_and_busy_states() {
        let document = Document::parse(&document(), "requested-id").unwrap();
        assert!(write_gate(&document, true, false, false).is_ok());
        assert!(write_gate(&document, false, false, false)
            .unwrap_err()
            .contains("offline"));
        let mut resident = document.clone();
        resident.resident = true;
        assert!(write_gate(&resident, true, false, false)
            .unwrap_err()
            .contains("resident"));
        assert!(write_gate(&document, true, true, false)
            .unwrap_err()
            .contains("in-flight"));
        assert!(write_gate(&document, true, false, true)
            .unwrap_err()
            .contains("transitioning"));
    }

    #[test]
    fn stale_responses_and_failed_writes_keep_the_bound_document_and_draft() {
        let mut state = State::synthetic("requested-id", document());
        let original = state.document.clone();
        state.draft.insert("temperature".into(), "1.25".into());
        let generation = state.generation;
        for stale in [
            Response {
                generation: generation.wrapping_sub(1),
                model: "requested-id".into(),
                operation: Operation::Fetch,
                result: Ok(document()),
            },
            Response {
                generation,
                model: "other-id".into(),
                operation: Operation::Fetch,
                result: Ok(document()),
            },
            Response {
                generation,
                model: "requested-id".into(),
                operation: Operation::Save {
                    setting: "temperature".into(),
                    value: EditValue::Number(1.25),
                },
                result: Ok(json!({
                    "model": "requested-id",
                    "current": digest('d'),
                    "history": [digest('a'), digest('d')]
                })),
            },
        ] {
            assert!(!state.accept(stale, "requested-id"));
            assert_eq!(state.document, original);
            assert_eq!(state.draft["temperature"], "1.25");
        }

        // The current save fails: the exact document and the draft survive.
        let request = state.begin_save("temperature").expect("valid changed draft");
        assert_eq!(
            request.operation,
            Operation::Save {
                setting: "temperature".into(),
                value: EditValue::Number(1.25)
            }
        );
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Err(
                    "Controller HTTP 409: Profile changed; reload before saving".to_string()
                ),
            },
            "requested-id"
        ));
        assert_eq!(state.document, original);
        assert_eq!(state.draft["temperature"], "1.25");
        assert!(state.error.unwrap().contains("409"));
    }

    #[test]
    fn save_updates_the_exact_revision_and_revert_needs_authorized_confirmation() {
        let mut state = State::synthetic("requested-id", document());
        state.draft.insert("temperature".into(), "1.25".into());
        let request = state.begin_save("temperature").unwrap();
        assert_eq!(
            request.body,
            Some(save_body(
                "requested-id",
                "temperature",
                EditValue::Number(1.25),
                &digest('a'),
                &digest('c')
            ))
        );
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Ok(json!({
                    "model": "requested-id",
                    "editable": true,
                    "current": digest('d'),
                    "previous": digest('a'),
                    "base_profile_sha256": digest('b'),
                    "history": [digest('a'), digest('d')],
                    "setting": "temperature",
                    "applies": "Next load; a resident model is never hot-modified."
                })),
            },
            "requested-id"
        ));
        let document = state.document.as_ref().unwrap();
        assert_eq!(document.profile_sha256, digest('d'));
        assert_eq!(document.history, [digest('a'), digest('d')]);
        assert_eq!(document.values["temperature"], EditValue::Number(1.25));

        // Only a retained, non-active revision can be confirmed.
        assert!(!state.confirm_revert(&digest('f')));
        assert!(!state.confirm_revert(&digest('d')));
        assert!(state.confirm_revert(&digest('a')));
        assert_eq!(state.confirm_revert.as_deref(), Some(digest('a').as_str()));
        let request = state.begin_revert().unwrap();
        assert_eq!(
            request.body,
            Some(revert_body(
                "requested-id",
                &digest('a'),
                &digest('d'),
                &digest('c')
            ))
        );
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Ok(json!({
                    "model": "requested-id",
                    "editable": true,
                    "current": digest('a'),
                    "previous": digest('d'),
                    "base_profile_sha256": digest('b'),
                    "history": [digest('a'), digest('d')],
                    "setting": null,
                    "applies": "Next load; a resident model is never hot-modified."
                })),
            },
            "requested-id"
        ));
        assert!(state.values_stale);
        assert!(state.draft.is_empty());
        assert!(state.begin_save("temperature").is_none());
    }

    #[test]
    fn selection_change_invalidates_in_flight_responses() {
        let mut state = State::synthetic("requested-id", document());
        let generation = state.generation;
        state.bind_selection("other-id");
        assert!(state.document.is_none());
        assert!(state.error.as_deref().unwrap().contains("selection changed"));
        assert!(!state.accept(
            Response {
                generation,
                model: "requested-id".into(),
                operation: Operation::Fetch,
                result: Ok(document()),
            },
            "other-id"
        ));
        assert!(state.document.is_none());
    }

    #[test]
    fn capability_versions_other_than_one_are_rejected() {
        let parsed = Document::parse(&document(), "requested-id").unwrap();
        assert_eq!(parsed.capability_version, Some(1));
        for version in [0, 2, 99] {
            let mut future = document();
            future["capability"]["version"] = json!(version);
            assert!(
                Document::parse(&future, "requested-id").is_err(),
                "version {version} must not be guessed at"
            );
        }
    }

    #[test]
    fn edits_during_a_pending_write_are_never_lost() {
        let mut state = State::synthetic("requested-id", document());
        state.draft.insert("temperature".into(), "1.25".into());
        let request = state.begin_save("temperature").expect("changed draft");
        assert!(!state.accepts_edits(), "editing is disabled while the write is pending");
        // Defensive: even if a newer edit reaches the state while the request
        // is pending, the receipt must not overwrite it.
        state.draft.insert("temperature".into(), "1.5".into());
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Ok(json!({
                    "model": "requested-id",
                    "editable": true,
                    "current": digest('d'),
                    "previous": digest('a'),
                    "base_profile_sha256": digest('b'),
                    "history": [digest('a'), digest('d')],
                    "setting": "temperature",
                    "applies": "Next load; a resident model is never hot-modified."
                })),
            },
            "requested-id"
        ));
        assert_eq!(state.draft["temperature"], "1.5");
        assert_eq!(
            state.document.as_ref().unwrap().values["temperature"],
            EditValue::Number(1.25)
        );
        assert!(state.accepts_edits());
        // A failed write preserves the draft exactly too.
        let request = state.begin_save("temperature").expect("changed draft");
        state.draft.insert("temperature".into(), "1.75".into());
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Err("Controller HTTP 503: busy".into()),
            },
            "requested-id"
        ));
        assert_eq!(state.draft["temperature"], "1.75");
        assert_eq!(
            state.document.as_ref().unwrap().values["temperature"],
            EditValue::Number(1.25)
        );
        assert!(state.error.unwrap().contains("503"));
    }

    #[test]
    fn incomplete_write_receipts_invalidate_pins_until_an_explicit_fresh_inspect() {
        let mut history = document();
        history["profile_sha256"] = json!(digest('d'));
        history["history"] = json!([digest('a'), digest('d')]);
        let mut state = State::synthetic("requested-id", history);
        state.draft.insert("temperature".into(), "1.25".into());
        let request = state.begin_save("temperature").expect("changed draft");
        let generation = state.generation;
        assert!(state.accept(
            Response {
                generation: request.generation,
                model: request.model,
                operation: request.operation,
                result: Ok(json!({"model": "requested-id", "current": "not-a-digest", "history": []})),
            },
            "requested-id"
        ));
        assert!(state.pins_stale);
        assert_eq!(
            state.draft["temperature"], "1.25",
            "the draft is preserved while the pins are unverified"
        );
        assert_eq!(state.generation, generation, "no write is retried automatically");
        assert!(state.pending.is_none());
        assert!(state.begin_save("temperature").is_none());
        assert!(!state.confirm_revert(&digest('a')));
        state.confirm_revert = Some(digest('a'));
        assert!(state.begin_revert().is_none());
        // Only an explicit fresh inspect clears the unverified pins.
        let fetch = state.begin_fetch().expect("explicit inspect");
        assert!(state.pins_stale, "still unverified while the inspect is in flight");
        assert!(state.accept(
            Response {
                generation: fetch.generation,
                model: fetch.model,
                operation: fetch.operation,
                result: Ok(document()),
            },
            "requested-id"
        ));
        assert!(!state.pins_stale);
        assert_eq!(
            state.draft["temperature"], "1.25",
            "a differing draft survives a successful inspect"
        );
    }

    fn accept_value(state: &mut State, request: &Request, value: Value) -> bool {
        state.accept(
            Response {
                generation: request.generation,
                model: request.model.clone(),
                operation: request.operation.clone(),
                result: Ok(value),
            },
            "requested-id",
        )
    }

    fn save_receipt() -> Value {
        json!({
            "model": "requested-id",
            "editable": true,
            "current": digest('d'),
            "previous": digest('a'),
            "base_profile_sha256": digest('b'),
            "history": [digest('a'), digest('d')],
            "setting": "temperature",
            "applies": "Next load; a resident model is never hot-modified."
        })
    }

    fn pending_save() -> (State, Request) {
        let mut state = State::synthetic("requested-id", document());
        state.draft.insert("temperature".into(), "1.25".into());
        let request = state.begin_save("temperature").expect("changed draft");
        (state, request)
    }

    fn history_document() -> Value {
        let mut value = document();
        value["profile_sha256"] = json!(digest('d'));
        value["history"] = json!([digest('a'), digest('d')]);
        value
    }

    fn pending_revert() -> (State, Request) {
        let mut state = State::synthetic("requested-id", history_document());
        assert!(state.confirm_revert(&digest('a')));
        let request = state.begin_revert().expect("confirmed revert");
        (state, request)
    }

    fn revert_receipt() -> Value {
        json!({
            "model": "requested-id",
            "editable": true,
            "current": digest('a'),
            "previous": digest('d'),
            "base_profile_sha256": digest('b'),
            "history": [digest('a'), digest('d')],
            "setting": null,
            "applies": "Next load; a resident model is never hot-modified."
        })
    }

    #[test]
    fn receipts_require_every_documented_field_and_type() {
        for field in [
            "model",
            "editable",
            "current",
            "previous",
            "base_profile_sha256",
            "history",
            "setting",
            "applies",
        ] {
            let (mut state, request) = pending_save();
            let mut receipt = save_receipt();
            receipt.as_object_mut().unwrap().remove(field);
            assert!(accept_value(&mut state, &request, receipt), "missing {field}");
            assert!(state.pins_stale, "missing {field} must invalidate the pins");
            assert_eq!(
                state.document.as_ref().unwrap().profile_sha256,
                digest('a'),
                "missing {field} must not apply"
            );
            assert_eq!(
                state.draft["temperature"], "1.25",
                "missing {field} must preserve the draft"
            );
            assert!(
                state.begin_save("temperature").is_none(),
                "missing {field} must remove write authority"
            );
        }
        for (field, value) in [
            ("model", json!("other-id")),
            ("editable", json!(false)),
            ("current", json!("not-a-digest")),
            ("previous", json!(digest('e'))),
            ("base_profile_sha256", json!(digest('e'))),
            ("history", json!([digest('d'), digest('e')])),
            ("setting", json!("top_p")),
            ("applies", json!("")),
        ] {
            let (mut state, request) = pending_save();
            let mut receipt = save_receipt();
            receipt[field] = value;
            assert!(
                accept_value(&mut state, &request, receipt),
                "mismatched {field}"
            );
            assert!(
                state.pins_stale,
                "mismatched {field} must invalidate the pins"
            );
            assert_eq!(
                state.document.as_ref().unwrap().profile_sha256,
                digest('a'),
                "mismatched {field} must not apply"
            );
            assert_eq!(
                state.draft["temperature"], "1.25",
                "mismatched {field} must preserve the draft"
            );
        }
    }

    #[test]
    fn a_complete_save_receipt_applies_only_verified_fields() {
        let (mut state, request) = pending_save();
        assert!(accept_value(&mut state, &request, save_receipt()));
        assert!(!state.pins_stale);
        let document = state.document.as_ref().unwrap();
        assert_eq!(document.profile_sha256, digest('d'));
        assert_eq!(document.history, [digest('a'), digest('d')]);
        assert_eq!(document.values["temperature"], EditValue::Number(1.25));
        assert_eq!(state.draft["temperature"], "1.25");
        // The receipt carries no catalog digest: the inspected one is kept.
        assert_eq!(document.catalog_sha256, digest('c'));
    }

    #[test]
    fn a_complete_revert_receipt_binds_the_confirmed_target_and_backend_setting() {
        let (mut state, request) = pending_revert();
        assert!(accept_value(&mut state, &request, revert_receipt()));
        assert!(state.values_stale);
        assert_eq!(
            state.document.as_ref().unwrap().profile_sha256,
            digest('a')
        );
        for (label, field, value) in [
            ("setting", "setting", json!("temperature")),
            ("current", "current", json!(digest('d'))),
            ("previous", "previous", json!(digest('e'))),
            ("base", "base_profile_sha256", json!(digest('e'))),
        ] {
            let (mut state, request) = pending_revert();
            let mut receipt = revert_receipt();
            receipt[field] = value;
            assert!(accept_value(&mut state, &request, receipt), "{label}");
            assert!(state.pins_stale, "{label} must invalidate the pins");
            assert_eq!(
                state.document.as_ref().unwrap().profile_sha256,
                digest('d'),
                "{label} must not apply"
            );
        }
    }
}
