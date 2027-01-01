//! Local-only onboarding.
use super::ui::*;
use super::*;

pub struct Intro {
    step: u8,
    since: Instant,
}


fn ease(t: f32) -> f32 {
    1.0 - (1.0 - t.clamp(0.0, 1.0)).powi(3)
}

/// Overshoots the target slightly and comes back, for the logo's entrance.
fn bounce(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0) - 1.0;
    1.0 + 2.7 * t * t * t + 1.7 * t * t
}

impl App {
    // ---- welcome ----

    pub(super) fn intro_start(&mut self) {
        self.intro = Some(Intro { step: 0, since: Instant::now() });
        self.scroll = 0;
        let _ = unsafe { SetFocus(Some(self.hwnd)) };
    }

    /// True while something moves quickly; 30 frames per second are enough for the embers on the first screen.
    pub(super) fn intro_moving(&self) -> bool {
        self.intro.as_ref().is_some_and(|i| i.since.elapsed() < Duration::from_millis(if i.step == 0 { 2600 } else { 500 }))
    }

    /// 0 = next, 1 = back, 2 = skip everything.
    pub(super) fn intro_go(&mut self, how: u8) {
        let Some(i) = &mut self.intro else { return };
        match (how, i.step) {
            (0, 0..=2) => i.step += 1,
            (1, 1..) => i.step -= 1,
            _ => {
                self.intro = None;
                self.set.welcomed = true;
                self.save_settings();
                self.focus_content();
                return;
            }
        }
        i.since = Instant::now();
    }

    pub(super) fn paint_intro(&mut self, buf: &Surface) {
        let Some(i) = &self.intro else { return };
        let (step, t) = (i.step, i.since.elapsed().as_secs_f32());
        let (w, h) = (buf.w, buf.h);
        self.prepare_wall(buf.dc, w, h);
        let c = Canvas::new(buf);
        let all = rect(0, 0, w, h);
        c.fill(&all, 0x120a1c);
        if let Some((_, sf)) = &self.wall {
            if sf.w == w && sf.h == h { sf.copy_to(buf.dc, 0, 0) } else { sf.cover_to(buf.dc, 0, 0, w, h) }
        }
        let dpi = self.dpi;
        let s = move |v: i32| v * dpi / 96;
        let (ga, gb) = self.grad();
        let dark = if step == 0 { 235.0 - 105.0 * ease(t / 1.6) } else { 110.0 };
        c.shade(&all, (dark as u32) << 24 | 0x0c0714);
        if step == 0 {
            self.paint_hello(&c, w, h, t);
        } else {
            self.paint_choices(&c, buf, w, h, step, ease(t / 0.45));
            // step dots
            for n in 0..3 {
                let on = n + 1 == step as i32;
                let dw = if on { s(26) } else { s(8) };
                let x = w / 2 - s(31) + n * s(18) + if n + 1 > step as i32 { s(18) } else { 0 };
                let r = rect(x, h - s(34), dw, s(8));
                if on { c.round2(&r, s(4), ga, gb) } else { c.round(&r, s(4), 0x66ffffff) }
            }
        }
        // the window buttons stay
        for (n, (g, hit)) in [("\u{E8BB}", Hit::Close), ("\u{E922}", Hit::Max), ("\u{E921}", Hit::Min)].into_iter().enumerate() {
            let r = rect(w - s(46) * (n as i32 + 1), 0, s(46), s(36));
            let v = self.glow(hit);
            if v > 0.0 {
                c.shade(&r, ((v * 160.0) as u32) << 24 | if hit == Hit::Close { 0xe0263c } else { 0x8a7a9a });
            }
            c.text(g, &r, &self.fonts.tiny, 0xffffff, CENTER);
            self.hits.push((r, hit));
        }
    }

    fn paint_hello(&mut self, c: &Canvas, w: i32, h: i32, t: f32) {
        let dpi = self.dpi;
        let s = move |v: i32| v * dpi / 96;
        let (ga, gb) = self.grad();
        // embers rising
        for n in 0..54u32 {
            let r = |k: u32| ((n * 7919 + k * 104_729) % 1000) as f32 / 1000.0;
            let life = (t * (0.07 + r(1) * 0.12) + r(2)).fract();
            let y = h as f32 * (1.05 - life * 1.1);
            let x = w as f32 * r(3) + (t * (0.6 + r(4)) + r(5) * 6.3).sin() * s(26) as f32;
            let d = s(2) + (r(6) * s(5) as f32) as i32;
            let a = ((life * 3.14).sin() * 210.0 * ease(t / 1.2)) as u32;
            c.round(&rect(x as i32, y as i32, d, d), d / 2, a << 24 | lerp(ga & 0xffffff, gb & 0xffffff, r(7)));
        }
        let (cx, cy) = (w / 2, h / 2 - s(96));
        // a wave of light when the logo lands
        for (delay, reach) in [(0.55, 210.0), (0.8, 300.0)] {
            let p = ((t - delay) / 1.3).clamp(0.0, 1.0);
            if p > 0.0 && p < 1.0 {
                let r = (s(70) as f32 + s(1) as f32 * reach * ease(p)) as i32;
                let a = ((1.0 - p) * 170.0) as u32;
                c.arc(&rect(cx - r, cy - r, r * 2, r * 2), s(3), a << 24 | gb & 0xffffff, 0.0, 360.0);
            }
        }
        let grow = bounce((t - 0.15) / 0.75);
        if t > 0.15 {
            for q in 1..=5 {
                let r = (s(34 + q * 22) as f32 * grow) as i32;
                c.round(&rect(cx - r, cy - r, r * 2, r * 2), r, 0x12 << 24 | ga & 0xffffff);
            }
            let d = (s(132) as f32 * grow).max(2.0) as i32;
            c.logo(cx - d / 2, cy - d / 2, d);
        }
        let line = |text: &str, at: f32, y: i32, height: i32, f: &Font| {
            let p = ease((t - at) / 0.6);
            if p > 0.0 {
                let y = y + (s(26) as f32 * (1.0 - p)) as i32;
                c.text(text, &rect(0, y, w, height), f, lerp(0x1a1020, 0xffffff, p), CENTER);
            }
        };
        line("Selamat datang di Miniwon", 0.85, cy + s(96), s(60), &self.fonts.hello);
        line(tr("Ringan, hangat, dan sepenuhnya milikmu"), 1.15, cy + s(158), s(30), &self.fonts.title);
        let p = ease((t - 1.5) / 0.6);
        if p > 0.0 {
            let y = cy + s(222) + (s(40) as f32 * (1.0 - p)) as i32;
            // the language is chosen first of all
            let n = crate::lang::LANGS.map(|l| l.0);
            let half = (n.iter().map(|l| c.text_width(l, &self.fonts.semi) + s(26)).sum::<i32>() + s(8)) / 2;
            self.segments(c, cx + half, y + s(18), &n, self.set.lang, LANG);
            self.pill(c, rect(cx - s(90), y + s(58), s(180), s(48)), "", "Mulai", Hit::Intro(0), true);
            let r = rect(cx - s(60), y + s(116), s(120), s(30));
            c.text(tr("Lewati"), &r, &self.fonts.ui, lerp(0xb9b1c8, 0xffffff, self.glow(Hit::Intro(2))), CENTER);
            self.hits.push((r, Hit::Intro(2)));
        }
    }

