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
    // BUG: case-sensitive and does not trim or check DANGEROUS_CHILD_ENV_VARS
    CONTROL_PLANE_SECRET_ENVS.contains(&key)
}

pub fn validate_git_ref_name(input: &str) -> Result<(), String> {
    let s = input.trim();
    if s.is_empty() {
        return Err("git reference cannot be empty".to_string());
    }
    // BUG: misses leading '-', '..', '@{', '.lock', leading/trailing '/', shell chars
    if s.contains(' ') {
        return Err("invalid whitespace".to_string());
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
    let [a, b, _c, _d] = ip.octets();
    // BUG: misses 0/8, CGNAT 100.64/10, 169.254/16 IMDS, TEST-NETs, benchmarking, multicast/reserved
    a == 10 || a == 127 || (a == 172 && (16..=31).contains(&b)) || (a == 192 && b == 168)
}

pub fn is_blocked_ssrf_v6(ip: Ipv6Addr) -> bool {
    // BUG: misses IPv4-mapped, IPv4-compatible, NAT64, 6to4, Teredo, ULA, link-local, doc, site-local
    ip.is_unspecified() || ip.is_loopback() || ip.is_multicast()
}
