//! Relations with Windows and other browsers: the default browser, and bookmarks that can be imported.
use crate::store::{entries, Bookmark, Entry};
use std::path::Path;
use windows::core::{w, HSTRING, PCWSTR};
use windows::Win32::System::Com::{CoCreateInstance, CoTaskMemFree, CLSCTX_INPROC_SERVER};
use windows::Win32::System::Registry::{RegSetKeyValueW, HKEY_CURRENT_USER, REG_SZ};
use windows::Win32::UI::Shell::*;
use windows::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;

const PROG: &str = "MiniwonHTML";
const CLIENT: &str = "Software\\Clients\\StartMenuInternet\\Miniwon";

/// Miniwon is already the default browser for https addresses.
pub fn is_default() -> bool {
    unsafe {
        let Ok(r) = CoCreateInstance::<_, IApplicationAssociationRegistration>(&ApplicationAssociationRegistration, None, CLSCTX_INPROC_SERVER) else {
            return false;
        };
        let Ok(p) = r.QueryCurrentDefault(w!("https"), AT_URLPROTOCOL, AL_EFFECTIVE) else { return false };
        let id = p.to_string().unwrap_or_default();
        CoTaskMemFree(Some(p.0 as _));
        id == PROG
    }
}

/// Register Miniwon as a browser, only for this user. The uninstaller removes the same keys.
fn register(exe: &Path) -> windows::core::Result<()> {
    let exe = exe.display();
    let (icon, open) = (format!("\"{exe}\",0"), format!("\"{exe}\" \"%1\""));
    let prog = format!("Software\\Classes\\{PROG}");
    let caps = format!("{CLIENT}\\Capabilities");
    let mut all: Vec<(String, &str, String)> = vec![
        (prog.clone(), "", "Miniwon Document".into()),
        (format!("{prog}\\DefaultIcon"), "", icon.clone()),
        (format!("{prog}\\shell\\open\\command"), "", open),
        (format!("{prog}\\Application"), "ApplicationName", "Miniwon".into()),
        (format!("{prog}\\Application"), "ApplicationIcon", icon.clone()),
        (CLIENT.into(), "", "Miniwon".into()),
        (format!("{CLIENT}\\DefaultIcon"), "", icon.clone()),
        (format!("{CLIENT}\\shell\\open\\command"), "", format!("\"{exe}\"")),
        (caps.clone(), "ApplicationName", "Miniwon".into()),
        (caps.clone(), "ApplicationDescription", "Lightweight web browser written in Rust".into()),
        (caps.clone(), "ApplicationIcon", icon),
        (format!("{caps}\\StartMenu"), "StartMenuInternet", "Miniwon".into()),
        ("Software\\RegisteredApplications".into(), "Miniwon", caps.clone()),
    ];
    all.extend(["http", "https"].map(|p| (format!("{caps}\\URLAssociations"), p, PROG.into())));
    all.extend([".htm", ".html", ".xhtml"].map(|p| (format!("{caps}\\FileAssociations"), p, PROG.into())));
    for (key, name, value) in all {
        let v: Vec<u16> = value.encode_utf16().chain([0]).collect();
        unsafe { RegSetKeyValueW(HKEY_CURRENT_USER, &HSTRING::from(key), &HSTRING::from(name), REG_SZ.0, Some(v.as_ptr() as _), v.len() as u32 * 2) }.ok()?;
    }
    unsafe { SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None) };
    Ok(())
}

pub fn keep_registered() {} // Only register when explicitly requested.

/// Windows only lets the user choose, so its settings page is opened.
pub fn ask_default() -> windows::core::Result<()> {
    register(&std::env::current_exe()?)?;
    unsafe { ShellExecuteW(None, w!("open"), w!("ms-settings:defaultapps?registeredAppUser=Miniwon"), PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL) };
    Ok(())
}

fn is_web(url: &str) -> bool {
    url.starts_with("http://") || url.starts_with("https://")
}

fn unescape(s: &str) -> String {
    let mut out = String::new();
    let mut rest = s;
    while let Some(at) = rest.find('&') {
        out.push_str(&rest[..at]);
        rest = &rest[at..];
        let hit = rest.find(';').filter(|n| *n <= 10).and_then(|end| {
            let c = match &rest[1..end] {
                "amp" => '&',
                "lt" => '<',
                "gt" => '>',
                "quot" => '"',
                "apos" => '\'',
                "nbsp" => ' ',
                n => {
                    let n = n.strip_prefix('#')?;
                    let hex = n.strip_prefix(['x', 'X']);
                    char::from_u32(hex.map_or_else(|| n.parse().ok(), |h| u32::from_str_radix(h, 16).ok())?)?
                }
            };
            Some((c, end + 1))
        });
        let (c, n) = hit.unwrap_or(('&', 1));
        out.push(c);
        rest = &rest[n..];
    }
    out + rest
}

