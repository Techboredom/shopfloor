mod security;
use std::net::{IpAddr, Ipv4Addr};

#[test]
fn basic_private_and_public_v4() {
    assert!(security::is_blocked_ssrf_ip(IpAddr::V4(Ipv4Addr::new(127, 0, 0, 1))));
    assert!(!security::is_blocked_ssrf_ip(IpAddr::V4(Ipv4Addr::new(1, 1, 1, 1))));
    assert!(security::validate_git_ref_name("feature/my-branch").is_ok());
}
