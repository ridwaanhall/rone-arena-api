/**
 * The gate: who is calling, and may they still today? The checks, in order (the firewall's speed limit comes before them):
 * room left today, a real key, an app that is on, allowance left. The admin page shows the same list.
 *
 * An app's row is kept in memory for a minute. Use is counted exactly inside one copy of the Worker. Every call is written
 * to the database while the day is known to be quiet; past EXACT_UNTIL only one in five, five at once: D1's free plan allows 100,000 written
 * rows a day and one count writes two. So on a busy day a limit is met within a few percent, not to the request.
 */
import { APPS_STOP_AT, DAY, NO_KEY, NO_KEY_STOPS_AT, REFUSED, WEBSITE, dayOf, hasEnded, hashKey, limitOn, startOf } from "./apps.js";
import { problem } from "./replies.js";

const KEEP_MS = 60_000;
const MAX_KEPT = 1000;
const COUNT_EVERY = 5;
const EXACT_UNTIL = 10_000;
const KEY_SEEN_MS = 3_600_000;
// Any script can say that it is our website, so one visitor gets this much of the website's share in a day. High enough for a
// shared address (a school, a phone network). Counted in this copy of the Worker alone, and an address is never written down.
const VISITOR_LIMIT = 1000;
// Our other site, whose pages call from the visitor's browser, where no key can be kept secret.
const ACADEMY = "https://arena-academy.rone.dev";
const KEY = /^rone_[0-9a-f]{40}$/;

const kept = new Map();
// Today's use as this copy of the Worker knows it, by app: two keys of one app share it. `total` is everyone's.
const newDay = (day) => ({ day, used: new Map(), visitors: new Map(), total: 0 });
let today = newDay("");

export function forgetKeys() {
	kept.clear();
	today = newDay("");
}

const COLUMNS = "a.*, COALESCE(u.requests, 0) AS used, (SELECT COALESCE(SUM(requests + refused), 0) FROM usage WHERE day = ?1) AS total";
const BY_KEY = `SELECT ${COLUMNS}, k.ends_at, k.used_at FROM app_keys k JOIN apps a ON a.id = k.app_id LEFT JOIN usage u ON u.app_id = a.id AND u.day = ?1 WHERE k.key_hash = ?2`;
const BY_ID = `SELECT ${COLUMNS} FROM apps a LEFT JOIN usage u ON u.app_id = a.id AND u.day = ?1 WHERE a.id = ?2`;

/** `who` is a key's hash or the number of one of our own rows. `null` when there is no such app. */
async function lookUp(env, ctx, who, day, now) {
	const known = kept.get(who);
	if (known && known.day === day && now - known.readAt < KEEP_MS) return known.app;
	const app = await env.DB.prepare(typeof who === "number" ? BY_ID : BY_KEY).bind(day, who).first();
	if (kept.size >= MAX_KEPT) kept.clear();
	kept.set(who, { day, readAt: now, app });
	if (!app) return null;
	// Use counted here may not be written yet, so the higher number wins.
	today.used.set(app.id, Math.max(today.used.get(app.id) ?? 0, app.used));
	today.total = Math.max(today.total, app.total);
	today.known = true;
	if (typeof who === "string" && now - (app.used_at ?? 0) > KEY_SEEN_MS) {
		ctx.waitUntil(write(env, [env.DB.prepare("UPDATE app_keys SET used_at = ? WHERE key_hash = ?").bind(now, who)]));
	}
	return app;
}

async function write(env, statements) {
	try {
		await env.DB.batch(statements);
	} catch (error) {
		console.error(`use not counted: ${error.message}`);
	}
}

/** Count one call. `what` is an address or, for a refusal, "!CODE". */
export function tally(env, ctx, now, app, what, same = false) {
	const refused = what.startsWith("!");
	today.total += 1;
	const weight = today.known && today.total <= EXACT_UNTIL ? 1 : COUNT_EVERY;
	if (Math.random() * weight >= 1) return;
	const day = dayOf(now);
	const at = new Date(now);
	ctx.waitUntil(write(env, [
		env.DB.prepare(
			"INSERT INTO usage (day, app_id, requests, refused, last_at) VALUES (?1, ?2, ?3, ?4, ?5) ON CONFLICT (day, app_id) DO UPDATE SET requests = requests + ?3, refused = refused + ?4, last_at = ?5",
		).bind(day, app, refused ? 0 : weight, refused ? weight : 0, now),
		env.DB.prepare(
			`INSERT INTO calls (day, app_id, hour, what, n, same, minutes) VALUES (?1, ?2, ?3, ?4, ?5, ?6, json_object(?7, ?5))
			ON CONFLICT (day, app_id, hour, what) DO UPDATE SET n = n + ?5, same = same + ?6, minutes = json_set(minutes, '$."' || ?7 || '"', COALESCE(json_extract(minutes, '$."' || ?7 || '"'), 0) + ?5)`,
		).bind(day, app, at.getUTCHours(), what, weight, same ? weight : 0, String(at.getUTCMinutes())),
	]));
}

