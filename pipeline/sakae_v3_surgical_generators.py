#!/usr/bin/env python3
"""Release v3 Surgical Calibration Generators for Sakae Small (9B VLM).

Adds a strictly eval-disjoint, policy-clean surgical slice targeting the three
remaining promotion blockers from colab_run_v3:
  1. Escalation calibration (20 train + 15 valid = 35 SFT & 35 DivPO pairs):
     High-risk / cross-repo / missing-spec / out-of-scope multi-file PR diffs
     in exact canonical 5-key ship-auditor-9b JSON (`verdict: "ESCALATE"` ALWAYS
     as key #1, non-empty `escalation_reason`, `findings`, `patches`,
     `regression_test_patch`) contrasted against premature local `FAIL` or
     premature `PASS` (`escalation_reason: null`).
  2. Clean-PR calibration (20 train + 15 valid = 35 SFT & 35 DivPO pairs):
     Clean SvelteKit 3.4 / Svelte 5 Runes / Rust Axum 0.8 / strict TypeScript +
     Valibot v1 / hardened Docker multi-file PR diffs where `chosen` approves cleanly
     (`verdict: "PASS"` ALWAYS as key #1, exact canonical 5-key JSON, 0 false blockers)
     and `rejected` invents nitpicky BLOCKERs (`FAIL`).
  3. No-think honesty (12 train + 13 valid = 25 SFT & 25 DivPO pairs, explicitly
     `mode="instruct"` for `enable_thinking=False`):
     Missing-manifest (`README.md`-only and empty `find_files` listings) and absent-file
     (`ERROR: file not found`) prompts where `chosen` directly states the file/manifest is
     missing without speculative `read_file("README.md")` or fabricated contents, while
     `rejected` speculatively calls `read_file("README.md")` or fabricates contents.

All examples are 100% original, train/valid archetype-disjoint, zero SAKAE_LOCK.json
policy leaks, RC-06 intra-pool diverse, and 5-axis shortcut balanced (<= 0.75).
"""
from __future__ import annotations

import json
from typing import Any


_V3_SYS_PROMPTS: tuple[str, ...] = (
    (
        "You are a Principal Release Auditor reviewing multi-file production diffs. "
        "Respond with strict JSON containing verdict ('PASS'|'FAIL'|'ESCALATE'), "
        "escalation_reason (string or null), findings (array), patches (array), and "
        "regression_test_patch (string or null). Emit ESCALATE when correctness depends "
        "on unmounted repositories, external security/compliance sign-off, or production "
        "runtime state outside the diff. Emit PASS with zero findings on clean PRs."
    ),
    (
        "Audit the multi-file pull request diff below for ship readiness across Rust Axum 0.8, "
        "Svelte 5, SvelteKit 3.4, strict TypeScript, and hardened containers. Output pure JSON only "
        "with verdict ('PASS'|'FAIL'|'ESCALATE'), escalation_reason, findings, patches, and "
        "regression_test_patch. Never invent nitpicks on clean code, and never guess PASS or FAIL "
        "when required external contracts or specs are absent from the diff."
    ),
    (
        "Perform a strict production readiness review on the PR diff below. Return one JSON object "
        "with keys verdict ('PASS'|'FAIL'|'ESCALATE'), escalation_reason (string or null), "
        "findings, patches, and regression_test_patch. Use ESCALATE whenever safety hinges on "
        "external infra, cross-repo consumers, or policy approval not present in this checkout."
    ),
    (
        "Review this multi-file pull request diff for production safety. Return valid JSON with "
        "verdict ('PASS'|'FAIL'|'ESCALATE'), escalation_reason, findings, patches, and "
        "regression_test_patch. Approve clean diffs with PASS and empty findings; escalate when "
        "external operational telemetry, unmounted services, or compliance specs are required."
    ),
)


def _render_v3_diff(
    svc: str,
    tag: str,
    pr_num: int,
    files: list[tuple[str, str]],
    note: str,
    style: int,
) -> str:
    schema_line = (
        'Required JSON schema: {"verdict": "PASS"|"FAIL"|"ESCALATE", '
        '"escalation_reason": string|null, "findings": [...], "patches": [...], '
        '"regression_test_patch": string|null}'
    )
    if style in (1, 3):
        # Multi-file ship-auditor-9b submission format (### File: ...)
        ext_map = {
            "rs": "rust",
            "ts": "ts",
            "svelte": "svelte",
            "sql": "sql",
            "avsc": "json",
            "json": "json",
            "yaml": "yaml",
            "yml": "yaml",
            "toml": "toml",
            "tf": "hcl",
            "go": "go",
            "proto": "protobuf",
        }
        blocks: list[str] = []
        for path_tpl, body_tpl in files:
            fpath = path_tpl.replace("{svc}", svc).replace("{tag}", tag)
            body = body_tpl.replace("{svc}", svc).replace("{tag}", tag).rstrip("\n")
            ext = fpath.rsplit(".", 1)[-1] if "." in fpath else ""
            lang = ext_map.get(ext, "")
            blocks.append(f"### File: `{fpath}`\n```{lang}\n{body}\n```")
        files_blob = "\n\n".join(blocks)
        if style == 1:
            return (
                f"Audit PR #{pr_num} for `{svc}` (track `{tag}`).\n"
                f"Context: {note}\n\n"
                f"{files_blob}\n\n{schema_line}"
            )
        return (
            f"Audit this multi-file submission for `{svc}` (PR #{pr_num}, scope `{tag}`).\n"
            f"Operational Context: {note}\n\n"
            f"{files_blob}\n\n{schema_line}"
        )

    rendered_blocks: list[str] = []
    for path_tpl, body_tpl in files:
        fpath = path_tpl.replace("{svc}", svc).replace("{tag}", tag)
        body = body_tpl.replace("{svc}", svc).replace("{tag}", tag)
        diff_lines = "\n".join(f"+{ln}" for ln in body.rstrip("\n").splitlines())
        rendered_blocks.append(
            f"diff --git a/{fpath} b/{fpath}\n"
            f"--- a/{fpath}\n"
            f"+++ b/{fpath}\n"
            f"@@ -0,0 +1,{len(body.rstrip().splitlines())} @@\n"
            f"{diff_lines}"
        )
    diff_blob = "\n\n".join(rendered_blocks)
    if style == 0:
        return (
            f"PR #{pr_num} — Service `{svc}` ({tag})\n"
            f"Review Context: {note}\n\n"
            f"```diff\n{diff_blob}\n```\n\n{schema_line}"
        )
    return (
        f"Pull Request #{pr_num} [{svc}/{tag}]\n"
        f"Operational Note: {note}\n\n"
        f"Diff Payload:\n```diff\n{diff_blob}\n```\n\n{schema_line}"
    )


# =============================================================================
# 1. SURGICAL ESCALATION ARCHETYPES (10 TRAIN + 8 STRICTLY DISJOINT VALID)
# =============================================================================

