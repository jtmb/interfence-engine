//! Rasterize our rectangle-only SVG at build time, without a runtime SVG dependency.
//! All generated assets remain in Cargo's D:-scoped OUT_DIR.
use std::{env, fs, path::PathBuf};

struct Shape { x: f32, y: f32, w: f32, h: f32, r: f32, rgb: [u8; 3] }

fn attr<'a>(tag: &'a str, key: &str) -> &'a str {
    tag.split_once(&format!("{key}=\"")).expect("logo attribute").1
        .split('"').next().expect("logo attribute value")
}

fn raster(shapes: &[Shape], size: usize) -> Vec<u8> {
    let mut rgba = vec![0; size * size * 4];
    for y in 0..size {
        for x in 0..size {
            let mut sum = [0u32; 4];
            for sy in 0..4 {
                for sx in 0..4 {
                    let px = (x as f32 + (sx as f32 + 0.5) / 4.) * 128. / size as f32;
                    let py = (y as f32 + (sy as f32 + 0.5) / 4.) * 128. / size as f32;
                    let mut pixel = [0u8; 4];
                    for s in shapes {
                        if px < s.x || py < s.y || px > s.x + s.w || py > s.y + s.h { continue; }
                        let cx = px.clamp(s.x + s.r, s.x + s.w - s.r);
                        let cy = py.clamp(s.y + s.r, s.y + s.h - s.r);
                        if (px - cx).powi(2) + (py - cy).powi(2) <= s.r.powi(2) {
                            pixel = [s.rgb[0], s.rgb[1], s.rgb[2], 255];
                        }
                    }
                    // Premultiply for correct edge filtering, unpremultiply below.
                    for c in 0..3 { sum[c] += pixel[c] as u32 * pixel[3] as u32; }
                    sum[3] += pixel[3] as u32;
                }
            }
            let index = (y * size + x) * 4;
            if sum[3] > 0 { for c in 0..3 { rgba[index+c] = (sum[c] / sum[3]) as u8; } }
            rgba[index+3] = (sum[3] / 16) as u8;
        }
    }
    rgba
}
fn u16le(out: &mut Vec<u8>, n: u16) { out.extend(n.to_le_bytes()); }
fn u32le(out: &mut Vec<u8>, n: u32) { out.extend(n.to_le_bytes()); }
fn dib(shapes: &[Shape], size: usize) -> Vec<u8> {
    let rgba = raster(shapes, size);
    let mask_row = size.div_ceil(32) * 4;
    let mut data = Vec::new();
    for n in [40, size as u32, (size*2) as u32] { u32le(&mut data, n); }
    u16le(&mut data, 1); u16le(&mut data, 32);
    for n in [0, (size*size*4) as u32, 0, 0, 0, 0] { u32le(&mut data, n); }
    for y in (0..size).rev() {
        for x in 0..size { let i=(y*size+x)*4; data.extend([rgba[i+2], rgba[i+1], rgba[i], rgba[i+3]]); }
    }
    for y in (0..size).rev() {
        let mut row=vec![0u8; mask_row];
        for x in 0..size { if rgba[(y*size+x)*4+3] == 0 { row[x/8] |= 0x80 >> (x%8); } }
        data.extend(row);
    }
    data
}
fn resource(out: &mut Vec<u8>, kind: u16, id: u16, bytes: &[u8]) {
    u32le(out, bytes.len() as u32); u32le(out, 32);
    for n in [0xffff, kind, 0xffff, id] { u16le(out, n); }
    u32le(out, 0); u16le(out, if kind==0 {0} else {0x1030}); u16le(out, if kind==0 {0} else {0x0409});
    u32le(out, 0); u32le(out, 0);
    out.extend(bytes);
    while out.len() % 4 != 0 { out.push(0); }
}
fn main() {
    println!("cargo:rerun-if-changed=assets/logo.svg");
    let svg=fs::read_to_string("assets/logo.svg").expect("logo source");
    let shapes: Vec<_> = svg.split("<rect ").skip(1).map(|tag| {
        let n=|key| attr(tag,key).parse::<f32>().expect("numeric logo attribute");
        let color=attr(tag,"fill").trim_start_matches('#');
        Shape { x:n("x"), y:n("y"), w:n("width"), h:n("height"), r:n("rx"),
            rgb:std::array::from_fn(|i|u8::from_str_radix(&color[i*2..i*2+2],16).expect("logo color")) }
    }).collect();
    let out=PathBuf::from(env::var_os("OUT_DIR").expect("OUT_DIR"));
    fs::write(out.join("logo.rgba"),raster(&shapes,128)).expect("RGBA logo");
    let sizes=[16usize,24,32,48,64,128,256];
    let images: Vec<_> = sizes.iter().map(|&s|dib(&shapes,s)).collect();
    let mut ico=Vec::new(); let mut group=Vec::new();
    for target in [&mut ico,&mut group] {u16le(target,0);u16le(target,1);u16le(target,sizes.len() as u16);}
    let mut offset=6+sizes.len()*16;
    for (i,(&size,image)) in sizes.iter().zip(&images).enumerate() {
        for target in [&mut ico,&mut group] {
            target.extend([size as u8,size as u8,0,0]);u16le(target,1);u16le(target,32);u32le(target,image.len() as u32);
        }
        u32le(&mut ico,offset as u32);u16le(&mut group,(i+1) as u16);offset+=image.len();
    }
    for image in &images {ico.extend(image);}
    fs::write(out.join("interfence-engine.ico"),ico).expect("Windows icon");
    if env::var("CARGO_CFG_TARGET_ENV").as_deref()==Ok("msvc") {
        // Standard Win32 .res header, then RT_ICON images and RT_GROUP_ICON.
        let mut res=Vec::new();
        resource(&mut res,0,0,&[]);
        for (i,image) in images.iter().enumerate() {resource(&mut res,3,(i+1) as u16,image);}
        resource(&mut res,14,1,&group);
        let path=out.join("brand.res");fs::write(&path,res).expect("Windows icon resource");
        println!("cargo:rustc-link-arg={}",path.display());
    }
}
