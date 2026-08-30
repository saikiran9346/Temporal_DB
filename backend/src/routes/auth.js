// src/routes/auth.js
import { Router } from "express";
import bcrypt from "bcryptjs";
import jwt from "jsonwebtoken";
import { query } from "../db.js";

const router = Router();
const SALT_ROUNDS = 12;

// ── POST /auth/register ──────────────────────────────────────
router.post("/register", async (req, res) => {
  const { username, email, password } = req.body;

  if (!username || !email || !password) {
    return res.status(400).json({ error: "username, email and password are required" });
  }
  if (password.length < 6) {
    return res.status(400).json({ error: "Password must be at least 6 characters" });
  }

  try {
    const hash = await bcrypt.hash(password, SALT_ROUNDS);

    const { rows } = await query(
      `INSERT INTO users (username, email, password_hash, wallet_balance)
       VALUES ($1, $2, $3, 100000.00)
       RETURNING id, username, email, wallet_balance, created_at`,
      [username.trim(), email.trim().toLowerCase(), hash]
    );

    const user = rows[0];
    const token = jwt.sign(
      { id: user.id, username: user.username },
      process.env.JWT_SECRET,
      { expiresIn: "7d" }
    );

    res.status(201).json({
      message: "Account created! You have ₹1,00,000 paper money.",
      token,
      user: {
        id:             user.id,
        username:       user.username,
        email:          user.email,
        wallet_balance: user.wallet_balance,
      },
    });

  } catch (err) {
    if (err.code === "23505") {  // unique violation
      return res.status(409).json({ error: "Username or email already exists" });
    }
    console.error("POST /auth/register:", err.message);
    res.status(500).json({ error: "Registration failed" });
  }
});

// ── POST /auth/login ─────────────────────────────────────────
router.post("/login", async (req, res) => {
  const { username, password } = req.body;

  if (!username || !password) {
    return res.status(400).json({ error: "username and password are required" });
  }

  try {
    const { rows } = await query(
      `SELECT id, username, email, password_hash, wallet_balance
       FROM users WHERE username = $1`,
      [username.trim()]
    );

    if (rows.length === 0) {
      return res.status(401).json({ error: "Invalid credentials" });
    }

    const user = rows[0];
    const valid = await bcrypt.compare(password, user.password_hash);

    if (!valid) {
      return res.status(401).json({ error: "Invalid credentials" });
    }

    // Update last_login
    await query(`UPDATE users SET last_login = NOW() WHERE id = $1`, [user.id]);

    const token = jwt.sign(
      { id: user.id, username: user.username },
      process.env.JWT_SECRET,
      { expiresIn: "7d" }
    );

    res.json({
      token,
      user: {
        id:             user.id,
        username:       user.username,
        email:          user.email,
        wallet_balance: parseFloat(user.wallet_balance),
      },
    });

  } catch (err) {
    console.error("POST /auth/login:", err.message);
    res.status(500).json({ error: "Login failed" });
  }
});

// ── GET /auth/me ─────────────────────────────────────────────
import { requireAuth } from "../middleware/auth.js";

router.get("/me", requireAuth, async (req, res) => {
  try {
    const { rows } = await query(
      `SELECT id, username, email, wallet_balance, created_at, last_login
       FROM users WHERE id = $1`,
      [req.user.id]
    );

    if (!rows.length) return res.status(404).json({ error: "User not found" });

    res.json({ user: rows[0] });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

export default router;
