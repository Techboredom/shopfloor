// Adapted from Paddock/src/ratelimit.rs
use std::collections::HashMap;
use std::sync::Mutex;
use std::time::{Duration, Instant};

pub const FAILURE_LIMIT: u32 = 5;
pub const FAILURE_WINDOW: Duration = Duration::from_secs(60);
pub const LOCKOUT: Duration = Duration::from_secs(60);
pub const REQUEST_RATE: u32 = 30;
pub const REQUEST_WINDOW: Duration = Duration::from_secs(60);
pub const DEFAULT_MAX_KEYS: usize = 10_000;

#[derive(Debug, Default)]
struct WindowState {
    count: u32,
    window_start: Option<Instant>,
    locked_until: Option<Instant>,
}

pub struct RateLimiter {
    inner: Mutex<HashMap<String, WindowState>>,
    max_keys: usize,
}

impl Default for RateLimiter {
    fn default() -> Self {
        Self::new()
    }
}

impl RateLimiter {
    pub fn new() -> Self {
        Self::with_max_keys(DEFAULT_MAX_KEYS)
    }

    pub fn with_max_keys(max_keys: usize) -> Self {
        Self {
            inner: Mutex::new(HashMap::new()),
            max_keys: max_keys.max(1),
        }
    }

    pub fn check_lockout(&self, key: &str, now: Instant) -> Option<u64> {
        let map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        let state = map.get(key)?;
        let locked_until = state.locked_until?;
        if locked_until > now {
            Some(locked_until.duration_since(now).as_secs().max(1))
        } else {
            None
        }
    }

    pub fn record_failure(&self, key: &str, now: Instant) -> Option<u64> {
        let mut map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        // BUG 1: does not enforce self.max_keys bound!
        let state = map.entry(key.to_string()).or_default();
        // BUG 2: panics if now < t via duration_since; BUG 3: does not reset count after expired lockout!
        if state
            .window_start
            .map(|t| now.duration_since(t) >= FAILURE_WINDOW)
            .unwrap_or(true)
        {
            state.count = 0;
            state.window_start = Some(now);
        }
        state.count += 1;
        if state.count >= FAILURE_LIMIT {
            state.locked_until = Some(now + LOCKOUT);
            return Some(LOCKOUT.as_secs());
        }
        None
    }

    pub fn reset(&self, key: &str) {
        let mut map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        map.remove(key);
    }

    pub fn acquire_request(&self, key: &str, now: Instant) -> Option<u64> {
        let mut map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        if !map.contains_key(key) && map.len() >= self.max_keys {
            map.retain(|_, state| {
                state
                    .window_start
                    .map(|t| now.duration_since(t) < REQUEST_WINDOW)
                    .unwrap_or(false)
                    || state.locked_until.map(|t| t > now).unwrap_or(false)
            });
            if map.len() >= self.max_keys {
                return None;
            }
        }
        let state = map.entry(key.to_string()).or_default();
        if state
            .window_start
            .map(|t| now.duration_since(t) >= REQUEST_WINDOW)
            .unwrap_or(true)
        {
            state.count = 0;
            state.window_start = Some(now);
        }
        state.count = state.count.saturating_add(1);
        let retry_after = state
            .window_start
            .map(|t| {
                let elapsed = now.duration_since(t);
                let remaining = REQUEST_WINDOW.saturating_sub(elapsed);
                remaining.as_secs().max(1)
            })
            .unwrap_or(1);
        if state.count > REQUEST_RATE {
            Some(retry_after)
        } else {
            None
        }
    }

    pub fn prune_expired(&self, _now: Instant) -> usize {
        0  // TODO: implement
    }

    pub fn active_key_count(&self, _now: Instant) -> usize {
        0  // TODO: implement
    }
}
