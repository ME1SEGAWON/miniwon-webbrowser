//! Only shared HTTP and hash helpers. No application account or OAuth support.
use std::ffi::c_void;
use windows::core::{w, HSTRING, PCWSTR};
use windows::Win32::Networking::WinHttp::*;
use windows::Win32::Security::Cryptography::*;
pub fn sha256(s: &[u8]) -> [u8; 32] {
    let mut out = [0u8; 32];
    let _ = unsafe { BCryptHash(BCRYPT_SHA256_ALG_HANDLE, None, s, &mut out) };
    out
}

struct H(*mut c_void);
impl Drop for H {
    fn drop(&mut self) {
        if !self.0.is_null() {
            let _ = unsafe { WinHttpCloseHandle(self.0) };
        }
    }
}

pub fn http(method: &str, url: &str, headers: &str, body: &[u8]) -> Result<Vec<u8>, String> {
    http_max(method, url, headers, body, 20_000_000)
}

pub fn http_max(method: &str, url: &str, headers: &str, body: &[u8], max: usize) -> Result<Vec<u8>, String> {
    let (scheme, rest) = url.split_once("://").ok_or("alamat")?;
    let (host, path) = rest.split_at(rest.find('/').unwrap_or(rest.len()));
    let tls = scheme == "https";
    let (host, port) = match host.split_once(':') {
        Some((h, p)) => (h, p.parse().map_err(|_| "port")?),
        None => (host, if tls { 443 } else { 80 }),
    };
    let e = |e: windows::core::Error| e.to_string();
    unsafe {
        let s = H(WinHttpOpen(w!("Miniwon"), WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, PCWSTR::null(), PCWSTR::null(), 0));
        let _ = WinHttpSetTimeouts(s.0, 10_000, 10_000, 15_000, 15_000);
        let c = H(WinHttpConnect(s.0, &HSTRING::from(host), port, 0));
        let flags = if tls { WINHTTP_FLAG_SECURE } else { WINHTTP_OPEN_REQUEST_FLAGS(0) };
        let r = H(WinHttpOpenRequest(
            c.0, &HSTRING::from(method), &HSTRING::from(if path.is_empty() { "/" } else { path }),
            PCWSTR::null(), PCWSTR::null(), std::ptr::null(), flags,
        ));
        if r.0.is_null() {
            return Err("koneksi".into());
        }
        let h: Vec<u16> = headers.encode_utf16().collect();
        let data = (!body.is_empty()).then_some(body.as_ptr() as *const c_void);
        WinHttpSendRequest(r.0, (!h.is_empty()).then_some(&h[..]), data, body.len() as u32, body.len() as u32, 0).map_err(e)?;
        WinHttpReceiveResponse(r.0, std::ptr::null_mut()).map_err(e)?;
        let (mut code, mut n) = (0u32, 4u32);
        WinHttpQueryHeaders(
            r.0, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, PCWSTR::null(),
            Some(&mut code as *mut _ as *mut _), &mut n, std::ptr::null_mut(),
        )
        .map_err(e)?;
        let mut out = Vec::new();
        let mut buf = [0u8; 8192];
        loop {
            let mut got = 0;
            WinHttpReadData(r.0, buf.as_mut_ptr() as *mut _, buf.len() as u32, &mut got).map_err(e)?;
            if got == 0 {
                break;
            }
            out.extend_from_slice(&buf[..got as usize]);
            if out.len() > max {
                return Err("jawaban terlalu besar".into());
            }
        }
        if code != 200 {
            return Err(format!("HTTP {code}"));
        }
        Ok(out)
    }
}

