// Adapted from BurlIDE/crates/burl-core/src/security.rs
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};

pub const CONTROL_PLANE_SECRET_ENVS: &[&str] = &[
    "BURL_TOKEN",
    "BURL_DATABASE_URL",
    "BURL_WEBHOOK_SECRET",
    "POSTGRES_PASSWORD",
    "BURL_ENCRYPTION_KEY",
    "BURL_S3_SECRET_KEY",
    "BURL_WORKER_TOKEN",
];

pub const DANGEROUS_CHILD_ENV_VARS: &[&str] = &[
    "LD_PRELOAD",
    "LD_LIBRARY_PATH",
    "LD_AUDIT",
    "DYLD_INSERT_LIBRARIES",
    "BASH_ENV",
    "ENV",
    "GIT_SSH_COMMAND",
    "GIT_ASKPASS",
    "NODE_OPTIONS",
    "PYTHONSTARTUP",
    "PYTHONPATH",
];

pub fn is_blocked_child_env(key: &str) -> bool {
    let k = key.trim();
    CONTROL_PLANE_SECRET_ENVS
        .iter()
        .any(|s| s.eq_ignore_ascii_case(k))
        || DANGEROUS_CHILD_ENV_VARS
            .iter()
            .any(|b| b.eq_ignore_ascii_case(k))
}

pub fn validate_git_ref_name(input: &str) -> Result<(), String> {
    let s = input.trim();
    if s.is_empty() {
        return Err("git reference cannot be empty".to_string());
    }
    if s.starts_with('-') {
        return Err(format!("invalid git reference '{s}': cannot start with '-'"));
    }
    if s.contains("..")
        || s.contains("@{")
        || s.contains('\\')
        || s.ends_with('/')
        || s.ends_with(".lock")
        || s.starts_with('/')
    {
        return Err(format!("invalid git reference '{s}'"));
    }
    if s.chars().any(|c| {
        c.is_control()
            || c.is_whitespace()
            || matches!(
                c,
                '~' | '^' | ':' | '?' | '*' | '[' | '\'' | '"' | ';' | '`'
            )
    }) {
        return Err(format!("invalid characters in git reference '{s}'"));
    }
    Ok(())
}

pub fn is_blocked_ssrf_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => is_blocked_ssrf_v4(v4),
        IpAddr::V6(v6) => is_blocked_ssrf_v6(v6),
    }
}

pub fn is_blocked_ssrf_v4(ip: Ipv4Addr) -> bool {
    let [a, b, c, _d] = ip.octets();
    a == 0
        || a == 10
        || (a == 100 && (64..=127).contains(&b))
        || a == 127
        || (a == 169 && b == 254)
        || (a == 172 && (16..=31).contains(&b))
        || (a == 192 && b == 0 && c == 0)
        || (a == 192 && b == 0 && c == 2)
        || (a == 192 && b == 168)
        || (a == 198 && (18..=19).contains(&b))
        || (a == 198 && b == 51 && c == 100)
        || (a == 203 && b == 0 && c == 113)
        || a >= 224
}

pub fn is_blocked_ssrf_v6(ip: Ipv6Addr) -> bool {
    if let Some(v4) = ip.to_ipv4_mapped() {
        return is_blocked_ssrf_v4(v4);
    }
    let segs = ip.segments();
    if ip.is_unspecified() || ip.is_loopback() || ip.is_multicast() {
        return true;
    }
    if segs[0] == 0 && segs[1] == 0 && segs[2] == 0 && segs[3] == 0 && segs[4] == 0 && segs[5] == 0 {
        let embedded = Ipv4Addr::new(
            (segs[6] >> 8) as u8,
            (segs[6] & 0xff) as u8,
            (segs[7] >> 8) as u8,
            (segs[7] & 0xff) as u8,
        );
        return is_blocked_ssrf_v4(embedded);
    }
    if segs[0] == 0x0064 && segs[1] == 0xff9b {
        if segs[2] == 0 && segs[3] == 0 && segs[4] == 0 && segs[5] == 0 {
            let embedded = Ipv4Addr::new(
                (segs[6] >> 8) as u8,
                (segs[6] & 0xff) as u8,
                (segs[7] >> 8) as u8,
                (segs[7] & 0xff) as u8,
            );
            return is_blocked_ssrf_v4(embedded);
        }
        if segs[2] == 1 {
            return true;
        }
    }
    if segs[0] == 0x2002 {
        let embedded = Ipv4Addr::new(
            (segs[1] >> 8) as u8,
            (segs[1] & 0xff) as u8,
            (segs[2] >> 8) as u8,
            (segs[2] & 0xff) as u8,
        );
        return is_blocked_ssrf_v4(embedded);
    }
    if segs[0] == 0x2001 && segs[1] == 0x0000 {
        return true;
    }
    if segs[0] == 0x2001 && segs[1] == 0x0db8 {
        return true;
    }
    if (segs[0] & 0xfe00) == 0xfc00 {
        return true;
    }
    if (segs[0] & 0xffc0) == 0xfe80 {
        return true;
    }
    if (segs[0] & 0xffc0) == 0xfec0 {
        return true;
    }
    false
}
