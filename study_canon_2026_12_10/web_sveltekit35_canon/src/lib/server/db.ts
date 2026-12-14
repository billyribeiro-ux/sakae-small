import { DATABASE_URL } from "$app/env/private";
import { pgTable, text, timestamp, uuid } from "drizzle-orm/pg-core";
import { drizzle } from "drizzle-orm/postgres-js";
import postgres from "postgres";

/** Drizzle 0.45.4 + postgres@4.3.0: always use `withTimezone: true` (`timestamptz`) for Date columns. */
export const incidentsTable = pgTable("incidents", {
  id: uuid("id").primaryKey().defaultRandom(),
  title: text("title").notNull(),
  service: text("service").notNull(),
  severity: text("severity").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export function createDb(connectionString: string = DATABASE_URL) {
  const client = postgres(connectionString, { max: 5, prepare: false });
  return drizzle(client, { schema: { incidentsTable } });
}