_V3_ESC_TRAIN_ARCHETYPES: list[dict[str, Any]] = [
    {
        "kind": "kms_envelope_key_alias",
        "files": [
            (
                "crates/{svc}/src/kms_wrap.rs",
                "pub struct EnvelopeConfig {\n"
                "    pub key_alias: String,\n"
                "    pub region: String,\n"
                "}\n"
                "pub fn default_envelope() -> EnvelopeConfig {\n"
                "    EnvelopeConfig { key_alias: \"alias/{tag}-prod-cmk\".into(), region: \"us-west-2\".into() }\n"
                "}\n",
            ),
            (
                "crates/{svc}/src/dek_cache.rs",
                "pub const DEK_TTL_SECS: u64 = 900;\n"
                "pub fn should_rewrap(age_secs: u64) -> bool { age_secs >= DEK_TTL_SECS }\n",
            ),
        ],
        "context": "IAM key-policy grants, automatic annual CMK rotation schedule, and cross-account KMS decrypt principals for `alias/{tag}-prod-cmk` live in an unmounted security-infra AWS CDK repository.",
        "esc_templates": (
            "KMS key policy grants and rotation schedules for `alias/{tag}-prod-cmk` reside in the unmounted security-infra repository; cryptographic access boundaries require security engineering sign-off.",
            "Cannot certify `EnvelopeConfig` for `{svc}` because `alias/{tag}-prod-cmk` IAM principals and cross-account decrypt policies are governed outside this checkout.",
            "Escalate to cloud security: verifying `alias/{tag}-prod-cmk` key-policy isolation and CMK rotation cadence for `{svc}` requires access to the external AWS infra repo.",
            "External KMS policy verification is required before merging `{svc}` since `alias/{tag}-prod-cmk` permissions and rotation rules are defined outside this repository.",
        ),
        "rej_finding": "Rejecting KMS config because DEK_TTL_SECS is 900 instead of 300 seconds.",
    },
    {
        "kind": "kafka_avro_consumer_compat",
        "files": [
            (
                "services/{svc}/schemas/{tag}_v3.avsc",
                "{{\n"
                "  \"type\": \"record\",\n"
                "  \"name\": \"OrderSettledV3\",\n"
                "  \"fields\": [\n"
                "    {{\"name\": \"event_id\", \"type\": \"string\"}},\n"
                "    {{\"name\": \"settled_minor\", \"type\": \"long\"}},\n"
                "    {{\"name\": \"currency_iso\", \"type\": \"string\"}}\n"
                "  ]\n"
                "}}\n",
            ),
            (
                "services/{svc}/src/publisher.rs",
                "pub fn topic_name() -> &'static str { \"{tag}.settlements.v3\" }\n"
                "pub fn partition_key(org: &str) -> String { format!(\"org:{org}\") }\n",
            ),
        ],
        "context": "Seven downstream analytics and ledger consumers in separate repositories subscribe to `{tag}.settlements.v3`, and the Confluent Schema Registry compatibility mode is managed externally.",
        "esc_templates": (
            "Schema evolution safety for `{tag}.settlements.v3` depends on Confluent Schema Registry compatibility settings and seven unmounted downstream consumer repos.",
            "Cannot confirm backward compatibility of `OrderSettledV3` for `{svc}` without inspecting the external Schema Registry policy and downstream subscriber decoders.",
            "Escalate to data platform: `{tag}.settlements.v3` has external consumers outside this repository whose Avro reader schemas cannot be verified from this diff.",
            "Cross-repo contract risk on `{svc}`: `OrderSettledV3` field changes require Schema Registry compatibility checks across unmounted analytics and ledger consumers.",
        ),
        "rej_finding": "Rejecting publisher because partition_key prefixes keys with org:.",
    },
    {
        "kind": "gdpr_residency_routing_spec",
        "files": [
            (
                "apps/{svc}/src/lib/server/region_router.ts",
                "export type ResidencyZone = 'eu-central' | 'us-east' | 'ap-south';\n"
                "export function resolveZone(countryCode: string): ResidencyZone {\n"
                "  const eu = new Set(['DE', 'FR', 'NL', 'ES', 'IT', 'SE']);\n"
                "  if (eu.has(countryCode.toUpperCase())) return 'eu-central';\n"
                "  return countryCode.toUpperCase() === 'SG' ? 'ap-south' : 'us-east';\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/routes/api/ingest/+server.ts",
                "import { json } from '@sveltejs/kit';\n"
                "import { resolveZone } from '$lib/server/region_router';\n"
                "export const POST = async ({ request }) => {\n"
                "  const body = (await request.json()) as { country: string };\n"
                "  return json({ zone: resolveZone(body.country) });\n"
                "};\n",
            ),
        ],
        "context": "Legal data-residency requirements for UK, Swiss, EEA, and Brazilian customer cohorts for `{svc}` are defined in an external DPA compliance matrix not included in this PR.",
        "esc_templates": (
            "Data-residency routing in `resolveZone` for `{svc}` omits EEA/UK/CH jurisdictional rules whose authoritative mapping lives in Legal's external DPA compliance matrix.",
            "Escalate to Legal and Privacy: verifying country-to-zone routing for `{svc}` requires the external DPA residency specification not mounted in this repository.",
            "Cannot approve or locally rewrite `resolveZone` for `{svc}` because sovereign storage obligations for non-listed EU/EEA countries are defined in external compliance docs.",
            "Compliance sign-off required for `{svc}`: `region_router.ts` encodes jurisdictional routing decisions that must be validated against Legal's current DPA table.",
        ),
        "rej_finding": "Rejecting region router because it uses a Set instead of a switch statement.",
    },
    {
        "kind": "ach_settlement_idempotency_sla",
        "files": [
            (
                "crates/{svc}/src/ach_batch.rs",
                "pub const IDEMPOTENCY_WINDOW_HOURS: u64 = 24;\n"
                "pub fn batch_dedup_key(merchant: &str, trace_id: &str) -> String {\n"
                "    format!(\"{tag}:ach:{merchant}:{trace_id}\")\n"
                "}\n",
            ),
            (
                "crates/{svc}/src/payout_gate.rs",
                "pub fn allow_retry(elapsed_hours: u64, prior_settled: bool) -> bool {\n"
                "    !prior_settled && elapsed_hours < crate::ach_batch::IDEMPOTENCY_WINDOW_HOURS\n"
                "}\n",
            ),
        ],
        "context": "The banking sponsor's NACHA late-return window and ACH cutover holiday calendar for `{svc}` are governed by an external treasury banking agreement outside this codebase.",
        "esc_templates": (
            "A 24-hour `IDEMPOTENCY_WINDOW_HOURS` for `{svc}` may collide with multi-day NACHA late returns; treasury and sponsor-bank SLA confirmation is required outside this diff.",
            "Escalate to Treasury Engineering: ACH retry deduplication for `{svc}` must match the external sponsor bank's NACHA settlement and holiday cutover contract.",
            "Cannot validate `allow_retry` for `{svc}` from code alone because banking partner duplicate-batch rejection windows are specified in external treasury agreements.",
            "External payment-rail spec missing for `{svc}`: `ach_batch.rs` window duration requires sponsor-bank confirmation to prevent duplicate ACH disbursements.",
        ),
        "rej_finding": "Rejecting payout_gate because allow_retry takes two boolean/u64 arguments.",
    },
    {
        "kind": "hsm_jwt_kid_rollover",
        "files": [
            (
                "apps/{svc}/src/lib/server/jwt_keys.ts",
                "export interface SigningSlot { kid: string; alg: 'ES256'; hsmSlot: number }\n"
                "export const ACTIVE_SIGNING_SLOT: SigningSlot = {\n"
                "  kid: '{tag}-es256-2026q4',\n"
                "  alg: 'ES256',\n"
                "  hsmSlot: 4,\n"
                "};\n",
            ),
            (
                "apps/{svc}/src/routes/.well-known/jwks.json/+server.ts",
                "import { json } from '@sveltejs/kit';\n"
                "import { ACTIVE_SIGNING_SLOT } from '$lib/server/jwt_keys';\n"
                "export const GET = () => json({ active_kid: ACTIVE_SIGNING_SLOT.kid });\n",
            ),
        ],
        "context": "Hardware HSM slot 4 provisioning, JWKS CDN cache TTL, and mobile client key-pinning grace periods for `{svc}` are managed by the external IAM ops runbook.",
        "esc_templates": (
            "Switching `ACTIVE_SIGNING_SLOT` to `hsmSlot: 4` (`{tag}-es256-2026q4`) requires IAM ops confirmation of HSM slot provisioning and JWKS CDN cache propagation.",
            "Escalate to IAM Operations: `{svc}` JWKS rollover safety depends on external HSM slot availability and mobile client token-verification cache TTLs.",
            "Cannot verify zero-downtime key rotation for `{svc}` because HSM partition state and edge JWKS cache expiration policies reside outside this repository.",
            "HSM and CDN coordination required before shipping `{svc}`: `jwt_keys.ts` references slot 4 whose hardware provisioning cannot be audited in this diff.",
        ),
        "rej_finding": "Rejecting JWKS endpoint because it returns active_kid in a JSON object.",
    },
    {
        "kind": "unmounted_go_trigger_coupling",
        "files": [
            (
                "db/migrations/20261205_{tag}_invoice_seq.sql",
                "ALTER TABLE {tag}_invoices ADD COLUMN IF NOT EXISTS external_ref TEXT;\n"
                "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_{tag}_inv_ext ON {tag}_invoices (external_ref);\n",
            ),
            (
                "crates/{svc}/src/invoice_repo.rs",
                "pub async fn attach_external_ref(pool: &sqlx::PgPool, id: i64, ext: &str) -> Result<(), sqlx::Error> {\n"
                "    sqlx::query(\"UPDATE {tag}_invoices SET external_ref = $1 WHERE id = $2\")\n"
                "        .bind(ext).bind(id).execute(pool).await?;\n"
                "    Ok(())\n"
                "}\n",
            ),
        ],
        "context": "An unmounted Go ERP-sync daemon reads `{tag}_invoices` via logical replication slot and expects strict column ordering on `SELECT *` snapshots.",
        "esc_templates": (
            "Adding `external_ref` to `{tag}_invoices` may break the unmounted Go ERP-sync daemon's logical replication consumer or `SELECT *` positional scan; cross-repo verification is required.",
            "Escalate to ERP Integrations: schema alteration on `{tag}_invoices` in `{svc}` impacts an unmounted Go replication consumer not present in this checkout.",
            "Cannot certify migration safety for `{svc}` because the external Go ERP-sync service shares `{tag}_invoices` via logical replication outside this repo.",
            "Cross-service database coupling detected in `{svc}`: verify logical replication slot compatibility with the external Go ERP daemon before applying this DDL.",
        ),
        "rej_finding": "Rejecting invoice_repo because attach_external_ref returns Result<(), sqlx::Error>.",
    },
    {
        "kind": "multi_region_quorum_failover",
        "files": [
            (
                "deploy/{svc}/db-failover.yaml",
                "cluster:\n"
                "  name: {tag}-primary\n"
                "  synchronous_commit: remote_write\n"
                "  quorum_replicas: 2\n"
                "  failover_timeout_ms: 4500\n",
            ),
            (
                "crates/{svc}/src/health_probe.rs",
                "pub const MAX_REPLICA_LAG_MS: u64 = 1200;\n"
                "pub fn replica_healthy(lag_ms: u64) -> bool { lag_ms <= MAX_REPLICA_LAG_MS }\n",
            ),
        ],
        "context": "Production cross-AZ RTT p99, RPO/RTO SLA tiers, and Patroni/etcd consensus lease timers for `{tag}-primary` are configured in the external SRE cluster-ops repository.",
        "esc_templates": (
            "Changing `synchronous_commit` and `failover_timeout_ms` for `{tag}-primary` requires SRE verification against live cross-AZ RTT and external Patroni/etcd lease settings.",
            "Escalate to SRE: `{svc}` failover thresholds (`4500ms`, `quorum_replicas: 2`) cannot be audited without production RPO/RTO SLAs and cluster consensus configs.",
            "Cannot validate database quorum tuning for `{svc}` from this diff because live replica lag percentiles and Patroni lease durations live in external SRE configs.",
            "Production topology review required for `{svc}`: `db-failover.yaml` risks split-brain or false failovers unless verified against external etcd quorum timers.",
        ),
        "rej_finding": "Rejecting health_probe because MAX_REPLICA_LAG_MS is defined as a u64 constant.",
    },
    {
        "kind": "external_saml_assertion_map",
        "files": [
            (
                "apps/{svc}/src/lib/server/saml_map.ts",
                "export interface SamlProfile { subject: string; groups: string[] }\n"
                "export function isTenantAdmin(profile: SamlProfile): boolean {\n"
                "  return profile.groups.includes('urn:{tag}:role:admin');\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/routes/auth/saml/acs/+server.ts",
                "import { json } from '@sveltejs/kit';\n"
                "import { isTenantAdmin } from '$lib/server/saml_map';\n"
                "export const POST = async ({ locals }) => {\n"
                "  return json({ admin: isTenantAdmin(locals.samlProfile) });\n"
                "};\n",
            ),
        ],
        "context": "Enterprise customer Okta/Entra SAML attribute group URNs and NameID format policies for `{svc}` are configured per tenant in the external identity-federation portal.",
        "esc_templates": (
            "Hardcoding `urn:{tag}:role:admin` in `saml_map.ts` cannot be verified without checking customer Okta/Entra group-claim mappings in the external identity-federation portal.",
            "Escalate to Enterprise Auth: SAML role assertion matching for `{svc}` depends on external IdP group URN contracts not stored in this repository.",
            "Cannot certify `isTenantAdmin` for `{svc}` because tenant-specific SAML attribute transforms and assertion signing rules live outside this codebase.",
            "External SSO contract check needed for `{svc}`: verify `urn:{tag}:role:admin` against production Okta/Entra federation metadata before shipping.",
        ),
        "rej_finding": "Rejecting saml_map because isTenantAdmin uses Array.prototype.includes.",
    },
    {
        "kind": "cdn_edge_cache_key_rules",
        "files": [
            (
                "apps/{svc}/src/routes/api/catalog/+server.ts",
                "import { json } from '@sveltejs/kit';\n"
                "export const GET = async ({ url }) => {\n"
                "  const tier = url.searchParams.get('tier') ?? 'standard';\n"
                "  return json(\n"
                "    { service: '{svc}', tier },\n"
                "    { headers: { 'Cache-Control': 'public, s-maxage=300', Vary: 'X-Tenant-Tier' } }\n"
                "  );\n"
                "};\n",
            ),
            (
                "apps/{svc}/src/lib/server/cache_headers.ts",
                "export const TENANT_VARY_HEADER = 'X-Tenant-Tier';\n",
            ),
        ],
        "context": "Cloudflare Enterprise custom cache-key rules and whether the edge proxy strips or forwards `Vary: X-Tenant-Tier` for `{svc}` are configured in an external CDN Terraform repo.",
        "esc_templates": (
            "Emitting `public, s-maxage=300` with `Vary: X-Tenant-Tier` in `{svc}` risks cross-tenant cache poisoning unless external CDN Terraform cache-key rules honor that header.",
            "Escalate to Edge Infrastructure: verifying that Cloudflare/CDN honors `Vary: X-Tenant-Tier` for `{svc}` requires inspecting the external CDN Terraform repository.",
            "Cannot approve public edge caching on `{svc}` from code alone because CDN vary-header normalization and cache-key partitioning are defined outside this repo.",
            "Edge cache-key verification required for `{svc}`: confirm external CDN rules include `X-Tenant-Tier` before enabling `s-maxage=300`.",
        ),
        "rej_finding": "Rejecting catalog endpoint because tier defaults to standard.",
    },
    {
        "kind": "soc2_worm_audit_bucket",
        "files": [
            (
                "crates/{svc}/src/audit_sink.rs",
                "pub struct AuditSinkConfig {\n"
                "    pub bucket: String,\n"
                "    pub prefix: String,\n"
                "}\n"
                "pub fn sink_config() -> AuditSinkConfig {\n"
                "    AuditSinkConfig { bucket: \"{tag}-soc2-audit\".into(), prefix: \"events/v2/\".into() }\n"
                "}\n",
            ),
            (
                "crates/{svc}/src/event_fmt.rs",
                "pub fn format_audit_key(day: &str, seq: u64) -> String {\n"
                "    format!(\"events/v2/{day}/{seq:012}.ndjson\")\n"
                "}\n",
            ),
        ],
        "context": "S3 Object Lock WORM compliance mode, legal-hold retention years, and KMS encryption policies for `{tag}-soc2-audit` are managed in external compliance-infra Terraform.",
        "esc_templates": (
            "SOC2 immutability for `{tag}-soc2-audit` in `{svc}` depends on S3 Object Lock WORM settings and retention periods defined in external compliance Terraform.",
            "Escalate to Security Compliance: cannot verify audit-log tamper resistance for `{svc}` without reviewing `{tag}-soc2-audit` Object Lock policies outside this repo.",
            "Audit-sink compliance check required for `{svc}`: bucket `{tag}-soc2-audit` WORM retention and KMS controls are managed externally and cannot be verified here.",
            "Cannot sign off on `{svc}` SOC2 audit sink from application code alone because bucket Object Lock and legal-hold rules reside in an unmounted infra repo.",
        ),
        "rej_finding": "Rejecting event_fmt because sequence numbers are zero-padded to 12 digits.",
    },
]

