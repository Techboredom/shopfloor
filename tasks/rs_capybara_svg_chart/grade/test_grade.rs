mod chart;
use chart::*;

#[test]
fn xml_escaping_all_five_chars_no_double_escape() {
    let out = esc(r#"a & b <script>"x"</script> 'y'"#);
    assert!(out.contains("a &amp; b"));
    assert!(out.contains("&lt;script&gt;"));
    assert!(out.contains("&quot;x&quot;"));
    assert!(out.contains("&#39;y&#39;") || out.contains("&apos;y&apos;"));
    assert!(!out.contains("&amp;lt;"), "must not double-escape &");
    assert!(!out.contains("<script>"));
}

#[test]
fn non_finite_values_ignored_and_all_nan_is_empty() {
    let axis = Axis { days: 5.0, labels: vec![(0.0, "Mon & Tue".into())] };
    let all_bad = lines(
        &[Series { points: vec![(0.0, f64::NAN, "a".into()), (1.0, f64::INFINITY, "b".into())] }],
        &[Guide { value: f64::NEG_INFINITY, label: "g".into() }],
        &axis,
    );
    assert!(all_bad.contains("Nothing logged"));

    let mixed = lines(
        &[Series {
            points: vec![
                (0.0, 100.0, "ok <1>".into()),
                (1.0, f64::NAN, "bad".into()),
                (2.0, 100.0, "ok <2>".into()),
                (f64::INFINITY, 100.0, "badx".into()),
            ],
        }],
        &[],
        &axis,
    );
    assert!(mixed.contains("<svg"));
    assert!(!mixed.contains("NaN"), "SVG must not contain NaN: {mixed}");
    assert!(!mixed.contains("inf"), "SVG must not contain inf: {mixed}");
    assert_eq!(mixed.matches("<circle").count(), 2);
    assert!(mixed.contains("<polyline"));
    assert!(mixed.contains("ok &lt;1&gt;"));
    assert!(mixed.contains("Mon &amp; Tue"));
}

#[test]
fn bars_goal_classes_and_nan_skip() {
    let axis = Axis { days: 3.0, labels: vec![] };
    let goal = Guide { value: 2000.0, label: "Goal <2k>".into() };
    let days = vec![
        (0.0, Some(1800.0), "low".into()),
        (1.0, Some(2000.0), "exact".into()),
        (2.0, Some(f64::NAN), "nan".into()),
        (2.5, None, "gap".into()),
    ];

    let over_svg = bars(&days, Some(&goal), Past::Over, &axis);
    assert!(!over_svg.contains("NaN"));
    assert_eq!(over_svg.matches("<rect").count(), 2);
    assert_eq!(over_svg.matches("bar s0 over").count(), 1);
    assert!(over_svg.contains("Goal &lt;2k&gt;"));

    let done_svg = bars(&days, Some(&goal), Past::Done, &axis);
    assert_eq!(done_svg.matches("bar s0 done").count(), 1);
}
