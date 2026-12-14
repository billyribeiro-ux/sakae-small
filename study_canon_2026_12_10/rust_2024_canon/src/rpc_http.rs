use bytes::Bytes;
use prost::Message;
use reqwest::Client;
use serde::Serialize;
use tonic::Status;
use tonic_prost::ProstCodec;

/// Prost 0.14 + Tonic 0.14 + `tonic-prost` 0.14 separated codec layer.
#[derive(Clone, PartialEq, Message)]
pub struct HeartbeatReply {
    #[prost(string, tag = "1")]
    pub node_id: String,
    #[prost(uint64, tag = "2")]
    pub sequence: u64,
}

pub fn new_heartbeat_codec() -> ProstCodec<HeartbeatReply, HeartbeatReply> {
    ProstCodec::default()
}

pub fn encode_heartbeat(node_id: &str, sequence: u64) -> Result<Bytes, Status> {
    if node_id.trim().is_empty() {
        return Err(Status::invalid_argument("node_id must not be empty"));
    }
    let msg = HeartbeatReply {
        node_id: node_id.to_owned(),
        sequence,
    };
    Ok(Bytes::from(msg.encode_to_vec()))
}

#[derive(Debug, Serialize)]
pub struct SearchFilter<'a> {
    pub q: &'a str,
    pub limit: u16,
}

/// Reqwest 0.13: `query` and `form` require explicit Cargo features (`features = ["json", "query", "form"]`).
pub fn build_query_and_form_requests(
    client: &Client,
    base_url: &str,
    filter: &SearchFilter<'_>,
) -> Result<(reqwest::Request, reqwest::Request), reqwest::Error> {
    let get_req = client
        .get(format!("{base_url}/search"))
        .query(filter)
        .build()?;
    let post_req = client
        .post(format!("{base_url}/submit"))
        .form(filter)
        .build()?;
    Ok((get_req, post_req))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tonic_prost_and_reqwest_013_builders_work() -> Result<(), Box<dyn std::error::Error>> {
        let _codec = new_heartbeat_codec();
        let encoded = encode_heartbeat("edge-01", 7)?;
        let decoded = HeartbeatReply::decode(encoded)?;
        assert_eq!(decoded.node_id, "edge-01");
        assert_eq!(decoded.sequence, 7);

        let client = Client::new();
        let (get_req, post_req) = build_query_and_form_requests(
            &client,
            "https://api.example.test",
            &SearchFilter { q: "svelte", limit: 20 },
        )?;
        assert_eq!(get_req.url().query(), Some("q=svelte&limit=20"));
        assert!(post_req.body().is_some());
        Ok(())
    }
}
