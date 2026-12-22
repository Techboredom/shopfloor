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

impl WindowState {
    fn is_active(&self, now: Instant) -> bool {
        let max_win = FAILURE_WINDOW.max(REQUEST_WINDOW);
        let in_window = self
            .window_start
            .map(|t| now.saturating_duration_since(t) < max_win)
            .unwrap_or(false);
        let is_locked = self.locked_until.map(|t| t > now).unwrap_or(false);
        in_window || is_locked
    }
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
            Some(locked_until.saturating_duration_since(now).as_secs().max(1))
        } else {
            None
        }
    }

    pub fn record_failure(&self, key: &str, now: Instant) -> Option<u64> {
        let mut map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        if !map.contains_key(key) && map.len() >= self.max_keys {
            map.retain(|_, state| state.is_active(now));
            if map.len() >= self.max_keys {
                return None;
            }
        }
        let state = map.entry(key.to_string()).or_default();
        if let Some(until) = state.locked_until {
            if until <= now {
                state.locked_until = None;
                state.count = 0;
                state.window_start = Some(now);
            }
        }
        if state
            .window_start
            .map(|t| now.saturating_duration_since(t) >= FAILURE_WINDOW)
            .unwrap_or(true)
        {
            state.count = 0;
            state.window_start = Some(now);
        }
        state.count = state.count.saturating_add(1);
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
            map.retain(|_, state| state.is_active(now));
            if map.len() >= self.max_keys {
                return None;
            }
        }
        let state = map.entry(key.to_string()).or_default();
        if state
            .window_start
            .map(|t| now.saturating_duration_since(t) >= REQUEST_WINDOW)
            .unwrap_or(true)
        {
            state.count = 0;
            state.window_start = Some(now);
        }
        state.count = state.count.saturating_add(1);
        let retry_after = state
            .window_start
            .map(|t| {
                let elapsed = now.saturating_duration_since(t);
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

    pub fn prune_expired(&self, now: Instant) -> usize {
        let mut map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        let before = map.len();
        map.retain(|_, state| state.is_active(now));
        before - map.len()
    }

    pub fn active_key_count(&self, now: Instant) -> usize {
        let map = self.inner.lock().unwrap_or_else(|p| p.into_inner());
        map.values().filter(|s| s.is_active(now)).count()
    }
}