/// HTML bookmark files (Netscape format), exported by every major browser.
fn read_html(raw: &[u8]) -> Option<Vec<Bookmark>> {
    let text = String::from_utf8_lossy(raw);
    let low = text.to_ascii_lowercase(); // same length, so positions apply to both
    if !low.contains("netscape-bookmark") && !low.contains("<dt>") {
        return None;
    }
    let mut out = vec![];
    let mut at = 0;
    // The open folder; `next` is the title whose content is about to begin.
    let (mut path, mut next): (Vec<String>, String) = Default::default();
    while let Some(n) = low[at..].find('<') {
        let tag = at + n;
        let t = &low[tag..];
        if t.starts_with("<h3") {
            let Some(open) = t.find('>').map(|n| tag + n) else { break };
            let end = low[open..].find("</h3").map_or(low.len(), |n| open + n);
            at = end.max(open + 1);
            // The other browser's bookmarks bar is the top level, not a folder.
            let bar = low[tag..open].contains("personal_toolbar_folder") || low[tag..open].contains("unfiled_bookmarks_folder");
            next = if bar { String::new() } else { unescape(text[open + 1..end].split('<').next().unwrap_or("").trim()) };
            continue;
        } else if t.starts_with("<dl") {
            path.push(std::mem::take(&mut next));
        } else if t.starts_with("</dl") {
            path.pop();
        }
        if !t.starts_with("<a ") {
            at = tag + 1;
            continue;
        }
        let Some(open) = low[tag..].find('>').map(|n| tag + n) else { break };
        let end = low[open..].find("</a>").map_or(low.len(), |n| open + n);
        at = open + 1;
        let Some(h) = low[tag..open].find("href=").map(|n| tag + n + 5) else { continue };
        let val = &text[h..open];
        let url = match val.chars().next() {
            Some(q @ ('"' | '\'')) => val[1..].split(q).next(),
            _ => val.split_ascii_whitespace().next(),
        };
        let url = unescape(url.unwrap_or("").trim());
        if !url.starts_with("http://") && !url.starts_with("https://") {
            continue;
        }
        let title = unescape(text[open + 1..end].split('<').next().unwrap_or("").trim());
        let title = if title.is_empty() { crate::store::host_of(&url).to_string() } else { title };
        out.push(Bookmark { url, title, folder: join(&path) });
    }
    Some(out)
}

/// The path to a folder, the way `Bookmark::folder` holds it.
fn join(path: &[String]) -> String {
    path.iter().map(|p| p.trim()).filter(|p| !p.is_empty()).collect::<Vec<_>>().join(" / ")
}

/// Bookmarks as HTML that other browsers can import.
pub fn to_html(marks: &[Bookmark]) -> String {
    let esc = |s: &str| s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;");
    let mut out = String::from(
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>\r\n<META HTTP-EQUIV=\"Content-Type\" CONTENT=\"text/html; charset=UTF-8\">\r\n\
         <TITLE>Bookmarks</TITLE>\r\n<H1>Bookmarks</H1>\r\n<DL><p>\r\n",
    );
    let line = |i: usize| format!("    <DT><A HREF=\"{}\">{}</A>\r\n", esc(&marks[i].url), esc(&marks[i].title));
    // What is still to be written, last one first: an entry together with its folder, or the end of a folder.
    let list = |dir: &str| entries(marks, dir).into_iter().rev().map(|e| (e, dir.to_string())).collect::<Vec<_>>();
    let mut todo = list("");
    while let Some((e, dir)) = todo.pop() {
        match e {
            Entry::Mark(i) => out.push_str(&line(i)),
            Entry::Folder(i, _) => {
                let f = crate::store::child(&marks[i].folder, &dir).unwrap_or_default();
                out.push_str(&format!("    <DT><H3>{}</H3>\r\n    <DL><p>\r\n", esc(crate::store::split_dir(f).1)));
                todo.push((Entry::Up, String::new()));
                todo.extend(list(f).into_iter().filter(|e| e.0 != Entry::Up));
            }
            // Only the ends pushed above get here with the top level.
            Entry::Up => out.push_str("    </DL><p>\r\n"),
        }
    }
    out + "</DL><p>\r\n"
}

/// The content of a bookmark file, whether Chromium's own (JSON) or an export (HTML).
pub fn read(raw: &[u8]) -> Option<Vec<Bookmark>> {
    read_json(raw).or_else(|| read_html(raw))
}

