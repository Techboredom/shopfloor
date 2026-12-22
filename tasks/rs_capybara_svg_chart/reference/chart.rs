// Adapted from capybara/src/chart.rs
use std::fmt::Write;

const W: f64 = 520.0;
const H: f64 = 230.0;
const LEFT: f64 = 40.0;
const RIGHT: f64 = 10.0;
const TOP: f64 = 14.0;
const BOTTOM: f64 = 24.0;

pub struct Series {
    pub points: Vec<(f64, f64, String)>,
}

pub struct Guide {
    pub value: f64,
    pub label: String,
}

pub struct Axis {
    pub days: f64,
    pub labels: Vec<(f64, String)>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Past {
    Over,
    Done,
}

pub fn lines(series: &[Series], guides: &[Guide], axis: &Axis) -> String {
    let values = series
        .iter()
        .flat_map(|s| s.points.iter().filter(|p| p.0.is_finite() && p.1.is_finite()).map(|p| p.1))
        .chain(guides.iter().filter(|g| g.value.is_finite()).map(|g| g.value));
    let Some((lo, hi)) = range(values, false) else {
        return empty();
    };
    let frame = Frame::new(lo, hi, axis.days);
    let mut svg = frame.open(axis);
    for (i, s) in series.iter().enumerate() {
        let valid: Vec<&(f64, f64, String)> = s
            .points
            .iter()
            .filter(|(x, y, _)| x.is_finite() && y.is_finite())
            .collect();
        if valid.len() > 1 {
            let path: Vec<String> = valid
                .iter()
                .map(|(x, y, _)| format!("{:.1},{:.1}", frame.x(*x), frame.y(*y)))
                .collect();
            let _ = write!(svg, r#"<polyline class="line s{i}" points="{}"/>"#, path.join(" "));
        }
        for (x, y, tip) in valid {
            let _ = write!(
                svg,
                r#"<circle class="dot s{i}" cx="{:.1}" cy="{:.1}" r="3.5"><title>{}</title></circle>"#,
                frame.x(*x),
                frame.y(*y),
                esc(tip)
            );
        }
    }
    frame.guides(&mut svg, guides);
    svg.push_str("</svg>");
    svg
}

pub fn bars(
    days: &[(f64, Option<f64>, String)],
    goal: Option<&Guide>,
    past: Past,
    axis: &Axis,
) -> String {
    let valid_goal = goal.filter(|g| g.value.is_finite());
    let values = days
        .iter()
        .filter(|d| d.0.is_finite())
        .filter_map(|d| d.1.filter(|v| v.is_finite()))
        .chain(valid_goal.map(|g| g.value));
    let Some((_, hi)) = range(values, true) else {
        return empty();
    };
    let frame = Frame::new(0.0, hi, axis.days);
    let mut svg = frame.open(axis);
    let width = ((frame.x(1.0) - frame.x(0.0)) * 0.7).max(1.5);
    for (x, value, tip) in days {
        if !x.is_finite() {
            continue;
        }
        let Some(value) = value.filter(|v| v.is_finite()) else {
            continue;
        };
        let top = frame.y(value);
        let class = match (valid_goal.is_some_and(|g| value >= g.value), past) {
            (false, _) => "",
            (true, Past::Over) => " over",
            (true, Past::Done) => " done",
        };
        let _ = write!(
            svg,
            r#"<rect class="bar s0{class}" x="{:.1}" y="{:.1}" width="{:.1}" height="{:.1}"><title>{}</title></rect>"#,
            frame.x(*x + 0.5) - width / 2.0,
            top,
            width,
            (frame.y(0.0) - top).max(0.0),
            esc(tip)
        );
    }
    frame.guides(&mut svg, valid_goal.map(std::slice::from_ref).unwrap_or(&[]));
    svg.push_str("</svg>");
    svg
}

fn empty() -> String {
    r#"<p class="muted">Nothing logged in this period.</p>"#.to_string()
}

struct Frame {
    lo: f64,
    hi: f64,
    days: f64,
    ticks: Vec<f64>,
}

impl Frame {
    fn new(lo: f64, hi: f64, days: f64) -> Frame {
        let ticks = ticks(lo, hi);
        let lo = lo.min(*ticks.first().unwrap_or(&lo));
        let hi = hi.max(*ticks.last().unwrap_or(&hi));
        Frame {
            lo,
            hi,
            days: days.max(1.0),
            ticks,
        }
    }

    fn x(&self, x: f64) -> f64 {
        LEFT + x / self.days * (W - LEFT - RIGHT)
    }

    fn y(&self, y: f64) -> f64 {
        let span = (self.hi - self.lo).max(f64::EPSILON);
        TOP + (self.hi - y) / span * (H - TOP - BOTTOM)
    }

    fn open(&self, axis: &Axis) -> String {
        let mut svg = format!(r#"<svg class="chart" viewBox="0 0 {W} {H}" role="img">"#);
        for t in &self.ticks {
            let y = self.y(*t);
            let _ = write!(
                svg,
                r#"<line class="grid" x1="{LEFT}" x2="{:.1}" y1="{y:.1}" y2="{y:.1}"/><text class="tick" x="{:.1}" y="{:.1}" text-anchor="end">{}</text>"#,
                W - RIGHT,
                LEFT - 6.0,
                y + 4.0,
                number(*t)
            );
        }
        for (x, text) in &axis.labels {
            if !x.is_finite() {
                continue;
            }
            let anchor = if *x <= 0.0 {
                "start"
            } else if *x >= axis.days {
                "end"
            } else {
                "middle"
            };
            let _ = write!(
                svg,
                r#"<text class="tick" x="{:.1}" y="{:.1}" text-anchor="{anchor}">{}</text>"#,
                self.x(*x),
                H - 6.0,
                esc(text)
            );
        }
        svg
    }

    fn guides(&self, svg: &mut String, guides: &[Guide]) {
        for g in guides {
            if !g.value.is_finite() {
                continue;
            }
            let y = self.y(g.value);
            let _ = write!(
                svg,
                r#"<line class="guide" x1="{LEFT}" x2="{:.1}" y1="{y:.1}" y2="{y:.1}"/><text class="guide-label" x="{:.1}" y="{:.1}" text-anchor="end">{}</text>"#,
                W - RIGHT,
                W - RIGHT - 2.0,
                y - 4.0,
                esc(&g.label)
            );
        }
    }
}

fn range(values: impl Iterator<Item = f64>, from_zero: bool) -> Option<(f64, f64)> {
    let mut lo = f64::INFINITY;
    let mut hi = f64::NEG_INFINITY;
    for v in values {
        if !v.is_finite() {
            continue;
        }
        if v < lo {
            lo = v;
        }
        if v > hi {
            hi = v;
        }
    }
    if !lo.is_finite() || !hi.is_finite() {
        return None;
    }
    if from_zero {
        lo = 0.0;
        if hi < 0.0 {
            hi = 0.0;
        }
    }
    let pad = ((hi - lo) * 0.08).max(if hi.abs() > 10.0 { 1.0 } else { 0.5 });
    if !from_zero {
        lo -= pad;
    }
    hi += pad;
    Some((lo, hi))
}

pub fn ticks(lo: f64, hi: f64) -> Vec<f64> {
    let raw = (hi - lo) / 4.0;
    if raw <= 0.0 || !raw.is_finite() {
        return vec![lo];
    }
    let magnitude = 10f64.powf(raw.log10().floor());
    let step = [1.0, 2.0, 5.0, 10.0]
        .iter()
        .map(|m| m * magnitude)
        .find(|s| *s >= raw)
        .unwrap_or(10.0 * magnitude);
    let mut out = Vec::new();
    let mut t = (lo / step).floor() * step;
    while t <= hi + step * 0.001 {
        if t >= lo - step * 0.001 {
            out.push(t);
        }
        t += step;
    }
    out
}

fn number(v: f64) -> String {
    if (v - v.round()).abs() < 1e-9 {
        format!("{v:.0}")
    } else {
        format!("{v:.1}")
    }
}

pub fn esc(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#39;"),
            _ => out.push(ch),
        }
    }
    out
}
