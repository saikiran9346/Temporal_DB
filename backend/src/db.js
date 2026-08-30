// src/db.js
//
// FIX: Removed process.exit(1) from pool.on('error').
//
// The original code called process.exit() on any unexpected pool error,
// which killed the ENTIRE Express server if a single idle client had a
// network blip. Now it just logs — transient errors are safe to ignore,
// and the pool will create a new connection automatically.

import pg     from "pg";
import dotenv from "dotenv";
dotenv.config();

const { Pool } = pg;

const pool = new Pool({
  host:                    process.env.DB_HOST,
  port:                    Number(process.env.DB_PORT),
  database:                process.env.DB_NAME,
  user:                    process.env.DB_USER,
  password:                process.env.DB_PASSWORD,
  max:                     15,
  idleTimeoutMillis:       30000,
  connectionTimeoutMillis: 3000,
});

// FIX: was process.exit(1) — that kills the server on a transient error.
// Just log it; the pool handles reconnection automatically.
pool.on("error", (err) => {
  console.error("Unexpected pool error (client will be replaced):", err.message);
});

export const query = (text, params) => pool.query(text, params);
export default pool;
