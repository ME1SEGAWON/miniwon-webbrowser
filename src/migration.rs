//! The assistant is bundled at compile time. Do not launch a script from the
//! downloads directory or resolve python.exe from the current working directory.
use std::io::{self, Write};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Command, Stdio};

pub fn open(profile: &str) -> io::Result<()> {
    let local = std::env::var_os("LOCALAPPDATA").map(PathBuf::from)
        .ok_or_else(|| io::Error::from(io::ErrorKind::NotFound))?;
    let win = std::env::var_os("SystemRoot").map(PathBuf::from)
        .ok_or_else(|| io::Error::from(io::ErrorKind::NotFound))?;
    let python = local.join("Programs").join("Python");
    let mut choices = vec![win.join("py.exe"), python.join("Launcher").join("py.exe")];
    for version in ["315", "314", "313", "312", "311"] {
        let part = format!("Python{version}");
        choices.push(python.join(&part).join("python.exe"));
        if let Some(home) = std::env::var_os("ProgramFiles") {
            choices.push(PathBuf::from(home).join(&part).join("python.exe"));
        }
    }
    let path = choices.into_iter().find(|p| p.is_absolute() && p.is_file())
        .ok_or_else(|| io::Error::from(io::ErrorKind::NotFound))?;
    let mut cmd = Command::new(&path);
    if path.ends_with("py.exe") { cmd.arg("-3"); }
    let mut child = cmd.args(["-I", "-X", "utf8", "-", profile])
        .current_dir(win.join("System32")).stdin(Stdio::piped())
        .stdout(Stdio::null()).stderr(Stdio::null())
        .creation_flags(0x0800_0000).spawn()?;
    if let Some(mut input) = child.stdin.take() {
        input.write_all(include_bytes!("../migrasi.py"))?;
    }
    std::thread::spawn(move || { let _ = child.wait(); });
    Ok(())
}

#[cfg(test)]
mod tests {
    use crate::store::{Bookmark, Session, Settings, Visit};

    #[test]
    fn imported_profile_deserializes() {
        let mark: Bookmark = serde_json::from_str(r#"{"url":"https://example.org","title":"Artikel","folder":"Kelas / Miniwon Tabs"}"#).unwrap();
        assert_eq!(mark.folder, "Kelas / Miniwon Tabs");
        let visit: Visit = serde_json::from_str(r#"{"url":"https://example.org","title":"Home","time":500}"#).unwrap();
        assert_eq!(visit.time, 500);
        let session: Session = serde_json::from_str(r#"{"tabs":[{"url":"madify://home","title":"Miniwon","pinned":false},{"url":"https://example.org","title":"Artikel","pinned":false}],"active":0}"#).unwrap();
        assert_eq!(session.tabs[session.active].url, "madify://home");
        assert_eq!(session.tabs[1].url, mark.url);
        let settings: Settings = serde_json::from_str(r#"{"lang":1,"dns":3,"ask_dl":true,"updates":false,"drive_sync":false,"restore":true,"adblock":true,"welcomed":true}"#).unwrap();
        assert!(settings.restore && settings.welcomed && settings.ask_dl && settings.adblock);
        assert!(!settings.updates && !settings.drive_sync);
    }
}
