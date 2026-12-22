mod security;
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};
use std::str::FromStr;

fn blocked(s: &str) -> bool {
    security::is_blocked_ssrf_ip(IpAddr::from_str(s).unwrap())
}

#[test]
fn ipv4_ssrf_ranges() {
    for bad in [
        "0.0.0.0",
        "0.1.2.3",
        "10.0.0.1",
        "100.64.0.1",
        "100.127.255.254",
        "127.0.0.1",
        "169.254.169.254",
        "172.16.0.1",
        "172.31.255.254",
        "192.0.0.1",
        "192.0.2.1",
        "192.168.1.1",
        "198.18.0.1",
        "198.19.255.1",
        "198.51.100.5",
        "203.0.113.9",
        "224.0.0.1",
        "240.0.0.1",
        "255.255.255.255",
    ] {
        assert!(blocked(bad), "expected {bad} to be blocked");
    }

    for good in [
        "1.1.1.1",
        "8.8.8.8",
        "93.184.216.34",
        "100.63.255.255",
        "100.128.0.1",
        "172.15.255.255",
        "172.32.0.1",
    ] {
        assert!(!blocked(good), "expected {good} to be allowed");
    }
}

#[test]
fn ipv6_ssrf_and_tunnel_bypasses() {
    for bad in [
        "::",
        "::1",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
        "::127.0.0.1",
        "64:ff9b::127.0.0.1",
        "64:ff9b::169.254.169.254",
        "64:ff9b:1::1",
        "2002:7f00:0001::1",       // 6to4 -> 127.0.0.1
        "2002:a9fe:a9fe::1",       // 6to4 -> 169.254.169.254
        "2001:0000:4136:e378::1",  // Teredo
        "2001:db8::1",             // Documentation
        "fc00::1",
        "fd00:ec2::254",           // AWS IPv6 IMDS
        "fe80::1",                 // Link-local
        "fec0::1",                 // Site-local
    ] {
        assert!(blocked(bad), "expected IPv6 {bad} to be blocked");
    }

    for good in [
        "2606:4700:4700::1111",
        "2001:4860:4860::8888",
        "::ffff:8.8.8.8",
        "64:ff9b::8.8.8.8",
        "2002:0808:0808::1",       // 6to4 -> public 8.8.8.8
    ] {
        assert!(!blocked(good), "expected IPv6 {good} to be allowed");
    }
    let _ = (Ipv4Addr::LOCALHOST, Ipv6Addr::LOCALHOST);
}

#[test]
fn git_ref_and_env_validation() {
    for bad in [
        "",
        "   ",
        "--upload-pack=sh",
        "-x",
        "main..dev",
        "HEAD@{1}",
        "foo/bar.lock",
        "/leading",
        "trailing/",
        "a\\b",
        "foo;rm",
        "feat`id`",
        "bad^ref",
        "bad~1",
    ] {
        assert!(security::validate_git_ref_name(bad).is_err(), "expected ref '{bad}' rejected");
    }
    for good in ["main", "feature/foo-bar_1.2", "v0.35.0+gfx1030"] {
        assert!(security::validate_git_ref_name(good).is_ok(), "expected ref '{good}' allowed");
    }

    assert!(security::is_blocked_child_env("  burl_token "));
    assert!(security::is_blocked_child_env("ld_preload"));
    assert!(security::is_blocked_child_env("GIT_SSH_COMMAND"));
    assert!(!security::is_blocked_child_env("RUST_LOG"));
}
