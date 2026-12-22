mod ratelimit;
use ratelimit::*;
use std::time::{Duration, Instant};

#[test]
fn record_failure_enforces_max_keys_and_evicts_expired() {
    let limiter = RateLimiter::with_max_keys(3);
    let t0 = Instant::now();
    assert_eq!(limiter.record_failure("k1", t0), None);
    assert_eq!(limiter.record_failure("k2", t0), None);
    assert_eq!(limiter.record_failure("k3", t0), None);
    assert_eq!(limiter.active_key_count(t0), 3);

    // 4th distinct key at t0 must fail-open without exceeding capacity
    for _ in 0..FAILURE_LIMIT + 2 {
        assert_eq!(limiter.record_failure("k4", t0), None);
    }
    assert_eq!(limiter.active_key_count(t0), 3);

    // After window expires, inserting k4 evicts expired entries and tracks k4
    let t1 = t0 + FAILURE_WINDOW + Duration::from_secs(5);
    assert_eq!(limiter.record_failure("k4", t1), None);
    assert_eq!(limiter.active_key_count(t1), 1);
}

#[test]
fn post_lockout_first_failure_does_not_immediately_relock() {
    let limiter = RateLimiter::new();
    let t0 = Instant::now();
    for _ in 0..FAILURE_LIMIT - 1 {
        assert_eq!(limiter.record_failure("u", t0), None);
    }
    // 5th failure at t0 + 10s locks until t0 + 70s (while window_start is t0)
    let t_lock = t0 + Duration::from_secs(10);
    assert_eq!(limiter.record_failure("u", t_lock), Some(LOCKOUT.as_secs()));
    assert!(limiter.check_lockout("u", t_lock + Duration::from_secs(59)).is_some());

    // Even if lockout happened right at t0 (so window & lockout both expire at t0+60s),
    // test case where lockout expires at t0 + 70s, and suppose a 5th failure occurs at t0+5s -> locked until t0+65s.
    // Better yet: test LOCKOUT < FAILURE_WINDOW scenario OR test at exact lockout expiry when count was already >= FAILURE_LIMIT:
    let t_exp = t_lock + LOCKOUT;
    assert_eq!(limiter.check_lockout("u", t_exp), None);
    // First failure after lockout expires must start a fresh count=1, NOT lock immediately!
    assert_eq!(limiter.record_failure("u", t_exp), None);
    assert_eq!(limiter.check_lockout("u", t_exp + Duration::from_secs(1)), None);
}

#[test]
fn non_monotonic_timestamps_do_not_panic() {
    let limiter = RateLimiter::new();
    let t_later = Instant::now() + Duration::from_secs(10);
    let t_earlier = t_later - Duration::from_secs(5);
    let _ = limiter.record_failure("a", t_later);
    let _ = limiter.record_failure("a", t_earlier);
    let _ = limiter.acquire_request("b", t_later);
    let _ = limiter.acquire_request("b", t_earlier);
    let _ = limiter.prune_expired(t_earlier);
    assert!(limiter.active_key_count(t_earlier) >= 2);
}

#[test]
fn prune_expired_and_active_key_count() {
    let limiter = RateLimiter::new();
    let t0 = Instant::now();
    limiter.acquire_request("req1", t0);
    limiter.acquire_request("req2", t0);
    for _ in 0..FAILURE_LIMIT {
        limiter.record_failure("locked", t0 + Duration::from_secs(30));
    }
    assert_eq!(limiter.active_key_count(t0 + Duration::from_secs(30)), 3);

    // At t0 + 65s: req1 & req2 expired, "locked" is still locked until t0 + 90s
    let t1 = t0 + Duration::from_secs(65);
    assert_eq!(limiter.active_key_count(t1), 1);
    let removed = limiter.prune_expired(t1);
    assert_eq!(removed, 2);
    assert_eq!(limiter.active_key_count(t1), 1);
    assert!(limiter.check_lockout("locked", t1).is_some());

    // At t0 + 100s: locked also expired
    let t2 = t0 + Duration::from_secs(100);
    assert_eq!(limiter.active_key_count(t2), 0);
    assert_eq!(limiter.prune_expired(t2), 1);
}
