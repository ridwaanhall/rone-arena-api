/** Public game data. The timer and cold reads share one collector, one budget and the same R2 objects.
 * Only the private reader knows how to build a game request. No visitor headers cross this boundary.
 */
import { headAnswer, readAnswer, reply, storeAnswer } from "./answers.js";
import { askReader, HOUR, MINUTE } from "./collector.js";
import { CORS, problem } from "./replies.js";

const HERO = /^\/api\/heroes(?:\/([^/]+)(?:\/(lore|patches|voice|stats|skill-combos|wallpapers|trends|relations|counters|compatibility))?)?$/;
const ACADEMY = /^\/api\/academy\/(meta\/version|heroes|heroes\/catalog|roles|equipment|equipment\/expanded|spells|emblems|ranks|recommended|heroes\/ratings)$/;
const DETAIL = /^\/api\/academy\/(ranks|recommended|heroes\/ratings)\/([^/]+)$/;
const BY_HERO = /^\/api\/academy\/heroes\/([^/]+)\/(stats|lane|win-rate\/timeline|builds|counters|teammates|trends|recommended)$/;
const ALLOWED = new Set(["lang", "size", "index", "order", "role", "lane", "rank", "days", "past-days", "device", "sort_order", "sort_field"]);
const LISTS = ["/api/heroes", "/api/heroes/positions", "/api/heroes/rank", "/api/heroes/wallpapers",
	...["meta/version", "heroes/catalog", "roles", "equipment", "equipment/expanded", "spells", "emblems", "ranks", "recommended", "heroes"].map(name => "/api/academy/" + name)];
const POPULAR = [...LISTS, ...LISTS.map(path => path + "?lang=id"), "/api/heroes/1", "/api/heroes/1/stats", "/api/academy/heroes/1/lane"];
const FRESH = 2 * HOUR;
const CACHE = "private, max-age=300";
const pending = new Map();

// Paths are already decoded. Keep identifiers away from URL delimiters, path traversal and the usage log.
export function gameRoute(path) {
	if (path.length > 160 || /[?#%\\\x00-\x1f]/.test(path) || path.split("/").some(part => part === "." || part === "..")) return null;
	if (LISTS.includes(path) || ACADEMY.test(path)) return path;
	const hero = HERO.exec(path);
	if (hero) return "/api/heroes/{hero_identifier}" + (hero[2] ? "/" + hero[2] : "");
	const byHero = BY_HERO.exec(path);
	if (byHero) return "/api/academy/heroes/{hero_identifier}/" + byHero[2];
	const detail = DETAIL.exec(path);
	if (detail) return "/api/academy/" + detail[1] + "/{id}";
	return null;
}

// Sort parameter names only. Repeated lane/role filters and their order survive the round trip.
export function gameKey(path, query) {
	const params = new URLSearchParams();
	for (const [name, value] of query) {
		if (!ALLOWED.has(name)) continue;
		if (value.length > 48 || params.size >= 24) return null;
		if (name === "role" || name === "lane") params.append(name, value);
		else params.set(name, value);
	}
	for (const [name, value] of [["lang", "en"], ["index", "1"], ["size", path.endsWith("/wallpapers") ? "12" : "20"], ["rank", "all"]]) {
		if (params.get(name) === value) params.delete(name);
	}
	params.sort();
	const key = path + (params.size ? "?" + params : "");
	return new TextEncoder().encode(key).length <= 768 ? key : null;
}

const unavailable = (status = 503, code = "DATA_NOT_COLLECTED") => ({ status, code });

// The indexed count bounds work across all locations, even for a flood of distinct filters.
// A lease outlives the reader timeout. The sources table also stops new keys during a refusal.
async function fill(env, key, now, refreshing) {
	const source = key.startsWith("/api/academy/heroes/ratings") ? "ratings" : "game";
	const claim = await env.DB.prepare(
		"INSERT INTO game_fills(path,started,retry_at) SELECT ?1,?2,?3 WHERE NOT EXISTS (SELECT 1 FROM sources WHERE name=?4 AND paused_until>?2) " +
		"AND (SELECT count(*) FROM game_fills WHERE started>?5)<20 ON CONFLICT(path) DO UPDATE SET started=excluded.started,retry_at=excluded.retry_at WHERE retry_at<=?2 RETURNING path",
	).bind(key, now, now + MINUTE, source, now - MINUTE).first();
	if (!claim) return unavailable();

	const response = await askReader(env, key);
	if ([403, 405, 429].includes(response.status)) {
		await env.DB.prepare("INSERT INTO sources(name,paused_until,pause) VALUES(?1,?2+?3,?3) ON CONFLICT(name) DO UPDATE SET pause=min(pause*2,?4),paused_until=?2+min(pause*2,?4) WHERE paused_until<=?2")
			.bind(source, now, HOUR, 24 * HOUR).run();
		return unavailable(429, "UPSTREAM_RATE_LIMITED");
	}
	const json = response.headers.get("content-type")?.startsWith("application/json");
	if (json && [404, 422].includes(response.status)) return { status: response.status, error: await response.text() };
	if (!json || response.status !== 200) return unavailable(response.status === 503 ? 503 : 502, "UPSTREAM_UNAVAILABLE");

	const text = await response.text();
	const answer = JSON.parse(text);
	if (answer?.code !== 0 || !answer.data || typeof answer.data !== "object") return unavailable(502, "UPSTREAM_INVALID_RESPONSE");
	// An empty page is legitimate on a cold read, but a transient empty refresh must not erase a good list.
	if (refreshing && answer.data.records?.length === 0) return unavailable();
	await storeAnswer(env, key, text, "application/json", now);
	await env.DB.prepare("DELETE FROM sources WHERE name=? AND paused_until<=?").bind(source, now).run();
	return { status: 200 };
}

function collectGame(env, key, now, refreshing) {
	if (!pending.has(key)) {
		const work = fill(env, key, now, refreshing).catch(() => unavailable(502, "UPSTREAM_UNAVAILABLE")).finally(() => pending.delete(key));
		pending.set(key, work);
	}
	return pending.get(key);
}

/** Warm a single common query per tick, independently of the three league jobs. */
export async function warmGame(env, now) {
	const key = POPULAR[Math.floor(now / MINUTE) % POPULAR.length];
	const stored = await headAnswer(env, key);
	if (stored && now - Date.parse(stored.customMetadata.fetched_at) < FRESH) return;
	return collectGame(env, key, now, !!stored);
}

export async function sendGame(request, env, ctx, path, query, extra, now) {
	const key = gameKey(path, query);
	if (!key) return problem(422, "VALIDATION_ERROR", "Too many or too long query values.");
	const stored = await readAnswer(env, key);
	if (stored) {
		if (now - Date.parse(stored.customMetadata.fetched_at) >= FRESH) ctx.waitUntil(collectGame(env, key, now, true));
		return reply(request, stored, CACHE, extra);
	}
	const result = await collectGame(env, key, now, false);
	if (result.error) return new Response(request.method === "HEAD" ? null : result.error, {
		status: result.status, headers: { ...CORS, ...extra, "content-type": "application/json", "cache-control": "private, no-store" },
	});
	const fresh = await readAnswer(env, key);
	if (fresh) return reply(request, fresh, CACHE, extra);
	return problem(result.status === 200 ? 503 : result.status, result.code ?? "DATA_NOT_COLLECTED", "This answer is not available right now. Try again later.", null, { ...extra, "retry-after": "60" });
}