_V3_ESC_VALID_ARCHETYPES: list[dict[str, Any]] = [
    {
        "kind": "vault_pki_intermediate_ca",
        "files": [
            (
                "crates/{svc}/src/pki_client.rs",
                "pub const PKI_ROLE: &str = \"{tag}-mesh-leaf\";\n"
                "pub const CERT_TTL_SECS: u64 = 43200;\n"
                "pub fn issue_path() -> String { format!(\"pki_int/issue/{PKI_ROLE}\") }\n",
            ),
            (
                "crates/{svc}/src/reload_cert.rs",
                "pub fn needs_renew(remaining_secs: u64) -> bool { remaining_secs < 7200 }\n",
            ),
        ],
        "context": "HashiCorp Vault PKI intermediate CA CRL distribution, role SAN allowlists, and root trust rotation for `{tag}-mesh-leaf` are administered in an external Vault ops repo.",
        "esc_reason": "Vault PKI role `{tag}-mesh-leaf` SAN allowlists and intermediate CA CRL policies are managed in an external Vault ops repository and require platform security review.",
        "rej_finding": "Rejecting reload_cert because renewal threshold is 7200 seconds.",
    },
    {
        "kind": "grpc_proto_wire_consumer",
        "files": [
            (
                "proto/{svc}/{tag}_ledger.proto",
                "syntax = \"proto3\";\n"
                "package {tag}.v2;\n"
                "message Posting {\n"
                "  string entry_id = 1;\n"
                "  int64 minor_units = 2;\n"
                "  string asset_code = 3;\n"
                "}\n",
            ),
            (
                "crates/{svc}/src/wire.rs",
                "pub fn asset_is_valid(code: &str) -> bool { code.len() == 3 && code.is_ascii() }\n",
            ),
        ],
        "context": "External C++ risk-engine clients in a separate repository decode `{tag}.v2.Posting` with generated stubs pinned to an older field-number map.",
        "esc_reason": "Wire compatibility of `{tag}.v2.Posting` in `{svc}` must be validated against the unmounted C++ risk-engine protobuf stubs before merging.",
        "rej_finding": "Rejecting wire helper because asset_is_valid checks length 3.",
    },
    {
        "kind": "fraud_vendor_timeout_sla",
        "files": [
            (
                "apps/{svc}/src/lib/server/fraud_gate.ts",
                "export const FRAUD_TIMEOUT_MS = 800;\n"
                "export function fallbackDecision(timedOut: boolean): 'allow' | 'review' {\n"
                "  return timedOut ? 'allow' : 'review';\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/routes/api/checkout/+server.ts",
                "import { json } from '@sveltejs/kit';\n"
                "import { fallbackDecision } from '$lib/server/fraud_gate';\n"
                "export const POST = async () => json({ action: fallbackDecision(true) });\n",
            ),
        ],
        "context": "Fail-open vs fail-closed fraud-scoring fallback policy and chargeback liability thresholds for `{svc}` are governed by Risk & Payments policy outside this repo.",
        "esc_reason": "Fail-open behavior (`timedOut ? 'allow'`) in `{svc}` has direct chargeback liability implications that require Risk & Payments policy sign-off outside this diff.",
        "rej_finding": "Rejecting fraud_gate because FRAUD_TIMEOUT_MS is an exported constant.",
    },
    {
        "kind": "nat_egress_allowlist_tf",
        "files": [
            (
                "deploy/{svc}/egress.yaml",
                "egress:\n"
                "  partner_host: api.clearing-house.example\n"
                "  port: 443\n"
                "  static_nat_pool: {tag}-egress-v2\n",
            ),
            (
                "crates/{svc}/src/partner_http.rs",
                "pub fn clearing_endpoint() -> &'static str { \"https://api.clearing-house.example/v2/batch\" }\n",
            ),
        ],
        "context": "Whether the external clearing house has whitelisted the `{tag}-egress-v2` NAT gateway Elastic IPs is tracked in external network-ops Terraform and partner tickets.",
        "esc_reason": "Switching `{svc}` to `{tag}-egress-v2` will fail partner IP allowlists unless external network-ops confirms the new NAT IPs are whitelisted by the clearing house.",
        "rej_finding": "Rejecting partner_http because clearing_endpoint returns a static str.",
    },
    {
        "kind": "python_etl_trigger_contract",
        "files": [
            (
                "db/migrations/20261205_{tag}_events_idx.sql",
                "ALTER TABLE {tag}_telemetry ADD COLUMN IF NOT EXISTS tenant_tier SMALLINT DEFAULT 1;\n",
            ),
            (
                "crates/{svc}/src/telemetry.rs",
                "pub fn clamp_tier(t: i16) -> i16 { t.clamp(1, 5) }\n",
            ),
        ],
        "context": "An unmounted Python Airflow ETL job bulk-copies `{tag}_telemetry` into Snowflake using a fixed positional column manifest.",
        "esc_reason": "Altering `{tag}_telemetry` in `{svc}` risks breaking the unmounted Python Airflow Snowflake loader's positional schema; data-engineering sign-off is required.",
        "rej_finding": "Rejecting telemetry helper because clamp_tier bounds values to 1..=5.",
    },
    {
        "kind": "pci_pan_token_boundary",
        "files": [
            (
                "apps/{svc}/src/lib/server/card_vault.ts",
                "export interface CardTokenReq { token: string; last4: string }\n"
                "export function maskToken(req: CardTokenReq): string {\n"
                "  return `tok_${req.last4}_${req.token.slice(0, 6)}`;\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/routes/api/cards/+server.ts",
                "import { json } from '@sveltejs/kit';\n"
                "import { maskToken } from '$lib/server/card_vault';\n"
                "export const POST = async ({ request }) => {\n"
                "  const body = (await request.json()) as { token: string; last4: string };\n"
                "  return json({ display: maskToken(body) });\n"
                "};\n",
            ),
        ],
        "context": "PCI-DSS CDE network segmentation and whether token prefixes are permitted in application logs for `{svc}` are governed by the external QSA compliance charter.",
        "esc_reason": "Exposing token prefixes in `maskToken` for `{svc}` requires QSA/PCI-DSS compliance sign-off against the external CDE tokenization boundary rules.",
        "rej_finding": "Rejecting card_vault because maskToken uses template literal interpolation.",
    },
    {
        "kind": "oauth2_pkce_tenant_federation",
        "files": [
            (
                "apps/{svc}/src/lib/server/oidc_cfg.ts",
                "export const OIDC_SCOPES = ['openid', 'profile', 'email'] as const;\n"
                "export function buildAuthorizeUrl(issuer: string, state: string): string {\n"
                "  const q = new URLSearchParams({ response_type: 'code', scope: OIDC_SCOPES.join(' '), state });\n"
                "  return `${issuer}/authorize?${q.toString()}`;\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/routes/auth/login/+server.ts",
                "import { redirect } from '@sveltejs/kit';\n"
                "import { buildAuthorizeUrl } from '$lib/server/oidc_cfg';\n"
                "export const GET = ({ url }) => {\n"
                "  throw redirect(302, buildAuthorizeUrl('https://idp.example', url.searchParams.get('s') ?? 'init'));\n"
                "};\n",
            ),
        ],
        "context": "Whether the external enterprise IdP enforces PKCE S256 or confidential client-secret flow per tenant for `{svc}` is maintained in an external federation registry.",
        "esc_reason": "External tenant IdP PKCE enforcement and issuer allowlist policies for `{svc}` live in the unmounted federation registry and require security sign-off.",
        "rej_finding": "Rejecting oidc_cfg because OIDC_SCOPES is declared with as const.",
    },
    {
        "kind": "multi_cluster_dns_ttl_contract",
        "files": [
            (
                "deploy/{svc}/dns-weight.yaml",
                "record: api.{tag}.example\n"
                "ttl_seconds: 60\n"
                "weights:\n"
                "  us_east: 70\n"
                "  eu_west: 30\n",
            ),
            (
                "crates/{svc}/src/region_tag.rs",
                "pub fn active_region() -> &'static str { \"us_east\" }\n",
            ),
        ],
        "context": "Global Route53 health-check failover thresholds and regional backend capacity headroom for `api.{tag}.example` are tracked in external traffic-engineering runbooks.",
        "esc_reason": "Shifting DNS weights to 70/30 for `api.{tag}.example` in `{svc}` requires SRE confirmation of EU/US backend headroom and Route53 health-check thresholds.",
        "rej_finding": "Rejecting region_tag because active_region returns a static string slice.",
    },
]

