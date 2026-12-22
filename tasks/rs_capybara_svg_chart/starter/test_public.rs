mod chart;
use chart::*;

#[test]
fn basic_empty_and_ticks() {
    let axis = Axis { days: 7.0, labels: vec![] };
    assert!(lines(&[Series { points: vec![] }], &[], &axis).contains("Nothing logged"));
    assert_eq!(ticks(0.0, 2000.0), vec![0.0, 500.0, 1000.0, 1500.0, 2000.0]);
}
