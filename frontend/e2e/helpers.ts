import { execFileSync } from "node:child_process";
import { createHmac } from "node:crypto";

// Development emails are not sent; the test reads the newest link from the outbox table.
// Requires E2E_PSQL_ARGS, e.g. "-h /tmp -U postgres -d bos_e2e".
export function latestEmailToken(to: string, subject: string): string {
  const args = (process.env.E2E_PSQL_ARGS ?? "-h /tmp -U postgres -d bos_e2e").split(" ");
  const sql =
    "select payload->>'body' from outbox where topic='email.send' and payload->>'to'=$$" + to.toLowerCase() +
    "$$ and payload->>'subject' ilike $$%" + subject + "%$$ order by created_at desc, id desc limit 1";
  const body = execFileSync("psql", [...args, "-tAc", sql], { encoding: "utf8" });
  const m = body.match(/token=([A-Za-z0-9_\-.]+)/);
  if (!m) throw new Error(`No ${subject} email for ${to}`);
  return m[1];
}

function base32(secret: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of secret.replace(/=+$/, "").toUpperCase()) bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  const bytes = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) bytes.push(parseInt(bits.slice(i, i + 8), 2));
  return Buffer.from(bytes);
}

/** RFC 6238 TOTP (SHA-1, 30 s, 6 digits). */
export function totp(secret: string, offsetSteps = 0): string {
  const counter = Math.floor(Date.now() / 1000 / 30) + offsetSteps;
  const msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(counter));
  const h = createHmac("sha1", base32(secret)).update(msg).digest();
  const o = h[h.length - 1] & 0xf;
  const code = ((h.readUInt32BE(o) & 0x7fffffff) % 1_000_000).toString();
  return code.padStart(6, "0");
}

export const PASSWORD = "correct horse battery staple";
export const unique = () => Math.random().toString(36).slice(2, 8);