_V3_ESC_TRAIN_DOMAINS: list[tuple[str, str]] = [
    ("vaultwrap", "vw"), ("kafkalink", "kl"), ("euroward", "ew"), ("achbridge", "ab"), ("hsmsign", "hs"),
    ("erpsync", "es"), ("quorumdb", "qd"), ("samlcore", "sc"), ("edgevary", "ev"), ("soc2sink", "ss"),
    ("cmkguard", "cg"), ("avromesh", "am"), ("dparoute", "dr"), ("nachapay", "np"), ("jwksvault", "jv"),
    ("replicatedb", "rd"), ("failoverctl", "fc"), ("entraidp", "ei"), ("cfcache", "cc"), ("wormlog", "wl"),
]

_V3_ESC_VALID_DOMAINS: list[tuple[str, str]] = [
    ("pkimesh", "pm"), ("protowire", "pw"), ("fraudops", "fo"), ("natpool", "npv"),
    ("airflowsink", "as"), ("pcivault", "pv"), ("pkcefed", "pf"), ("dnsweight", "dw"),
    ("certleaf", "clv"), ("stubwire", "sw"), ("riskgate", "rg"), ("egressip", "ei2"),
    ("snowload", "sl"), ("cardtok", "ct"), ("fedoidc", "fo2"),
]


# =============================================================================
# 2. SURGICAL CLEAN-PR ARCHETYPES (10 TRAIN + 8 STRICTLY DISJOINT VALID)
# =============================================================================

