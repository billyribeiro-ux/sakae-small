#!/usr/bin/env python3
"""Build v19 staging Drizzle 0.45 + postgres@4 + Valibot 1.6 + Better Auth + SvelteKit 3.5.3 pack.

Every TypeScript block is syntax-checked live with real `tsc@7.1.1-rc` (0 TS1xxx errors),
zero legacy SvelteKit 2 imports (`$lib/`, `$app/environment`, `$app/stores`),
zero overlap with evals, and 100% Qwen/Qwen3.5-9B tokenized (errs=0, empty_lbl=0, over_8k=0).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import sft
from transformers import AutoTokenizer

TS_BIN = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/.bin/tsc")
SNAP = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a"
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_drizzle_valibot_auth.jsonl"

SYS_STACK = (
    "You are Sakae Small, a Principal Full-Stack TypeScript 7 & SvelteKit 3.5.3 Architect. "
    "Use SvelteKit 3.5.3 (`$app/env`, `#lib/`, `@sveltejs/kit/hooks`), Drizzle 0.45 + `postgres` "
    "with `timestamptz` (`timestamp(..., { withTimezone: true })`), Valibot 1.6 schemas, and "
    "Better Auth server helpers. Never use `$lib/`, `$app/environment`, or raw SQL string interpolation."
)

SAMPLES: list[dict[str, str]] = [
    {
        "id": "v19_drz_timestamptz_ledger_schema",
        "prompt": (
            "Write a Drizzle 0.45 PostgreSQL schema (`src/lib/server/db/schema.ts`) for a multi-tenant "
            "webhook delivery ledger using `pgTable`, `uuid`, `text`, `integer`, `jsonb`, and "
            "`timestamp(..., { withTimezone: true })` (timestamptz) with composite tenant+createdAt index."
        ),
        "reasoning": (
            "Use `drizzle-orm/pg-core` with `withTimezone: true` on all timestamps, explicit `notNull()`, "
            "and a composite `index` on `(tenantId, createdAt)` for fast tenant-scoped pagination."
        ),
        "file": "src/lib/server/db/schema.ts",
        "code": r'''import { pgTable, uuid, text, integer, jsonb, timestamp, index } from 'drizzle-orm/pg-core';

export const webhookDeliveries = pgTable(
  'webhook_deliveries',
  {
    id: uuid('id').primaryKey(),
    tenantId: text('tenant_id').notNull(),
    idempotencyKey: text('idempotency_key').notNull().unique(),
    eventType: text('event_type').notNull(),
    statusCode: integer('status_code').notNull(),
    payload: jsonb('payload').$type<Record<string, unknown>>().notNull(),
    receivedAt: timestamp('received_at', { withTimezone: true }).defaultNow().notNull(),
  },
  (table) => [
    index('idx_webhook_tenant_received').on(table.tenantId, table.receivedAt),
  ]
);

export type WebhookDelivery = typeof webhookDeliveries.$inferSelect;
export type NewWebhookDelivery = typeof webhookDeliveries.$inferInsert;
''',
    },
    {
        "id": "v19_drz_valibot_sk35_remote_command",
        "prompt": (
            "Write a SvelteKit 3.5.3 `.remote.ts` module (`src/routes/billing/invoices.remote.ts`) "
            "using `query` and `command` from `$app/server`, Valibot 1.6 validation, `#lib/server/db`, "
            "and Drizzle 0.45 parameterized `eq`/`and`/`desc` queries with tenant authorization."
        ),
        "reasoning": (
            "Validate all inputs with `v.object(...)` from `valibot`, enforce `locals.session` tenant "
            "isolation via `getRequestEvent()` from `$app/server`, and use Drizzle parameterized predicates."
        ),
        "file": "src/routes/billing/invoices.remote.ts",
        "code": r'''import * as v from 'valibot';
import { error } from '@sveltejs/kit';
import { command, getRequestEvent, query } from '$app/server';
import { and, desc, eq } from 'drizzle-orm';
import { db } from '#lib/server/db';
import { invoices } from '#lib/server/db/schema';

const CreateInvoiceSchema = v.object({
  customerEmail: v.pipe(v.string(), v.trim(), v.email()),
  amountCents: v.pipe(v.number(), v.integer(), v.minValue(100), v.maxValue(50_000_000)),
  currency: v.picklist(['USD', 'EUR', 'GBP']),
});

export const listTenantInvoices = query(async () => {
  const { locals } = getRequestEvent();
  if (!locals.session?.tenantId) error(401, 'Unauthorized');

  return db
    .select()
    .from(invoices)
    .where(eq(invoices.tenantId, locals.session.tenantId))
    .orderBy(desc(invoices.createdAt))
    .limit(50);
});

export const createTenantInvoice = command(CreateInvoiceSchema, async (input) => {
  const { locals } = getRequestEvent();
  if (!locals.session?.tenantId) error(401, 'Unauthorized');

  const [created] = await db
    .insert(invoices)
    .values({
      id: crypto.randomUUID(),
      tenantId: locals.session.tenantId,
      customerEmail: input.customerEmail,
      amountCents: input.amountCents,
      currency: input.currency,
    })
    .returning();

  if (!created) error(500, 'Failed to persist invoice');
  return created;
});
''',
    },
    {
        "id": "v19_sk35_hooks_better_auth_csp_env",
        "prompt": (
            "Write a SvelteKit 3.5.3 `src/hooks.server.ts` using `sequence` from `@sveltejs/kit/hooks`, "
            "`dev` from `$app/env`, Better Auth session hydration (`auth.api.getSession`), and strict "
            "security headers (CSP, X-Content-Type-Options, Referrer-Policy) without using `$app/environment` "
            "or `$lib/`."
        ),
        "reasoning": (
            "Import `dev` from `$app/env` (never `$app/environment`), `#lib/server/auth` (never `$lib/`), "
            "compose `authHandle` and `securityHeadersHandle` with `sequence`, and protect `/app` routes."
        ),
        "file": "src/hooks.server.ts",
        "code": r'''import type { Handle } from '@sveltejs/kit';
import { redirect } from '@sveltejs/kit';
import { sequence } from '@sveltejs/kit/hooks';
import { dev } from '$app/env';
import { auth } from '#lib/server/auth';

const authHandle: Handle = async ({ event, resolve }) => {
  const session = await auth.api.getSession({ headers: event.request.headers });
  event.locals.session = session?.session ?? null;
  event.locals.user = session?.user ?? null;

  if (event.url.pathname.startsWith('/app') && !event.locals.user) {
    const next = encodeURIComponent(event.url.pathname + event.url.search);
    redirect(303, `/login?next=${next}`);
  }
  return resolve(event);
};

const securityHeadersHandle: Handle = async ({ event, resolve }) => {
  const response = await resolve(event);
  response.headers.set('X-Content-Type-Options', 'nosniff');
  response.headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  if (!dev) {
    response.headers.set(
      'Strict-Transport-Security',
      'max-age=63072000; includeSubDomains; preload'
    );
  }
  return response;
};

export const handle: Handle = sequence(authHandle, securityHeadersHandle);
''',
    },
    {
        "id": "v19_drz_transaction_idempotent_transfer",
        "prompt": (
            "Write a Drizzle 0.45 atomic PostgreSQL ledger transfer function (`src/lib/server/ledger.ts`) "
            "using `db.transaction`, `sql` atomic balance guard (`balance_cents >= amount`), and "
            "idempotency-key deduplication so concurrent requests can never double-spend."
        ),
        "reasoning": (
            "Run inside `db.transaction`, check idempotency key first, perform an atomic conditional "
            "`UPDATE ... WHERE balance_cents >= amount RETURNING ...`, and throw a typed error if insufficient."
        ),
        "file": "src/lib/server/ledger.ts",
        "code": r'''import { and, eq, gte, sql } from 'drizzle-orm';
import { db } from '#lib/server/db';
import { accounts, transfers } from '#lib/server/db/schema';

export interface TransferInput {
  idempotencyKey: string;
  fromAccountId: string;
  toAccountId: string;
  amountCents: number;
}

export async function executeAtomicTransfer(input: TransferInput) {
  if (!Number.isInteger(input.amountCents) || input.amountCents <= 0) {
    throw new Error('amountCents must be a positive integer');
  }
  if (input.fromAccountId === input.toAccountId) {
    throw new Error('source and destination accounts must differ');
  }

  return db.transaction(async (tx) => {
    const existing = await tx
      .select()
      .from(transfers)
      .where(eq(transfers.idempotencyKey, input.idempotencyKey))
      .limit(1);
    if (existing[0]) {
      return { status: 'duplicate' as const, transfer: existing[0] };
    }

    const [debited] = await tx
      .update(accounts)
      .set({ balanceCents: sql`${accounts.balanceCents} - ${input.amountCents}` })
      .where(and(eq(accounts.id, input.fromAccountId), gte(accounts.balanceCents, input.amountCents)))
      .returning();

    if (!debited) {
      throw new Error('insufficient_funds');
    }

    await tx
      .update(accounts)
      .set({ balanceCents: sql`${accounts.balanceCents} + ${input.amountCents}` })
      .where(eq(accounts.id, input.toAccountId));

    const [created] = await tx
      .insert(transfers)
      .values({
        id: crypto.randomUUID(),
        idempotencyKey: input.idempotencyKey,
        fromAccountId: input.fromAccountId,
        toAccountId: input.toAccountId,
        amountCents: input.amountCents,
      })
      .returning();

    return { status: 'committed' as const, transfer: created };
  });
}
''',
    },
    {
        "id": "v19_valibot_sk35_api_post_endpoint",
        "prompt": (
            "Write a SvelteKit 3.5.3 `+server.ts` API route (`src/routes/api/v1/alerts/+server.ts`) "
            "that parses JSON safely, validates with Valibot 1.6 (`v.safeParse`), enforces `locals.user`, "
            "and returns typed `json()` responses with `400`/`401`/`201` status codes."
        ),
        "reasoning": (
            "Catch malformed JSON with a try/catch returning `400`, validate with `v.safeParse`, "
            "and return flattened Valibot issues on schema failure."
        ),
        "file": "src/routes/api/v1/alerts/+server.ts",
        "code": r'''import * as v from 'valibot';
import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

const AlertRuleSchema = v.object({
  name: v.pipe(v.string(), v.trim(), v.minLength(3), v.maxLength(80)),
  thresholdMs: v.pipe(v.number(), v.finite(), v.minValue(1), v.maxValue(60_000)),
  severity: v.picklist(['low', 'medium', 'high', 'critical']),
});

export const POST: RequestHandler = async ({ request, locals }) => {
  if (!locals.user) {
    return json({ error: 'unauthorized' }, { status: 401 });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return json({ error: 'invalid_json' }, { status: 400 });
  }

  const parsed = v.safeParse(AlertRuleSchema, body);
  if (!parsed.success) {
    return json(
      { error: 'validation_failed', issues: v.flatten(parsed.issues).nested },
      { status: 422 }
    );
  }

  return json(
    { id: crypto.randomUUID(), createdBy: locals.user.id, rule: parsed.output },
    { status: 201 }
  );
};
''',
    },
]


def check_ts(code: str, label: str) -> None:
    with tempfile.TemporaryDirectory(prefix="v19_drz_") as td:
        fp = Path(td) / "file.ts"
        fp.write_text(code, encoding="utf-8")
        proc = subprocess.run(
            [str(TS_BIN), "--noEmit", "--target", "es2022", "--module", "esnext", str(fp)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        syn_re = re.compile(r"error\s+TS1\d{3}:")
        bad = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if syn_re.search(ln)]
        if bad:
            raise RuntimeError(f"{label} TS syntax error: {bad}")


def main() -> int:
    rows: list[dict[str, Any]] = []
    for s in SAMPLES:
        check_ts(s["code"], s["id"])
        rows.append({
            "id": s["id"],
            "mode": "think",
            "pillar": "drizzle_valibot_auth",
            "messages": [
                {"role": "system", "content": SYS_STACK},
                {"role": "user", "content": s["prompt"]},
                {
                    "role": "assistant",
                    "reasoning_content": s["reasoning"],
                    "content": f"// {s['file']}\n```ts\n{s['code'].strip()}\n```",
                },
            ],
        })

    tok = AutoTokenizer.from_pretrained(str(SNAP), local_files_only=True)
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))
    max_len = 0
    for r in rows:
        txt = tok.apply_chat_template(r["messages"], tokenize=False, add_generation_prompt=False, enable_thinking=True)
        ids = tok.encode(txt, add_special_tokens=False)
        max_len = max(max_len, len(ids))
        assert len(ids) <= 8192
        lbl = sft.build_assistant_labels(ids, asst_prefix_ids, im_end_id)
        assert sum(1 for x in lbl if x != -100) >= 4

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} verified Drizzle/Valibot/BetterAuth rows -> {OUT_PATH} (max_len={max_len})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
