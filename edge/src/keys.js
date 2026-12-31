/**
 * Who is calling, and may they still today?
 *
 * Each app has its own key and daily limit (`api_keys`); only the SHA-256 of a key is stored. Two rows stand for callers
 * without one: `website` (the site's own pages) and `no-key` (apps without a key yet; switched off, a key is required).
 *
 * A key's row is kept in memory for a minute. Use is counted exactly inside one copy of the Worker and written to the
 * database one time in five, five at once: D1's free plan allows 100,000 written rows a day, as many as the requests
 * themselves. So a limit is met within a few percent, not to the request.
 */
import { problem } from "./replies.js";

const KEEP_MS = 60_000;
const MAX_KEPT = 1000;
const COUNT_EVERY = 5;
const KEY = /^rone_[0-9a-f]{40}$/;

const kept = new Map();

export const forgetKeys = () => kept.clear();

const hex = (bytes) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");

export async function hashKey(key) {
	return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key))));
}

export async function createKey() {
	const key = `rone_${hex(crypto.getRandomValues(new Uint8Array(20)))}`;
	return { key, hash: await hashKey(key) };
}

async function lookUp(env, hash, now) {
	const day = new Date(now).toISOString().slice(0, 10);
	const known = kept.get(hash);
	if (known && known.day === day && now - known.readAt < KEEP_MS) return known;
	const row = await env.DB.prepare(
		"SELECT k.id, k.daily_limit, k.active, COALESCE(u.requests, 0) AS used FROM api_keys k LEFT JOIN usage u ON u.key_id = k.id AND u.day = ? WHERE k.key_hash = ?",
	).bind(day, hash).first();
	// Use counted here may not be written yet, so the higher number wins.
	const used = known && known.day === day ? Math.max(known.used, row?.used ?? 0) : (row?.used ?? 0);
	const entry = { day, readAt: now, id: row?.id ?? null, active: Boolean(row?.active), limit: row?.daily_limit ?? 0, used };
	if (kept.size >= MAX_KEPT) kept.clear();
	kept.set(hash, entry);
	return entry;
}

async function count(env, entry) {
	try {
		await env.DB.prepare(
			"INSERT INTO usage (day, key_id, requests) VALUES (?1, ?2, ?3) ON CONFLICT (day, key_id) DO UPDATE SET requests = requests + ?3",
		).bind(entry.day, entry.id, COUNT_EVERY).run();
	} catch (error) {
		console.error(`use not counted: ${error.message}`);
	}
}

/** `{ refusal }` when the caller must be turned away, else `{ headers }` to put on the answer. */
export async function checkCaller(request, env, ctx, now) {
	const key = request.headers.get("x-api-key");
	const invalid = () => problem(401, "INVALID_API_KEY", "This API key is not valid or has been switched off.");
	if (key !== null && !KEY.test(key)) return { refusal: invalid() };

	const fromSite = request.headers.get("sec-fetch-site") === "same-origin";
	let entry;
	try {
		entry = await lookUp(env, key ? await hashKey(key) : fromSite ? "website" : "no-key", now);
	} catch (error) {
		// The data is public: a database failure must not take every app down.
		console.error(`key not checked: ${error.message}`);
		return { headers: {} };
	}
	if (!entry.active) {
		if (key) return { refusal: invalid() };
		return { refusal: problem(401, "API_KEY_REQUIRED", "Send your app's API key in the X-API-Key header.", `Keys are free: ${env.PUBLIC_URL}/api`) };
	}

	const limit = { "x-ratelimit-limit": String(entry.limit) };
	if (entry.used >= entry.limit) {
		const midnight = Date.parse(`${entry.day}T00:00:00Z`) + 86_400_000;
		const headers = { ...limit, "x-ratelimit-remaining": "0", "retry-after": String(Math.max(1, Math.ceil((midnight - now) / 1000))) };
		const message = key ? "This key has used its requests for today." : "Requests without a key have used their shared limit for today. Send your own key in the X-API-Key header.";
		return { refusal: problem(429, "DAILY_LIMIT_REACHED", message, "The limit starts again at 00:00 UTC.", headers) };
	}
	entry.used += 1;
	if (Math.random() * COUNT_EVERY < 1) ctx.waitUntil(count(env, entry));
	return { headers: { ...limit, "x-ratelimit-remaining": String(entry.limit - entry.used) } };
}
