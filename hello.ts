import { attachDatabasePool } from "@neon/functions";
import { Pool } from "pg";

// Reuse a small module-scope node-postgres pool across requests on the isolate.
const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
  max: 5,
});
attachDatabasePool(pool);

export default async function hello(): Promise<Response> {
  try {
    const dbRes = await pool.query<{ database: string; server_time: string }>(
      "SELECT current_database() AS database, NOW()::text AS server_time"
    );
    const meta = dbRes.rows[0];

    let playersCount = 0;
    const regRes = await pool.query<{ tbl: string | null }>(
      "SELECT to_regclass('public.players')::text AS tbl"
    );
    if (regRes.rows[0]?.tbl) {
      const cntRes = await pool.query<{ cnt: string }>("SELECT COUNT(*)::text AS cnt FROM players");
      playersCount = Number(cntRes.rows[0]?.cnt ?? 0);
    }

    return Response.json({
      ok: true,
      service: "neon-function",
      function: "hello",
      branch: process.env.NEON_BRANCH || null,
      branch_id: process.env.NEON_BRANCH_ID || null,
      database: meta?.database || null,
      server_time: meta?.server_time || null,
      players_count: playersCount,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Database query failed";
    return Response.json(
      { ok: false, service: "neon-function", function: "hello", error: message },
      { status: 500 }
    );
  }
}
