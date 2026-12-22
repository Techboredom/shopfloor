mod ratelimit;
use ratelimit::*;
use std::time::{Duration, Instant};

#[test]
fn basic_lockout_and_cap() {
    let limiter = RateLimiter::new();
    let now = Instant::now();
    for _ in 1..FAILURE_LIMIT {
        assert_eq!(limiter.record_failure("k", now), None);
    }
    assert_eq!(limiter.record_failure("k", now), Some(LOCKOUT.as_secs()));
    assert!(limiter.check_lockout("k", now + Duration::from_secs(1)).is_some());
    limiter.reset("k");
    assert_eq!(limiter.check_lockout("k", now + Duration::from_secs(2)), None);
}
