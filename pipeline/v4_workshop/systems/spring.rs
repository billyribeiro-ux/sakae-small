#![forbid(unsafe_code)]
/// Analytic critically damped spring. Time in seconds and velocity in units per second.
pub fn advance(x: f64, velocity: f64, goal: f64, omega: f64, dt: f64) -> Option<(f64,f64)> {
    if ![x,velocity,goal,omega,dt].into_iter().all(f64::is_finite) || dt < 0. || omega <= 0. {
        return None;
    }
    if dt == 0. { return Some((x,velocity)); }
    let decay = (-omega*dt).exp();
    let offset = x-goal;
    let a = velocity+omega*offset;
    let y = goal+(offset+a*dt)*decay;
    let v = (velocity-omega*a*dt)*decay;
    (y.is_finite() && v.is_finite()).then_some((y,v))
}
#[test]
fn independent_of_refresh_rate() {
    let half = advance(2.,1.,8.,10.,0.05);
    let two = half.and_then(|(x,v)| advance(x,v,8.,10.,0.05));
    let one = advance(2.,1.,8.,10.,0.1);
    assert!(two.zip(one).is_some_and(|((x,v),(y,w))|
        (x-y).abs()<1e-10 && (v-w).abs()<1e-10 && y>2. && y<8.));
}
#[test]
fn invalid_time() {
    assert!(advance(0.,0.,1.,5.,-0.2).is_none());
    assert!(advance(0.,0.,1.,0.,0.2).is_none());
    assert_eq!(advance(9.,3.,5.,2.,0.),Some((9.,3.)));
}