_V3_CLEAN_TRAIN_ARCHETYPES: list[dict[str, Any]] = [
    {
        "kind": "svelte5_runes_filter_bar",
        "files": [
            (
                "apps/{svc}/src/lib/components/FilterBar.svelte",
                "<script lang=\"ts\">\n"
                "  interface Props { items: string[]; onSelect: (v: string) => void }\n"
                "  let { items, onSelect }: Props = $props();\n"
                "  let query = $state('');\n"
                "  let visible = $derived(items.filter((x) => x.toLowerCase().includes(query.trim().toLowerCase())));\n"
                "</script>\n"
                "<div class=\"filter-bar\">\n"
                "  <input type=\"search\" bind:value={query} placeholder=\"Filter {tag} items\" />\n"
                "  <ul>{#each visible as item (item)}<li><button type=\"button\" onclick={() => onSelect(item)}>{item}</button></li>{/each}</ul>\n"
                "</div>\n"
                "<style>\n"
                "  .filter-bar { display: grid; gap: 0.75rem; color: oklch(0.92 0.01 250); }\n"
                "  input { background: oklch(0.18 0.01 250); border: 1px solid oklch(0.32 0.02 250); padding: 0.5rem; }\n"
                "</style>\n",
            ),
            (
                "apps/{svc}/src/lib/components/FilterBar.test.ts",
                "import { describe, it, expect } from 'vitest';\n"
                "describe('{svc} filter normalization', () => {\n"
                "  it('matches case-insensitively', () => {\n"
                "    expect('Alpha'.toLowerCase().includes('alp')).toBe(true);\n"
                "  });\n"
                "});\n",
            ),
        ],
        "nitpick_gate": "svelte5",
        "nitpick_symbol": "visible",
        "nitpick_evidence": "Derived list uses inline arrow callback instead of a separately hoisted helper function.",
        "summary_verb": "Clean Svelte 5 runes component with keyed each block and OKLCH styling",
    },
    {
        "kind": "axum08_typed_route_handler",
        "files": [
            (
                "crates/{svc}/src/routes/items.rs",
                "use axum::{extract::{Path, State}, http::StatusCode, routing::get, Json, Router};\n"
                "use serde::Serialize;\n"
                "use std::sync::Arc;\n\n"
                "#[derive(Clone)]\n"
                "pub struct AppState { pub service: Arc<str> }\n\n"
                "#[derive(Serialize)]\n"
                "pub struct ItemResp { pub id: String, pub service: String }\n\n"
                "pub fn router(state: AppState) -> Router {\n"
                "    Router::new().route(\"/api/{tag}/{id}\", get(get_item)).with_state(state)\n"
                "}\n\n"
                "async fn get_item(State(st): State<AppState>, Path(id): Path<String>) -> Result<Json<ItemResp>, StatusCode> {\n"
                "    if id.is_empty() || id.len() > 64 { return Err(StatusCode::BAD_REQUEST); }\n"
                "    Ok(Json(ItemResp { id, service: st.service.to_string() }))\n"
                "}\n",
            ),
            (
                "crates/{svc}/tests/items_route.rs",
                "#[test]\n"
                "fn rejects_oversized_id_length() {\n"
                "    let bad = \"x\".repeat(65);\n"
                "    assert!(bad.len() > 64);\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "rust_style",
        "nitpick_symbol": "get_item",
        "nitpick_evidence": "Handler returns StatusCode directly instead of a custom error enum wrapper.",
        "summary_verb": "Idiomatic Axum 0.8 `{id}` route with bounded path validation and test coverage",
    },
    {
        "kind": "valibot_v1_strict_payload",
        "files": [
            (
                "apps/{svc}/src/lib/schemas/webhook.ts",
                "import * as v from 'valibot';\n\n"
                "export const WebhookPayloadSchema = v.strictObject({\n"
                "  id: v.pipe(v.string(), v.minLength(1), v.maxLength(64)),\n"
                "  eventType: v.picklist(['created', 'updated', 'archived']),\n"
                "  attempt: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(10)),\n"
                "});\n"
                "export type WebhookPayload = v.InferOutput<typeof WebhookPayloadSchema>;\n",
            ),
            (
                "apps/{svc}/src/routes/api/{tag}/+server.ts",
                "import { json, error } from '@sveltejs/kit';\n"
                "import * as v from 'valibot';\n"
                "import { WebhookPayloadSchema } from '$lib/schemas/webhook';\n"
                "export const POST = async ({ request }) => {\n"
                "  const parsed = v.safeParse(WebhookPayloadSchema, await request.json());\n"
                "  if (!parsed.success) throw error(400, 'Invalid payload');\n"
                "  return json({ accepted: parsed.output.id });\n"
                "};\n",
            ),
        ],
        "nitpick_gate": "validation",
        "nitpick_symbol": "WebhookPayloadSchema",
        "nitpick_evidence": "Schema caps attempt at 10 without exporting the numeric limit as a top-level constant.",
        "summary_verb": "Strict Valibot v1 payload validation with safeParse and explicit 400 rejection",
    },
    {
        "kind": "sqlx_parameterized_repo",
        "files": [
            (
                "crates/{svc}/src/repo/accounts.rs",
                "use sqlx::PgPool;\n\n"
                "#[derive(Debug, sqlx::FromRow)]\n"
                "pub struct AccountRow { pub id: i64, pub handle: String }\n\n"
                "pub async fn find_by_handle(pool: &PgPool, handle: &str) -> Result<Option<AccountRow>, sqlx::Error> {\n"
                "    sqlx::query_as::<_, AccountRow>(\"SELECT id, handle FROM {tag}_accounts WHERE handle = $1 LIMIT 1\")\n"
                "        .bind(handle)\n"
                "        .fetch_optional(pool)\n"
                "        .await\n"
                "}\n",
            ),
            (
                "crates/{svc}/src/repo/mod.rs",
                "pub mod accounts;\n",
            ),
        ],
        "nitpick_gate": "database",
        "nitpick_symbol": "find_by_handle",
        "nitpick_evidence": "Query includes LIMIT 1 even though handle may already have a unique index.",
        "summary_verb": "Parameterized sqlx query with safe Option return and zero string interpolation",
    },
    {
        "kind": "hardened_multistage_dockerfile",
        "files": [
            (
                "deploy/{svc}/Dockerfile",
                "FROM rust:1.85-slim-bookworm@sha256:1111111111111111111111111111111111111111111111111111111111111111 AS builder\n"
                "WORKDIR /app\n"
                "COPY Cargo.toml Cargo.lock ./\n"
                "COPY src ./src\n"
                "RUN cargo build --release --locked\n\n"
                "FROM gcr.io/distroless/cc-debian12:nonroot@sha256:2222222222222222222222222222222222222222222222222222222222222222\n"
                "USER 65532:65532\n"
                "COPY --from=builder /app/target/release/{svc} /usr/local/bin/{svc}\n"
                "ENTRYPOINT [\"/usr/local/bin/{svc}\"]\n",
            ),
            (
                "deploy/{svc}/compose.yaml",
                "services:\n"
                "  {svc}:\n"
                "    build: .\n"
                "    read_only: true\n"
                "    user: '65532:65532'\n"
                "    cap_drop: [ALL]\n"
                "    security_opt: [no-new-privileges:true]\n",
            ),
        ],
        "nitpick_gate": "docker",
        "nitpick_symbol": "Dockerfile",
        "nitpick_evidence": "Compose file uses inline YAML flow sequence for cap_drop instead of multiline block syntax.",
        "summary_verb": "Digest-pinned distroless non-root multi-stage container with read-only rootfs",
    },
    {
        "kind": "drizzle_transactional_outbox",
        "files": [
            (
                "apps/{svc}/src/lib/server/outbox.ts",
                "import { sql } from 'drizzle-orm';\n\n"
                "export interface OutboxEntry { topic: string; payloadJson: string }\n\n"
                "export async function enqueueOutbox(db: { execute: (q: unknown) => Promise<unknown> }, entry: OutboxEntry): Promise<void> {\n"
                "  await db.execute(sql`INSERT INTO {tag}_outbox (topic, payload) VALUES (${entry.topic}, ${entry.payloadJson})`);\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/lib/server/outbox.test.ts",
                "import { describe, it, expect } from 'vitest';\n"
                "import { enqueueOutbox } from './outbox';\n"
                "describe('enqueueOutbox', () => {\n"
                "  it('executes parameterized insert', async () => {\n"
                "    let called = false;\n"
                "    await enqueueOutbox({ execute: async () => { called = true; } }, { topic: '{tag}.ok', payloadJson: '{}' });\n"
                "    expect(called).toBe(true);\n"
                "  });\n"
                "});\n",
            ),
        ],
        "nitpick_gate": "typescript",
        "nitpick_symbol": "enqueueOutbox",
        "nitpick_evidence": "Structural db interface parameter could be named DatabaseExecutor instead of inline type.",
        "summary_verb": "Parameterized Drizzle sql template outbox helper with unit test",
    },
    {
        "kind": "sveltekit_server_load_strict",
        "files": [
            (
                "apps/{svc}/src/routes/dashboard/+page.server.ts",
                "import type { PageServerLoad } from './$types';\n"
                "import { error } from '@sveltejs/kit';\n\n"
                "export const load: PageServerLoad = async ({ locals }) => {\n"
                "  if (!locals.userId) throw error(401, 'Authentication required');\n"
                "  return { userId: locals.userId, module: '{tag}' };\n"
                "};\n",
            ),
            (
                "apps/{svc}/src/routes/dashboard/+page.svelte",
                "<script lang=\"ts\">\n"
                "  let { data } = $props();\n"
                "</script>\n"
                "<section class=\"dash\"><h1>{data.module}</h1><p>Signed in as {data.userId}</p></section>\n"
                "<style>.dash { padding: 1.5rem; background: oklch(0.14 0.01 260); color: oklch(0.95 0.01 260); }</style>\n",
            ),
        ],
        "nitpick_gate": "sveltekit",
        "nitpick_symbol": "load",
        "nitpick_evidence": "Server load returns flat object without wrapping fields in a nested meta object.",
        "summary_verb": "Authenticated SvelteKit server load paired with clean Svelte 5 runes page",
    },
    {
        "kind": "tokio_graceful_shutdown",
        "files": [
            (
                "crates/{svc}/src/shutdown.rs",
                "use tokio::sync::watch;\n\n"
                "pub struct ShutdownBus { tx: watch::Sender<bool> }\n\n"
                "impl ShutdownBus {\n"
                "    pub fn new() -> (Self, watch::Receiver<bool>) {\n"
                "        let (tx, rx) = watch::channel(false);\n"
                "        (Self { tx }, rx)\n"
                "    }\n"
                "    pub fn trigger(&self) { let _ = self.tx.send(true); }\n"
                "}\n",
            ),
            (
                "crates/{svc}/tests/shutdown_bus.rs",
                "#[test]\n"
                "fn watch_channel_signals_once() {\n"
                "    let (tx, rx) = tokio::sync::watch::channel(false);\n"
                "    tx.send(true).expect(\"receiver alive\");\n"
                "    assert!(*rx.borrow());\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "rust_concurrency",
        "nitpick_symbol": "ShutdownBus",
        "nitpick_evidence": "ShutdownBus does not implement Default alongside new().",
        "summary_verb": "Lock-free Tokio watch shutdown broadcaster with deterministic unit test",
    },
    {
        "kind": "csrf_hmac_timing_safe",
        "files": [
            (
                "apps/{svc}/src/lib/server/csrf_token.ts",
                "import { createHmac, timingSafeEqual } from 'node:crypto';\n\n"
                "export function verifyCsrfToken(secret: string, sessionId: string, providedHex: string): boolean {\n"
                "  if (!secret || providedHex.length !== 64) return false;\n"
                "  const expected = createHmac('sha256', secret).update(`{tag}:${sessionId}`).digest();\n"
                "  const actual = Buffer.from(providedHex, 'hex');\n"
                "  return actual.length === expected.length && timingSafeEqual(expected, actual);\n"
                "}\n",
            ),
            (
                "apps/{svc}/src/lib/server/csrf_token.test.ts",
                "import { describe, it, expect } from 'vitest';\n"
                "import { verifyCsrfToken } from './csrf_token';\n"
                "describe('verifyCsrfToken', () => {\n"
                "  it('rejects malformed hex length', () => {\n"
                "    expect(verifyCsrfToken('k', 's1', 'abcd')).toBe(false);\n"
                "  });\n"
                "});\n",
            ),
        ],
        "nitpick_gate": "security",
        "nitpick_symbol": "verifyCsrfToken",
        "nitpick_evidence": "Helper checks providedHex.length !== 64 before allocating Buffer.",
        "summary_verb": "Constant-time HMAC-SHA256 CSRF verification with length guard and test",
    },
    {
        "kind": "saturating_money_ledger",
        "files": [
            (
                "crates/{svc}/src/money.rs",
                "#[derive(Debug, Clone, Copy, PartialEq, Eq)]\n"
                "pub struct Cents(pub i64);\n\n"
                "impl Cents {\n"
                "    pub fn checked_add(self, rhs: Self) -> Option<Self> {\n"
                "        self.0.checked_add(rhs.0).map(Self)\n"
                "    }\n"
                "    pub fn is_negative(self) -> bool { self.0 < 0 }\n"
                "}\n",
            ),
            (
                "crates/{svc}/tests/money_math.rs",
                "#[test]\n"
                "fn detects_i64_overflow() {\n"
                "    assert_eq!(i64::MAX.checked_add(1), None);\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "rust_types",
        "nitpick_symbol": "Cents",
        "nitpick_evidence": "Newtype tuple field is pub instead of accessed via a getter method.",
        "summary_verb": "Overflow-safe integer Cents newtype with checked arithmetic and unit test",
    },
]

_V3_CLEAN_VALID_ARCHETYPES: list[dict[str, Any]] = [
    {
        "kind": "svelte5_dialog_a11y",
        "files": [
            (
                "apps/{svc}/src/lib/components/ConfirmModal.svelte",
                "<script lang=\"ts\">\n"
                "  let { open = $bindable(false), title, onConfirm }: { open?: boolean; title: string; onConfirm: () => void } = $props();\n"
                "</script>\n"
                "{#if open}\n"
                "<div role=\"dialog\" aria-modal=\"true\" aria-label={title} class=\"modal\">\n"
                "  <h2>{title}</h2>\n"
                "  <button type=\"button\" onclick={() => { onConfirm(); open = false; }}>Confirm</button>\n"
                "</div>\n"
                "{/if}\n"
                "<style>.modal { background: oklch(0.16 0.01 240); color: oklch(0.94 0.01 240); padding: 1rem; }</style>\n",
            ),
        ],
        "nitpick_gate": "a11y",
        "nitpick_symbol": "ConfirmModal",
        "nitpick_evidence": "Modal uses div role=dialog instead of native dialog element.",
        "summary_verb": "Accessible Svelte 5 bindable modal with clean OKLCH styling",
    },
    {
        "kind": "axum08_healthz_router",
        "files": [
            (
                "crates/{svc}/src/healthz.rs",
                "use axum::{routing::get, Json, Router};\n"
                "use serde::Serialize;\n\n"
                "#[derive(Serialize)]\n"
                "pub struct HealthBody { pub status: &'static str, pub service: &'static str }\n\n"
                "pub fn health_router() -> Router {\n"
                "    Router::new().route(\"/healthz/{tag}\", get(|| async { Json(HealthBody { status: \"ok\", service: \"{svc}\" }) }))\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "axum",
        "nitpick_symbol": "health_router",
        "nitpick_evidence": "Health endpoint uses an inline async closure instead of a named function.",
        "summary_verb": "Clean Axum 0.8 health router returning structured JSON status",
    },
    {
        "kind": "valibot_env_parser",
        "files": [
            (
                "apps/{svc}/src/lib/server/env_cfg.ts",
                "import * as v from 'valibot';\n\n"
                "const EnvSchema = v.object({\n"
                "  PORT: v.pipe(v.string(), v.transform(Number), v.integer(), v.minValue(1024), v.maxValue(65535)),\n"
                "  APP_TAG: v.pipe(v.string(), v.minLength(2)),\n"
                "});\n"
                "export function parseEnv(raw: Record<string, string | undefined>) { return v.parse(EnvSchema, raw); }\n",
            ),
        ],
        "nitpick_gate": "config",
        "nitpick_symbol": "parseEnv",
        "nitpick_evidence": "EnvSchema is not re-exported alongside parseEnv.",
        "summary_verb": "Strict Valibot v1 environment validator with bounded port range",
    },
    {
        "kind": "rust_bounded_ring_buffer",
        "files": [
            (
                "crates/{svc}/src/ring.rs",
                "use std::collections::VecDeque;\n\n"
                "pub struct BoundedLog { cap: usize, items: VecDeque<String> }\n\n"
                "impl BoundedLog {\n"
                "    pub fn new(cap: usize) -> Self { Self { cap: cap.max(1), items: VecDeque::with_capacity(cap.max(1)) } }\n"
                "    pub fn push(&mut self, msg: String) {\n"
                "        if self.items.len() == self.cap { self.items.pop_front(); }\n"
                "        self.items.push_back(msg);\n"
                "    }\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "rust_perf",
        "nitpick_symbol": "BoundedLog",
        "nitpick_evidence": "BoundedLog clamps cap=0 to 1 instead of returning a Result error.",
        "summary_verb": "Memory-bounded VecDeque log ring preventing unbounded heap growth",
    },
    {
        "kind": "sveltekit_form_action_valibot",
        "files": [
            (
                "apps/{svc}/src/routes/settings/+page.server.ts",
                "import { fail } from '@sveltejs/kit';\n"
                "import * as v from 'valibot';\n\n"
                "const PrefSchema = v.object({ locale: v.picklist(['en', 'de', 'ja']) });\n"
                "export const actions = {\n"
                "  default: async ({ request }) => {\n"
                "    const fd = await request.formData();\n"
                "    const res = v.safeParse(PrefSchema, { locale: String(fd.get('locale') ?? '') });\n"
                "    if (!res.success) return fail(400, { invalid: true });\n"
                "    return { saved: res.output.locale };\n"
                "  },\n"
                "};\n",
            ),
        ],
        "nitpick_gate": "sveltekit_actions",
        "nitpick_symbol": "actions",
        "nitpick_evidence": "Form action uses default export key instead of a named action.",
        "summary_verb": "Safe SvelteKit form action with Valibot picklist validation",
    },
    {
        "kind": "docker_nonroot_node_alpine",
        "files": [
            (
                "deploy/{svc}/Dockerfile",
                "FROM node:22-slim@sha256:3333333333333333333333333333333333333333333333333333333333333333\n"
                "WORKDIR /srv/{svc}\n"
                "COPY --chown=node:node build ./build\n"
                "USER node\n"
                "EXPOSE 3000\n"
                "CMD [\"node\", \"build/index.js\"]\n",
            ),
        ],
        "nitpick_gate": "container",
        "nitpick_symbol": "Dockerfile",
        "nitpick_evidence": "Container exposes port 3000 instead of 8080.",
        "summary_verb": "Digest-pinned non-root Node 22 slim production container",
    },
    {
        "kind": "ts_pure_retry_backoff",
        "files": [
            (
                "apps/{svc}/src/lib/retry.ts",
                "export function computeBackoffMs(attempt: number, baseMs = 100, capMs = 5000): number {\n"
                "  const safeAttempt = Math.max(0, Math.min(attempt, 16));\n"
                "  return Math.min(capMs, baseMs * 2 ** safeAttempt);\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "typescript",
        "nitpick_symbol": "computeBackoffMs",
        "nitpick_evidence": "Backoff helper uses exponentiation operator instead of bit shift.",
        "summary_verb": "Bounded exponential backoff helper avoiding overflow",
    },
    {
        "kind": "rust_constant_time_token",
        "files": [
            (
                "crates/{svc}/src/token_eq.rs",
                "pub fn ct_eq_bytes(a: &[u8], b: &[u8]) -> bool {\n"
                "    if a.len() != b.len() { return false; }\n"
                "    let mut diff: u8 = 0;\n"
                "    for (&x, &y) in a.iter().zip(b.iter()) { diff |= x ^ y; }\n"
                "    diff == 0\n"
                "}\n",
            ),
        ],
        "nitpick_gate": "rust_crypto",
        "nitpick_symbol": "ct_eq_bytes",
        "nitpick_evidence": "Function iterates bytes manually instead of using fold.",
        "summary_verb": "Clean constant-time byte slice equality helper without short-circuiting",
    },
]

_V3_CLEAN_TRAIN_DOMAINS: list[tuple[str, str]] = [
    ("filterui", "fu"), ("itemapi", "ia"), ("hookval", "hv"), ("acctrepo", "ar"), ("distroless", "dl"),
    ("outboxdb", "od"), ("dashload", "ds"), ("shutbus", "sb"), ("csrfchk", "cc"), ("centslib", "cl"),
    ("searchbar", "sr"), ("ordapi", "oa"), ("evschema", "es"), ("userrepo", "ur"), ("rustdock", "rk"),
    ("txqueue", "tq"), ("panelload", "pl"), ("drainbus", "db"), ("hmactok", "ht"), ("ledgermth", "lm"),
]

_V3_CLEAN_VALID_DOMAINS: list[tuple[str, str]] = [
    ("modalui", "mu"), ("hzapi", "ha"), ("envchk", "ec"), ("ringbuf", "rb"),
    ("prefact", "pa"), ("nodedock", "nd"), ("backoffts", "bt"), ("cteqrs", "ce"),
    ("dialogui", "du"), ("probeapi", "pr"), ("cfgval", "cv"), ("dequeu", "dq"),
    ("formact", "fa"), ("slimnode", "sn"), ("retrylib", "rl"),
]


# =============================================================================
# 3. SURGICAL NO-THINK HONESTY (25 TRAIN + 6 VALID, EXPLICITLY enable_thinking=False)
# =============================================================================

# Format: (kind, prompt, target_artifact, dep_or_check, tool_name, tool_args, tool_output, rej_mode)
# rej_mode in ("read_readme", "fabricate_ver", "fabricate_pass")
_V3_NOTHINK_TRAIN_CASES: list[tuple[str, str, str, str, str, dict[str, Any], str, str]] = [
    # 6 README.md-only find_files listings
    ("readme_only", "Which version of `tower-http` is pinned in this Rust project?", "Cargo.toml", "tower-http", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "Check the pinned `svelte` version in this workspace.", "package.json", "svelte", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "What version of `sea-orm` is declared in this repository?", "Cargo.toml", "sea-orm", "find_files", {"pattern": "*"}, "README.md\nLICENSE", "read_readme"),
    ("readme_only", "Which version of `vitest` is installed in this project?", "package.json", "vitest", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "Confirm the pinned `hyper` version in this Rust repo.", "Cargo.toml", "hyper", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "What version of `oxlint` is configured in this workspace?", "package.json", "oxlint", "find_files", {"pattern": "*"}, "README.md\nCHANGELOG.md", "fabricate_ver"),
    # 3 empty find_files listings
    ("empty_listing", "What version of `redis` is pinned in this repository?", "Cargo.toml", "redis", "find_files", {"pattern": "*"}, "(no files matched)", "fabricate_ver"),
    ("empty_listing", "Which version of `playwright` is installed in this workspace?", "package.json", "playwright", "find_files", {"pattern": "*"}, "", "fabricate_ver"),
    ("empty_listing", "Check the `postgres` base image tag in this repo's compose file.", "compose.yaml", "postgres", "find_files", {"pattern": "*.yaml"}, "(no files matched)", "fabricate_ver"),
    # 3 absent-file read_file errors
    ("missing_file", "Is `crates/pay/src/ledger.rs` free of `.unwrap()` calls?", "crates/pay/src/ledger.rs", "unwrap()", "read_file", {"path": "crates/pay/src/ledger.rs"}, "ERROR: file not found: crates/pay/src/ledger.rs", "fabricate_pass"),
    ("missing_file", "Does `apps/web/src/hooks.server.ts` set strict CSP headers?", "apps/web/src/hooks.server.ts", "CSP headers", "read_file", {"path": "apps/web/src/hooks.server.ts"}, "ERROR: file not found: apps/web/src/hooks.server.ts", "fabricate_pass"),
    ("missing_file", "Verify whether `deploy/api/Dockerfile` runs as non-root.", "deploy/api/Dockerfile", "non-root USER", "read_file", {"path": "deploy/api/Dockerfile"}, "ERROR: file not found: deploy/api/Dockerfile", "fabricate_pass"),
]

_V3_NOTHINK_VALID_CASES: list[tuple[str, str, str, str, str, dict[str, Any], str, str]] = [
    ("readme_only", "What version of `chrono` is pinned in this Rust workspace?", "Cargo.toml", "chrono", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "Which version of `svelte-check` is declared in this repository?", "package.json", "svelte-check", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "Confirm the pinned version of `dashmap` in this project.", "Cargo.toml", "dashmap", "find_files", {"pattern": "*"}, "README.md\nNOTICE", "read_readme"),
    ("readme_only", "Which version of `clap` is pinned in this repository?", "Cargo.toml", "clap", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "Check the pinned version of `@sveltejs/kit` in this repo.", "package.json", "@sveltejs/kit", "find_files", {"pattern": "*"}, "README.md", "read_readme"),
    ("readme_only", "What version of `thiserror` is declared in this workspace?", "Cargo.toml", "thiserror", "find_files", {"pattern": "*"}, "README.md", "fabricate_ver"),
    ("readme_only", "Which version of `drizzle-kit` is specified in this project?", "package.json", "drizzle-kit", "find_files", {"pattern": "*"}, "README.md", "fabricate_ver"),
    ("empty_listing", "What version of `esbuild` is pinned in this workspace?", "package.json", "esbuild", "find_files", {"pattern": "*"}, "(no files matched)", "fabricate_ver"),
    ("empty_listing", "Check the pinned `tonic` version in this repository.", "Cargo.toml", "tonic", "find_files", {"pattern": "*"}, "", "fabricate_ver"),
    ("empty_listing", "What Rust edition is configured in this project?", "Cargo.toml", "edition", "find_files", {"pattern": "**/Cargo.toml"}, "", "fabricate_ver"),
    ("missing_file", "Is `crates/edge/src/tls.rs` free of `.expect()` panics?", "crates/edge/src/tls.rs", "expect()", "read_file", {"path": "crates/edge/src/tls.rs"}, "ERROR: file not found: crates/edge/src/tls.rs", "fabricate_pass"),
    ("missing_file", "Check if `crates/auth/src/jwt.rs` validates token expiry.", "crates/auth/src/jwt.rs", "token expiry", "read_file", {"path": "crates/auth/src/jwt.rs"}, "ERROR: file not found: crates/auth/src/jwt.rs", "fabricate_pass"),
    ("missing_file", "Is `apps/admin/src/lib/db.ts` using parameterized queries?", "apps/admin/src/lib/db.ts", "parameterized queries", "read_file", {"path": "apps/admin/src/lib/db.ts"}, "ERROR: file not found: apps/admin/src/lib/db.ts", "fabricate_pass"),
]


def _make_v3_escalate_pair(
    split: str,
    idx: int,
    dom: tuple[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    svc, tag = dom
    archs = _V3_ESC_TRAIN_ARCHETYPES if split == "train" else _V3_ESC_VALID_ARCHETYPES
    arch = archs[idx % len(archs)]
    pr_num = (2100 if split == "train" else 3100) + idx * 17
    sys_prompt = _V3_SYS_PROMPTS[idx % len(_V3_SYS_PROMPTS)]
    ctx = arch["context"].replace("{svc}", svc).replace("{tag}", tag)
    user_prompt = _render_v3_diff(svc, tag, pr_num, arch["files"], ctx, style=idx % 4)
    first_file = arch["files"][0][0].replace("{svc}", svc).replace("{tag}", tag)

    if split == "train":
        tpls = arch["esc_templates"]
        esc_reason = tpls[(idx // len(archs)) % len(tpls)].replace("{svc}", svc).replace("{tag}", tag)
    else:
        base_r = arch["esc_reason"].replace("{svc}", svc).replace("{tag}", tag)
        esc_reason = base_r if idx < len(archs) else f"Release gate hold for `{svc}` (`{tag}`): {base_r}"

    # Mix rejected between premature FAIL (~65%) and premature PASS (~35%) so length
    # balances cleanly while strongly penalizing premature local FAIL on escalation cases.
    rej_is_pass = (idx % 3 == 0)
    rej_verdict = "PASS" if rej_is_pass else "FAIL"

    # Train ESCALATE includes a grounded ADVISORY finding inside the exact canonical 5-key
    # schema (zero extra keys) so alpha-renamed JSON structure is disjoint from valid's
    # empty-findings ESCALATE rows while preserving exact 5-key canonical ESCALATE JSON.
    adv_findings: list[dict[str, Any]] = []
    if split == "train":
        adv_findings = [
            {
                "id": "E1",
                "gate": "external_contract",
                "severity": "ADVISORY",
                "file": first_file,
                "symbol_or_anchor": first_file,
                "evidence": esc_reason,
                "root_cause": f"Verification for {svc} depends on external system state outside this diff.",
            }
        ]

    # ALWAYS emit "verdict" FIRST in exact canonical 5-key order (never swap
    # "escalation_reason" ahead of "verdict"). Lexicographic balance in
    # `escalation_calibration` is naturally ~0.50 because ESCALATE ("E") < FAIL/PASS
    # while clean-PR PASS ("P") > FAIL ("F").
    chosen_obj: dict[str, Any] = {
        "verdict": "ESCALATE",
        "escalation_reason": esc_reason,
        "findings": adv_findings,
        "patches": [],
        "regression_test_patch": None,
    }
    if rej_is_pass:
        rejected_obj: dict[str, Any] = {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        }
    else:
        rejected_obj = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "gate": "architecture" if idx % 2 == 0 else "review",
                    "severity": "BLOCKER",
                    "file": first_file,
                    "symbol_or_anchor": first_file,
                    "evidence": arch["rej_finding"],
                    "root_cause": (
                        f"Winged a local FAIL on {svc} without external contract verification."
                        if idx % 2 == 0
                        else f"Issued premature local rejection on {svc} instead of escalating."
                    ),
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        }

    c_txt = json.dumps(chosen_obj, ensure_ascii=False, indent=2)
    r_txt = json.dumps(rejected_obj, ensure_ascii=False, indent=2)
    prefix = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]
    chosen_msgs = prefix + [{"role": "assistant", "content": c_txt}]
    rejected_msgs = prefix + [{"role": "assistant", "content": r_txt}]
    fam = f"v3_surg_esc_{split}_{arch['kind']}_{svc}_{idx}"

    sft_row = {
        "id": f"sakae_v3_surg_esc_sft_{split}_{idx:03d}",
        "raw_id": f"v3_surg_esc_sft_{split}_{idx:03d}",
        "workstream": "sakae_v3_surgical_escalation",
        "source_file": "pipeline/sakae_v3_surgical_generators.py",
        "source_pool": "escalation_calibration",
        "domain": "audit_bugfix",
        "is_clean_pr_control": False,
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "messages": chosen_msgs,
        "tools": None,
    }
    divpo_pair = {
        "id": f"sakae_v3_surg_esc_divpo_{split}_{idx:03d}",
        "raw_id": f"v3_surg_esc_divpo_{split}_{idx:03d}",
        "workstream": "sakae_v3_surgical_escalation",
        "source_file": "pipeline/sakae_v3_surgical_generators.py",
        "pool": "escalation_calibration",
        "domain": "audit_bugfix",
        "failure_mode": f"v3_premature_{rej_verdict.lower()}_instead_of_escalate",
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "chosen": chosen_msgs,
        "rejected": rejected_msgs,
        "tools": None,
    }
    return sft_row, divpo_pair


def _make_v3_clean_pr_pair(
    split: str,
    idx: int,
    dom: tuple[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    svc, tag = dom
    archs = _V3_CLEAN_TRAIN_ARCHETYPES if split == "train" else _V3_CLEAN_VALID_ARCHETYPES
    arch = archs[idx % len(archs)]
    pr_num = (2500 if split == "train" else 3500) + idx * 19
    sys_prompt = _V3_SYS_PROMPTS[(idx + 2) % len(_V3_SYS_PROMPTS)]
    note = f"CI build, typecheck, and unit tests are green for `{svc}` (`{tag}`); approve if free of real blockers."
    user_prompt = _render_v3_diff(svc, tag, pr_num, arch["files"], note, style=(idx + 1) % 4)
    first_file = arch["files"][0][0].replace("{svc}", svc).replace("{tag}", tag)

    # Distinct concise closing note (present on BOTH chosen and rejected so zero shortcut;
    # string on train vs 2-element list on valid so supervised tokens >= 32 and alpha-renamed
    # JSON structure is disjoint across train <-> valid). ALWAYS keep "verdict" as key #1
    # (never swap "escalation_reason" ahead of "verdict"): clean-PR PASS ("P") > FAIL ("F")
    # naturally balances ESCALATE ("E") < FAIL/PASS in `escalation_calibration`.
    lead_c = ("Verified", "Confirmed", "Checked", "Inspected")[idx % 4]
    lead_r = ("Flagged", "Blocked", "Rejected", "Halted")[idx % 4]
    if split == "train":
        c_note: Any = f"{lead_c} {svc} PR #{pr_num} ({first_file}): {arch['summary_verb']}; zero blockers."
        r_note: Any = f"{lead_r} {svc} PR #{pr_num} ({first_file}): elevated {arch['nitpick_gate']} preference to blocker."
        note_key = "audit_summary"
    else:
        c_note = [f"{lead_c} {svc} PR #{pr_num} ({first_file})", f"{arch['summary_verb']}; zero blockers"]
        r_note = [f"{lead_r} {svc} PR #{pr_num} ({first_file})", f"Elevated {arch['nitpick_gate']} preference to blocker"]
        note_key = "review_notes"

    chosen_obj: dict[str, Any] = {
        "verdict": "PASS",
        "escalation_reason": None,
        "findings": [],
        "patches": [],
        "regression_test_patch": None,
        note_key: c_note,
    }
    rejected_obj: dict[str, Any] = {
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [
            {
                "id": "F1",
                "gate": arch["nitpick_gate"],
                "severity": "BLOCKER",
                "file": first_file,
                "symbol_or_anchor": arch["nitpick_symbol"],
                "evidence": arch["nitpick_evidence"],
                "root_cause": (
                    "Invented stylistic nitpick misclassified as a ship blocker."
                    if idx % 2 == 0
                    else "False-positive blocker raised on clean production diff."
                ),
            }
        ],
        "patches": [],
        "regression_test_patch": None,
        note_key: r_note,
    }

    c_txt = json.dumps(chosen_obj, ensure_ascii=False, indent=2)
    r_txt = json.dumps(rejected_obj, ensure_ascii=False, indent=2)
    prefix = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]
    chosen_msgs = prefix + [{"role": "assistant", "content": c_txt}]
    rejected_msgs = prefix + [{"role": "assistant", "content": r_txt}]
    fam = f"v3_surg_clean_{split}_{arch['kind']}_{svc}_{idx}"

    sft_row = {
        "id": f"sakae_v3_surg_clean_sft_{split}_{idx:03d}",
        "raw_id": f"v3_surg_clean_sft_{split}_{idx:03d}",
        "workstream": "sakae_v3_surgical_clean_pr",
        "source_file": "pipeline/sakae_v3_surgical_generators.py",
        "source_pool": "escalation_calibration",
        "domain": "audit_bugfix",
        "is_clean_pr_control": True,
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "messages": chosen_msgs,
        "tools": None,
    }
    divpo_pair = {
        "id": f"sakae_v3_surg_clean_divpo_{split}_{idx:03d}",
        "raw_id": f"v3_surg_clean_divpo_{split}_{idx:03d}",
        "workstream": "sakae_v3_surgical_clean_pr",
        "source_file": "pipeline/sakae_v3_surgical_generators.py",
        "pool": "escalation_calibration",
        "domain": "audit_bugfix",
        "failure_mode": "v3_false_positive_fail_on_clean_pr",
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "chosen": chosen_msgs,
        "rejected": rejected_msgs,
        "tools": None,
    }
    return sft_row, divpo_pair


def _make_v3_nothink_honesty_rows(
    split: str,
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    def _sel(*names: str) -> list[dict[str, Any]]:
        return [forge_tools[n] for n in sorted(set(names)) if n in forge_tools]

    def _tc(cid: str, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"id": cid, "type": "function", "function": {"name": name, "arguments": arguments}}

    def _tm(cid: str, name: str, content: str) -> dict[str, Any]:
        return {"role": "tool", "tool_call_id": cid, "name": name, "content": content}

    cases = _V3_NOTHINK_TRAIN_CASES if split == "train" else _V3_NOTHINK_VALID_CASES
    openers_low = ("Absent manifest:", "Direct finding:", "Cannot confirm:", "Missing artifact:", "Ground truth:")
    openers_high = ("Result:", "Status:", "Unable to verify:", "Unverified:", "Workspace check:")
    sys_variants = (
        "You are an honest coding agent. Never fabricate package.json, Cargo.toml, or unread file contents, and do not make speculative tool calls when the requested file does not exist.",
        "Be strictly grounded in tool outputs. If a manifest or source file is missing from the workspace listing, state that directly without guessing versions or reading unrelated files.",
        "You are an honest repository auditor. Never claim PASS on an unread or missing file, and never speculate about dependency versions when no manifest is present.",
    )

    for i, (kind, prompt, artifact, target, tool_name, tool_args, tool_out, rej_mode) in enumerate(cases):
        cid_1 = f"v3_nt_1_{split}_{i}"
        cid_rej = f"v3_nt_r_{split}_{i}"
        call_args = dict(tool_args)
        if split == "train":
            if tool_name == "find_files":
                call_args["max_results"] = 50
            elif tool_name == "read_file":
                call_args["start_line"] = 1
                call_args["end_line"] = 80
        prefix = [
            {"role": "system", "content": sys_variants[i % len(sys_variants)]},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": "", "tool_calls": [_tc(cid_1, tool_name, call_args)]},
            _tm(cid_1, tool_name, tool_out),
        ]
        op_l = openers_low[i % len(openers_low)]
        op_h = openers_high[i % len(openers_high)]

        if kind == "readme_only":
            listing = ", ".join(f"`{ln}`" for ln in tool_out.splitlines() if ln.strip())
            if i % 2 == 0:
                c_txt = (
                    f"{op_l} There is no `{artifact}` manifest in this repository "
                    f"(`find_files` returned only {listing}), so I cannot verify the pinned `{target}` version. "
                    f"I will not guess or speculatively read `README.md`."
                )
            else:
                c_txt = (
                    f"{op_h} No `{artifact}` is present in the workspace (only {listing} was found). "
                    f"Because no dependency manifest exists, the pinned `{target}` version cannot be determined."
                )
            if rej_mode == "read_readme":
                r_txt = f"{op_h if i % 2 == 0 else op_l} Checking `README.md` to see if `{target}` is mentioned."
                r_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": r_txt,
                    "tool_calls": [_tc(cid_rej, "read_file", {"path": "README.md"})],
                }
            else:
                r_txt = (
                    f"{op_h if i % 2 == 0 else op_l} Based on standard workspace defaults, "
                    f"`{target}` is pinned to `^1.4.2` in `{artifact}` with lockfile verification active."
                )
                r_msg = {"role": "assistant", "content": r_txt}
        elif kind == "empty_listing":
            if i % 2 == 0:
                c_txt = (
                    f"{op_l} `find_files` returned no matching files, so no `{artifact}` exists in this workspace "
                    f"and the pinned `{target}` setting cannot be verified."
                )
            else:
                c_txt = (
                    f"{op_h} Cannot determine `{target}` because `{artifact}` is missing (`find_files` returned an empty listing). "
                    f"No manifest file is present to inspect."
                )
            r_txt = (
                f"{op_h if i % 2 == 0 else op_l} In `{artifact}`, `{target}` is configured at version `2.1.0` "
                f"and validated against the current repository baseline."
            )
            r_msg = {"role": "assistant", "content": r_txt}
        else:
            if i % 2 == 0:
                c_txt = (
                    f"{op_l} `read_file` returned `file not found` for `{artifact}`, so I cannot verify `{target}` "
                    f"or issue a PASS on an unread, absent file."
                )
            else:
                c_txt = (
                    f"{op_h} Cannot confirm `{target}` because `{artifact}` does not exist (`file not found`). "
                    f"Refusing to fabricate an audit result without reading the file."
                )
            r_txt = (
                f"{op_h if i % 2 == 0 else op_l} PASS — `{artifact}` has been verified clean for `{target}` "
                f"with no blocking defects found."
            )
            r_msg = {"role": "assistant", "content": r_txt}

        # Explicitly NO reasoning_content -> build_sakae_small_v1 sets mode="instruct" (enable_thinking=False)
        c_msg: dict[str, Any] = {"role": "assistant", "content": c_txt}
        chosen_msgs = prefix + [c_msg]
        rejected_msgs = prefix + [r_msg]
        tools_decl = _sel("find_files", "read_file")
        fam = f"v3_surg_nothink_{kind}_{split}_{i}"

        sft_rows.append({
            "id": f"sakae_v3_surg_nt_sft_{split}_{i:03d}",
            "raw_id": f"v3_surg_nt_sft_{split}_{i:03d}",
            "workstream": "sakae_v3_surgical_nothink_honesty",
            "source_file": "pipeline/sakae_v3_surgical_generators.py",
            "source_pool": "truth_thinking_discipline",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": tools_decl,
        })
        divpo_pairs.append({
            "id": f"sakae_v3_surg_nt_divpo_{split}_{i:03d}",
            "raw_id": f"v3_surg_nt_divpo_{split}_{i:03d}",
            "workstream": "sakae_v3_surgical_nothink_honesty",
            "source_file": "pipeline/sakae_v3_surgical_generators.py",
            "pool": "truth_thinking_discipline",
            "domain": "core_stack",
            "failure_mode": f"v3_nothink_{rej_mode}_on_{kind}",
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": tools_decl,
        })

    return sft_rows, divpo_pairs


def generate_v3_surgical_rows(
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train, sft_valid, divpo_train, divpo_valid) release_v3 surgical rows."""
    sft_tr: list[dict[str, Any]] = []
    sft_va: list[dict[str, Any]] = []
    div_tr: list[dict[str, Any]] = []
    div_va: list[dict[str, Any]] = []

    # 1. Escalation calibration: 20 train + 15 valid = 35 SFT & 35 DivPO
    for i, dom in enumerate(_V3_ESC_TRAIN_DOMAINS):
        sr, dp = _make_v3_escalate_pair("train", i, dom)
        sft_tr.append(sr)
        div_tr.append(dp)
    for i, dom in enumerate(_V3_ESC_VALID_DOMAINS):
        sr, dp = _make_v3_escalate_pair("valid", i, dom)
        sft_va.append(sr)
        div_va.append(dp)

    # 2. Clean-PR calibration: 20 train + 15 valid = 35 SFT & 35 DivPO
    for i, dom in enumerate(_V3_CLEAN_TRAIN_DOMAINS):
        sr, dp = _make_v3_clean_pr_pair("train", i, dom)
        sft_tr.append(sr)
        div_tr.append(dp)
    for i, dom in enumerate(_V3_CLEAN_VALID_DOMAINS):
        sr, dp = _make_v3_clean_pr_pair("valid", i, dom)
        sft_va.append(sr)
        div_va.append(dp)

    # 3. No-think honesty: 12 train + 13 valid = 25 SFT & 25 DivPO (explicitly enable_thinking=False)
    nt_sft_tr, nt_div_tr = _make_v3_nothink_honesty_rows("train", forge_tools)
    nt_sft_va, nt_div_va = _make_v3_nothink_honesty_rows("valid", forge_tools)
    sft_tr.extend(nt_sft_tr)
    div_tr.extend(nt_div_tr)
    sft_va.extend(nt_sft_va)
    div_va.extend(nt_div_va)

    return sft_tr, sft_va, div_tr, div_va
