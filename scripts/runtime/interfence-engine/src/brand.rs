use eframe::egui;

pub(super) const SIZE: usize = 128;
const RGBA: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/logo.rgba"));

pub(super) fn window_icon() -> egui::IconData {
    egui::IconData { rgba: RGBA.to_vec(), width: SIZE as u32, height: SIZE as u32 }
}
pub(super) fn texture(ctx: &egui::Context) -> egui::TextureHandle {
    ctx.load_texture("interfence-logo", egui::ColorImage::from_rgba_unmultiplied([SIZE,SIZE],RGBA), egui::TextureOptions::LINEAR)
}