/// The content of a bookmark file, with the bookmarks bar first.
fn read_json(raw: &[u8]) -> Option<Vec<Bookmark>> {
    fn walk(v: &serde_json::Value, out: &mut Vec<Bookmark>, path: &mut Vec<String>) {
        let text = |k: &str| v.get(k).and_then(|x| x.as_str()).unwrap_or_default();
        let url = text("url");
        if url.starts_with("http://") || url.starts_with("https://") {
            let title = if text("name").is_empty() { crate::store::host_of(url) } else { text("name") };
            out.push(Bookmark { url: url.into(), title: title.into(), folder: join(path) });
        }
        for c in v.get("children").and_then(|c| c.as_array()).into_iter().flatten() {
            if path.len() >= 64 {
                break;
            }
            let name = c.get("name").and_then(|n| n.as_str()).filter(|_| c.get("children").is_some());
            path.push(name.unwrap_or_default().into());
            walk(c, out, path);
            path.pop();
        }
    }
    let v: serde_json::Value = serde_json::from_slice(raw).ok()?;
    let roots = v.get("roots")?;
    let mut out = vec![];
    for k in ["bookmark_bar", "other", "synced"] {
        if let Some(r) = roots.get(k) {
            walk(r, &mut out, &mut vec![]);
        }
    }
    Some(out)
}

/// How long the user has not touched the mouse or keyboard.
pub fn idle_ms() -> u32 {
    use windows::Win32::{System::SystemInformation::GetTickCount, UI::Input::KeyboardAndMouse::*};
    let mut l = LASTINPUTINFO { cbSize: size_of::<LASTINPUTINFO>() as u32, dwTime: 0 };
    unsafe { if GetLastInputInfo(&mut l).as_bool() { GetTickCount().wrapping_sub(l.dwTime) } else { u32::MAX } }
}

#[cfg(test)]
mod tests {
    #[test]
    fn berkas_html() {
        let raw = "<!DOCTYPE NETSCAPE-Bookmark-file-1><DL><p><DT><H3>Folder</H3><DL><p>\n<DT><A HREF=\"https://a.com/?x=1&amp;y=2\" ADD_DATE=\"1\" ICON=\"data:image/png;base64,AA\">A &lt;b&gt; &#39;é&#39; &x</A>\n<DT><a href='http://b.com/'></a><DT><A HREF=\"javascript:alert(1)\">js</A><DT><A HREF=\"place:x\">p</A>";
        let l = super::read(raw.as_bytes()).unwrap();
        let v: Vec<_> = l.iter().map(|b| (b.url.as_str(), b.title.as_str())).collect();
        assert_eq!(v, [("https://a.com/?x=1&y=2", "A <b> 'é' &x"), ("http://b.com/", "b.com")]);
        assert_eq!(l.iter().map(|b| b.folder.as_str()).collect::<Vec<_>>(), ["Folder", "Folder"]);
        let deep = "<DL><p><DT><H3 PERSONAL_TOOLBAR_FOLDER=\"true\">Bar</H3><DL><p><DT><A HREF=\"http://a\">a</A><DT><H3>K &amp; L</H3><DL><p><DT><H3>M</H3>\n<DL><p><DT><A HREF=\"http://b\">b</A></DL><p><DT><A HREF=\"http://c\">c</A></DL><p><DT><A HREF=\"http://d\">d</A></DL></DL>";
        let d = super::read(deep.as_bytes()).unwrap();
        let f: Vec<_> = d.iter().map(|b| (b.title.as_str(), b.folder.as_str())).collect();
        assert_eq!(f, [("a", ""), ("b", "K & L / M"), ("c", "K & L"), ("d", "")]);
        let r = super::read(super::to_html(&d).as_bytes()).unwrap();
        assert_eq!(r.iter().map(|b| (b.title.as_str(), b.folder.as_str())).collect::<Vec<_>>(), f);
        // An export reads back exactly the same.
        let again = super::read(super::to_html(&l).as_bytes()).unwrap();
        assert_eq!(again.iter().map(|b| (b.url.as_str(), b.title.as_str())).collect::<Vec<_>>(), v);
        assert!(super::read(b"bukan bookmark").is_none());
        assert!(super::read(b"<dt><a href=\"http://x").unwrap().is_empty());
    }

    #[test]
    fn bookmark_chrome() {
        let raw = br#"{"roots":{"other":{"children":[{"name":"C","url":"https://c.id/"}]},
            "bookmark_bar":{"children":[{"name":"A","url":"https://a.id/"},{"name":"F","children":[{"name":"","url":"http://b.id/x"},
            {"name":"js","url":"javascript:alert(1)"}]}]}}}"#;
        let b = super::read(raw).unwrap();
        assert_eq!(b.iter().map(|b| b.title.as_str()).collect::<Vec<_>>(), ["A", "b.id", "C"]);
        assert_eq!(b.iter().map(|b| b.folder.as_str()).collect::<Vec<_>>(), ["", "F", ""]);
        assert!(super::read(b"{}").is_none() && super::read(b"rusak").is_none());
    }
}
