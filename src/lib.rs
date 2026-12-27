use serde_json::Value;
use std::io::BufRead;

pub type ErrBox = Box<dyn std::error::Error>;

/// A conjunction of exact scalar string comparisons. Missing and null never match.
pub struct Feature(Vec<(String, String)>);
impl Feature {
    pub fn parse(v: &Value) -> Result<Self, ErrBox> {
        let mut pairs = Vec::new();
        for (k, v) in v.as_object().ok_or("expected predicate object")? {
            if !["container_name", "message", "mark"].contains(&k.as_str()) {
                return Err("unsupported field".into());
            }
            let s = v.as_str().ok_or("expected literal string")?;
            if s.is_empty() || !s.bytes().all(|b| b.is_ascii_alphanumeric() || b" _-".contains(&b)) {
                return Err("unsupported literal".into());
            }
            pairs.push((k.clone(), s.to_owned()));
        }
        if pairs.is_empty() { return Err("empty predicate".into()); }
        Ok(Self(pairs))
    }
    pub fn matches(&self, row: &Value) -> bool {
        self.0.iter().all(|(k,v)| row.get(k).and_then(Value::as_str) == Some(v.as_str()))
    }
}
pub fn aggregate(reader: impl BufRead, predicates: &[Feature]) -> Result<Vec<u64>, ErrBox> {
    let mut counts = vec![0; predicates.len()];
    for line in reader.lines() {
        let row: Value = serde_json::from_str(&line?)?;
        if !row.is_object() { return Err("invalid projected row".into()); }
        for (n,p) in counts.iter_mut().zip(predicates) { *n += p.matches(&row) as u64; }
    }
    Ok(counts)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    #[test]
    fn counts_overlapping_predicates_and_duplicates() {
        let p = [json!({"message":"x"}),json!({"message":"x","container_name":"a"})]
            .iter().map(Feature::parse).collect::<Result<Vec<_>,_>>().unwrap();
        let rows=b"{\"message\":\"x\",\"container_name\":\"a\"}\n{\"message\":\"x\",\"container_name\":\"a\"}\n{\"message\":null}\n{}\n";
        assert_eq!(aggregate(&rows[..],&p).unwrap(),[2,2]);
    }
    #[test]
    fn refuses_unsupported_or_truncated() {
        assert!(Feature::parse(&json!({"message":"a*"})).is_err());
        assert!(aggregate(&b"{\"message\":"[..],&[]).is_err());
    }
}