    fn paint_choices(&mut self, c: &Canvas, buf: &Surface, w: i32, h: i32, step: u8, e: f32) {
        let k = self.col();
        let dpi = self.dpi;
        let s = move |v: i32| v * dpi / 96;
        let cw = s(760).min(w - s(24));
        let ch = s(if step == 3 { 330 } else { 548 }).min(h - s(84));
        let x = (w - cw) / 2 + (s(70) as f32 * (1.0 - e)) as i32;
        let y = ((h - ch) / 2 - s(8)).max(s(38));
        let card = rect(x, y, cw, ch);
        c.round(&inset(&card, -s(5)), s(29), 0x40000000);
        c.round(&card, s(24), op(k.page));
        let (title, sub) = match step {
            1 => (tr("Pilih suasanamu"), tr("Wallpaper di belakang langsung ikut berubah")),
            2 => (tr("Atur sesukamu"), tr("Semua ini bisa diubah lagi di Pengaturan")),
            _ => ("Miniwon Browser", "Profil lokal di komputer ini"),
        };
        c.logo(x + s(24), y + s(22), s(42));
        c.text(title, &rect(x + s(80), y + s(16), cw - s(100), s(34)), &self.fonts.head, k.text, LEFT);
        c.text(sub, &rect(x + s(80), y + s(50), cw - s(100), s(22)), &self.fonts.ui, k.dim, LEFT);
        let (l, iw) = (x + s(20), cw - s(40));
        let mut yy = y + s(88);
        let rh = s(68);
        let right = l + iw - s(18);
        match step {
            1 => {
                let tw = (iw - s(24)) / 3;
                let th = (tw * 9 / 16).min((ch - s(88 + 78 * 2 + 62 + 52)) / 2).max(s(20));
                self.make_thumbs(buf.dc, tw, th);
                for i in 0..scene::NAMES.len() as i32 {
                    let r = rect(l + (i % 3) * (tw + s(12)), yy + (i / 3) * (th + s(26)), tw, th);
                    self.wall_tile(c, buf, r, i as usize, k.page);
                }
                yy += 2 * (th + s(26)) + s(4);
                self.accent_row(c, rect(l, yy, iw, rh));
                yy += rh + s(8);
                self.mode_row(c, rect(l, yy, iw, rh));
            }
            2 => {
                let names: Vec<&str> = ENGINES.iter().map(|e| e.0).collect();
                self.pick_row(c, rect(l, yy, iw, rh), "Mesin pencari", "Dipakai saat ketikan bukan alamat", &names, self.engine_shown(), ENGINE);
                yy += rh + s(10);
                self.limit_row(c, rect(l, yy, iw, rh));
                for (t, u, i) in [
                    ("Blokir iklan dan pelacak", "Iklan, pelacak, dan jejak", 0),
                    ("Pulihkan tab saat Miniwon dibuka", "Halaman baru dimuat ketika tabnya diklik", 2),
                    ("Bar bookmark", "Deretan bookmark di bawah kotak alamat", 1),
                ] {
                    yy += rh + s(10);
                    self.toggle_row(c, rect(l, yy, iw, rh), t, tr(u), i);
                }
            }
            _ => {
                for (i, line) in [
                    "Tanpa akun Miniwon atau sinkronisasi cloud.",
                    "Impor sesi dan simpan kata sandi dinonaktifkan.",
                    "Riwayat dan cookie tetap tersimpan di profil lokal.",
                    "Pembaruan aplikasi dilakukan secara manual.",
                ].iter().enumerate() {
                    c.text(line, &rect(l, yy + s(32 * i as i32), iw, s(28)), &self.fonts.ui, k.text, CENTER);
                }
            }
        }
        let _ = right;
        let by = card.bottom - s(56);
        self.pill(c, rect(l, by, s(120), s(40)), "", "Kembali", Hit::Intro(1), false);
        let label = if step == 3 { "Mulai jelajah" } else { "Lanjutkan" };
        let bw = (c.text_width(tr(label), &self.fonts.semi) + s(48)).max(s(140));
        self.pill(c, rect(l + iw - bw, by, bw, s(40)), "", label, Hit::Intro(0), true);
    }
}
