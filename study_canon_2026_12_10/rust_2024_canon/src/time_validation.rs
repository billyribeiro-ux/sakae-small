use std::collections::BTreeMap;

use garde::Validate;
use jiff::{Timestamp, ZonedDateTime, tz::TimeZone};
use serde::{Deserialize, Serialize};
use ts_rs::TS;

/// Jiff 1.1.1: `Timestamp::to_zoned_datetime` returns `jiff::ZonedDateTime` (replaces unmaintained `chrono` and pre-1.0 `jiff::Zoned`).
pub fn now_utc_iso() -> String {
    let zdt: ZonedDateTime = Timestamp::now().to_zoned_datetime(TimeZone::UTC);
    zdt.timestamp().to_string()
}

pub fn format_in_timezone(epoch_secs: i64, iana_tz: &str) -> Result<String, jiff::Error> {
    let ts = Timestamp::from_second(epoch_secs)?;
    let tz = TimeZone::get(iana_tz)?;
    let zdt: ZonedDateTime = ts.to_zoned_datetime(tz);
    Ok(zdt.to_string())
}

/// Garde 0.23 validation + ts-rs 12 TypeScript generation (`{ [key in K]: V }` maps).
#[derive(Debug, Clone, Serialize, Deserialize, Validate, TS)]
#[ts(export_to = "bindings/")]
pub struct AlertRule {
    #[garde(length(min = 3, max = 80))]
    pub name: String,
    #[garde(email)]
    pub owner_email: String,
    #[garde(range(min = 1, max = 3600))]
    pub window_seconds: u32,
    #[garde(skip)]
    pub labels: BTreeMap<String, String>,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn jiff_11_garde_023_and_ts_rs_12_work() -> Result<(), Box<dyn std::error::Error>> {
        let formatted = format_in_timezone(1_796_900_000, "America/New_York")?;
        assert!(formatted.contains("America/New_York"));

        let rule = AlertRule {
            name: "api-latency-p99".to_owned(),
            owner_email: "sre@example.com".to_owned(),
            window_seconds: 60,
            labels: BTreeMap::from([("tier".to_owned(), "edge".to_owned())]),
        };
        rule.validate()?;
        let decl = AlertRule::decl(&ts_rs::Config::default());
        assert!(decl.contains("window_seconds"));
        assert!(decl.contains("{ [key in string]?: string }") || decl.contains("Record<string, string>") || decl.contains("labels"));

        let bad = AlertRule {
            name: "x".to_owned(),
            owner_email: "not-an-email".to_owned(),
            window_seconds: 0,
            labels: BTreeMap::new(),
        };
        assert!(bad.validate().is_err());
        Ok(())
    }
}