const refuse = (app, status, code, ...rest) => ({ app, code, refusal: problem(status, code, ...rest) });

/** `{ app, code, refusal }` when the caller must be turned away, else `{ app, headers }` with headers for the answer. */
export async function checkCaller(request, env, ctx, now, keysOnly = false) {
	const key = request.headers.get("x-api-key");
	const invalid = (app = REFUSED) => refuse(app, 401, "INVALID_API_KEY", "This API key is not valid or has ended.");
	if (key !== null && !KEY.test(key)) return invalid();

	const day = dayOf(now);
	if (today.day !== day) today = newDay(day);
	const fromSite = request.headers.get("sec-fetch-site") === "same-origin" || request.headers.get("origin") === ACADEMY;
	const who = key ? await hashKey(key) : fromSite ? WEBSITE : NO_KEY;
	let app;
	try {
		app = await lookUp(env, ctx, who, day, now);
	} catch (error) {
		// The data is public: a database failure must not take every app down.
		console.error(`key not checked: ${error.message}`);
		return { app: null, headers: {} };
	}

	const reset = startOf(day) + DAY;
	const visitor = who === WEBSITE && request.headers.get("cf-connecting-ip");
	const visits = visitor ? (today.visitors.get(visitor) ?? 0) + 1 : 0;
	if (visitor) {
		if (today.visitors.size >= 10 * MAX_KEPT) today.visitors.clear();
		today.visitors.set(visitor, visits);
	}
	const wait = { "retry-after": String(Math.max(1, Math.ceil((reset - now) / 1000))) };
	if (who === NO_KEY && keysOnly) {
		return refuse(app?.id ?? REFUSED, 503, "SERVICE_BUSY", "The service is very busy, so only apps with an API key are answered right now.", `Keys are free: ${env.PUBLIC_URL}/api`, { "retry-after": "600" });
	}
	if (who !== WEBSITE && today.total >= (who === NO_KEY ? NO_KEY_STOPS_AT : APPS_STOP_AT)) {
		return refuse(app?.id ?? REFUSED, 503, "SERVICE_BUSY", "The whole service is close to its limit for today.", "It opens again at 00:00 UTC.", wait);
	}
	if (!app) return invalid();
	if (hasEnded(app, day) || (app.ends_at && app.ends_at <= now)) {
		if (key) return invalid(app.id);
		return refuse(app.id, 401, "API_KEY_REQUIRED", "Send your app's API key in the X-API-Key header.", `Keys are free: ${env.PUBLIC_URL}/api`);
	}
	if (app.paused_at) return refuse(app.id, 403, "APP_PAUSED", "This app has been paused by the service.", app.pause_reason || "Write to hello@rone.dev to talk about it.");

	if (visits > VISITOR_LIMIT) return refuse(app.id, 429, "DAILY_LIMIT_REACHED", "You have used this website a lot today. For your own app, use an API key.", `Keys are free: ${env.PUBLIC_URL}/api`, wait);

	const allowed = limitOn(app, day);
	const used = today.used.get(app.id);
	const limit = { "x-ratelimit-limit": String(allowed), "x-ratelimit-reset": new Date(reset).toISOString().replace(".000", "") };
	if (used >= allowed) {
		const message = key ? "This app has used its requests for today." : "Requests without a key have used their shared limit for today. Send your own key in the X-API-Key header.";
		return refuse(app.id, 429, "DAILY_LIMIT_REACHED", message, "The limit starts again at 00:00 UTC.", { ...limit, "x-ratelimit-remaining": "0", ...wait });
	}
	today.used.set(app.id, used + 1);
	return { app: app.id, headers: { ...limit, "x-ratelimit-remaining": String(allowed - used - 1) } };
}
