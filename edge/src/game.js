/** Public game data. The timer and cold reads share one collector, one budget and the same R2 objects.
 * Only the private reader knows how to build a game request. No visitor headers cross this boundary.
 */
import { fetchedAt, headAnswer, readAnswer, reply, storeAnswer } from "./answers.js";
import { askReader, HOUR, MINUTE } from "./collector.js";
import { openFor } from "./gates.js";
import { complete, FULL, PAGE_SIZE, heroSnapshot, localizedRank, pagePlan, readerPath, renderPage } from "./collections.js";
import { problem } from "./replies.js";
import { LANG, validationErrors } from "./game-validation.js";

const HERO = /^\/api\/heroes(?:\/([^/]+)(?:\/(lore|patches|voice|stats|skill-combos|wallpapers|trends|relations|counters|compatibility))?)?$/;
const ACADEMY = /^\/api\/academy\/(meta\/version|heroes|heroes\/catalog|roles|equipment|equipment\/expanded|spells|emblems|ranks|recommended|heroes\/ratings)$/;
const DETAIL = /^\/api\/academy\/(ranks|recommended|heroes\/ratings)\/([^/]+)$/;
const BY_HERO = /^\/api\/academy\/heroes\/([^/]+)\/(stats|lane|win-rate\/timeline|builds|counters|teammates|trends|recommended)$/;
// Match the reader's query contract. Unrelated parameters must not cause new fills.
const FILTERS = {
	order: /^\/api\/(heroes|heroes\/positions|academy\/(heroes|roles|meta\/version|recommended|heroes\/[^/]+\/recommended))$/,
	role: /^(\/api\/heroes\/positions|\/api\/academy\/heroes)$/,
	lane: /^(\/api\/heroes\/positions|\/api\/academy\/heroes(\/[^/]+\/(builds|win-rate\/timeline))?)$/,
	rank: /\/(rank|stats|trends|counters|compatibility|teammates|builds|win-rate\/timeline)$/,
	days: /^\/api\/(heroes\/(rank|[^/]+\/(counters|compatibility))|academy\/heroes\/[^/]+\/trends)$/,
	"past-days": /^\/api\/heroes\/[^/]+\/trends$/,
	device: /\/wallpapers$/,
	sort_order: /^\/api\/heroes\/rank$/,
	sort_field: /^\/api\/heroes\/rank$/,
};
const LISTS = ["/api/heroes", "/api/heroes/positions", "/api/heroes/rank", "/api/heroes/wallpapers",
	...["meta/version", "heroes/catalog", "roles", "equipment", "equipment/expanded", "spells", "emblems", "ranks", "recommended", "heroes"].map(name => "/api/academy/" + name)];
const RATINGS = "/api/academy/heroes/ratings";
const RECOMMENDED = "/api/academy/recommended";
const POPULAR = [
	...LISTS, ...LISTS.map(path => path + "?lang=id"),
	"/api/heroes/1", "/api/academy/ranks/5",
	...["lore", "patches", "voice", "stats", "skill-combos", "wallpapers", "trends", "relations", "counters", "compatibility"].map(name => "/api/heroes/1/" + name),
	...["stats", "lane", "counters", "teammates", "trends", "recommended", "win-rate/timeline?lane=gold&rank=mythic", "builds?lane=gold&rank=mythic"].map(name => "/api/academy/heroes/1/" + name),
	RECOMMENDED + "/latest", RATINGS, RATINGS + "/latest",
	"/api/heroes/wallpapers?device=mobile",
];
for (const lang of ["en", "id"]) {
	for (const days of ["1", "3", "7", "15", "30"]) {
		for (const rank of ["all", "epic", "legend", "mythic", "honor", "glory"]) {
			if (days !== "1" || rank !== "all") POPULAR.push(gameKey("/api/heroes/rank", new URLSearchParams({ days, lang, rank })));
		}
	}
}
for (const lang of LANG.slice(2)) {
	for (const path of LISTS) POPULAR.push(path + "?lang=" + lang);
}
for (const lang of LANG.slice(1)) POPULAR.push("/api/heroes/wallpapers?device=mobile&lang=" + lang);
// What the schedule renews for every hero. Other ranks and days keep the copies of the last full collection.
const PER_HERO = [
	"/api/heroes/#", ...["stats", "skill-combos", "trends", "relations", "counters", "compatibility", "patches", "lore", "voice"].map(name => "/api/heroes/#/" + name),
	...["stats", "lane", "counters", "teammates", "trends", "recommended"].map(name => "/api/academy/heroes/#/" + name),
	...["exp", "gold", "jungle", "mid", "roam"].flatMap(lane => ["builds", "win-rate/timeline"].map(name => "/api/academy/heroes/#/" + name + "?lane=" + lane)),
];
const FRESH = 2 * HOUR;
const CACHE = "private, max-age=300";
const pending = new Map();
const normalName = name => name.toLowerCase().replace(/[^a-z0-9]/g, "");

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
	const route = gameRoute(path);
	const paged = !/\/(lore|voice|patches|ratings|ratings\/\{id\}|ranks\/\{id\})$/.test(route);
	for (const [name, value] of query) {
		if (name === "lang") {
			if (route?.endsWith("/patches")) continue;
		} else if (name === "size" || name === "index") {
			if (!paged) continue;
		} else if (!Object.hasOwn(FILTERS, name) || !FILTERS[name].test(route)) continue;
		if (value.length > 48 || params.size >= 24) return null;
		if (name === "role" || name === "lane") params.append(name, value);
		else params.set(name, value);
	}
	const ascending = path === "/api/academy/heroes" || path === "/api/academy/roles";
	for (const [name, value] of [
		["lang", "en"], ["index", "1"], ["size", path.endsWith("/wallpapers") ? "12" : "20"], ["rank", "all"],
		["order", ascending ? "asc" : "desc"], ["device", "desktop"], ["sort_order", "desc"], ["sort_field", "win_rate"],
		["days", path.endsWith("/trends") ? "7" : "1"], ["past-days", "7"],
	]) {
		if (params.get(name) === value) params.delete(name);
	}
	params.sort();
	const key = path + (params.size ? "?" + params : "");
	return new TextEncoder().encode(key).length <= 768 ? key : null;
}

const sourceOf = key => /^\/api\/heroes\/\d+\/(lore|voice)(?:\?|$)/.test(key) ? "lore" : key.startsWith(RATINGS) ? "ratings" : key.endsWith("/patches") ? "patches" : "game";
const unavailable = (status = 503, code = "DATA_NOT_COLLECTED") => ({ status, code });
const ratingsOffline = () => ({ ...unavailable(503, "UPSTREAM_UNAVAILABLE"), offline: true });

async function storyPath(env, key, story) {
	const profile = await readAnswer(env, FULL + "/api/heroes/" + story[1]);
	if (!profile) return key;
	const row = (await profile.json()).data?.records?.[0]?.data;
	const slug = row?.url?.split("/lore/hero/")[1]?.split("?")[0]?.replace(/^\/+|\/+$/g, "");
	if (!slug || String(row.hero_id) !== story[1] || slug.length > 120) return key;
	const params = new URLSearchParams(key.split("?")[1]);
	params.set("slug", slug);
	if (story[2] === "voice") params.set("voice", "true");
	return "/internal/story/" + story[1] + "?" + params;
}

// The indexed count bounds work across all locations, even for a flood of distinct filters.
// A lease outlives the reader timeout. The sources table also stops new keys during a refusal.
async function fill(env, key, now, refreshing) {
	const story = /^\/api\/heroes\/(\d+)\/(lore|voice)(?:\?|$)/.exec(key);
	const source = sourceOf(key);
	// After a pause one call goes first: taking it pauses the source for another minute, so the others wait for how it ends.
	const probe = await env.DB.prepare("UPDATE sources SET paused_until=?2+?3 WHERE name=?1 AND paused_until<=?2 RETURNING name").bind(source, now, MINUTE).first();
	const free = probe ? now + MINUTE : now;
	const claim = await env.DB.prepare(
		"INSERT INTO game_fills(path,started,retry_at) SELECT ?1,?2,?3 WHERE NOT EXISTS (SELECT 1 FROM sources WHERE name=?4 AND paused_until>?6) " +
		"AND (SELECT count(*) FROM game_fills WHERE started>?5)<20 ON CONFLICT(path) DO UPDATE SET started=excluded.started,retry_at=excluded.retry_at WHERE retry_at<=?2 RETURNING path",
	).bind(key, now, now + MINUTE, source, now - MINUTE, free).first();
	if (!claim) return source === "ratings" ? ratingsOffline() : unavailable();

	const full = key.startsWith(FULL + "/");
	const incomplete = () => unavailable(502, "UPSTREAM_INCOMPLETE");
	let combined;
	for (let index = 1; index <= 5; index++) {
		const path = story ? await storyPath(env, key, story) : readerPath(key, index);
		const response = await askReader(env, path);
		if ([403, 405, 429].includes(response.status)) {
			await env.DB.prepare("INSERT INTO sources(name,paused_until,pause) VALUES(?1,?2+?3,?3) ON CONFLICT(name) DO UPDATE SET pause=min(pause*2,?4),paused_until=?2+min(pause*2,?4) WHERE paused_until<=?5")
				.bind(source, now, HOUR, 24 * HOUR, free).run();
			return source === "ratings" ? ratingsOffline() : unavailable(429, "UPSTREAM_RATE_LIMITED");
		}
		const json = response.headers.get("content-type")?.startsWith("application/json");
		if (source === "ratings" && json && response.status === 503) {
			const error = await response.json().catch(() => null);
			if (error?.details?.upstream_code === 10407) return ratingsOffline();
		}
		if (response.status === 504 || response.status === 408) return unavailable(504, "UPSTREAM_TIMEOUT");
		if (response.status === 422) return unavailable(422, "VALIDATION_ERROR");
		if (response.status === 404) return unavailable(404, "RESOURCE_NOT_FOUND");
		if (!json || response.status !== 200) return unavailable(response.status === 503 ? 503 : 502, "UPSTREAM_UNAVAILABLE");

		const answer = await response.json().catch(() => null);
		if (answer?.code !== 0 || !answer.data || typeof answer.data !== "object") return unavailable(502, "UPSTREAM_INVALID_RESPONSE");
		if (source === "patches" && (!complete(answer.data) || !answer.data.patches_checked ||
			String(answer.data.hero_id) !== key.split("/")[3])) return incomplete();
		if (!full) {
			combined = answer;
			break;
		}
		const { records, total } = answer.data;
		if (!Number.isSafeInteger(total) || total < 0 || total > 5 * PAGE_SIZE || !Array.isArray(records) ||
			records.length !== Math.min(PAGE_SIZE, total - (index - 1) * PAGE_SIZE)) return incomplete();
		if (!combined) combined = answer;
		else {
			if (combined.data.total !== total) return incomplete();
			combined.data.records.push(...records);
		}
		if (complete(combined.data)) break;
	}
	const answer = combined;
	if (full && answer.data.total > PAGE_SIZE) {
		const ids = answer.data.records.map(row => row.id ?? JSON.stringify(row));
		if (!complete(answer.data) || new Set(ids).size !== ids.length) return incomplete();
	}
	const text = JSON.stringify(answer);
	// An empty page is legitimate on a cold read, but a transient empty refresh must not erase a good list.
	if (refreshing && answer.data.records?.length === 0) return unavailable();
	await storeAnswer(env, key, text, "application/json", now);
	await env.DB.prepare("DELETE FROM sources WHERE name=? AND paused_until<=?").bind(source, free).run();
	return { status: 200 };
}

/** The only way to the game's server. `who` is "visitors" or "schedule": each has its own switch in the admin. */
async function collectGame(env, key, now, refreshing, who = "visitors") {
	if (!(await openFor(env, who, now))(key)) return sourceOf(key) === "ratings" ? ratingsOffline() : unavailable();
	if (!pending.has(key)) {
		const work = fill(env, key, now, refreshing).catch(error =>
			["TimeoutError", "AbortError"].includes(error?.name) ? unavailable(504, "UPSTREAM_TIMEOUT") : unavailable(502, "UPSTREAM_UNAVAILABLE")
		).finally(() => pending.delete(key));
		pending.set(key, work);
	}
	return pending.get(key);
}

/** A hero's turn: every hero for one kind of data, then the next kind. Ids come only from the stored roster. */
async function heroKey(env, turn, kinds) {
	const roster = kinds.length && await readAnswer(env, FULL + "/api/academy/heroes");
	if (!roster) return null;
	const ids = (await roster.json()).data.records.map(row => row.data.hero_id).filter(id => Number.isSafeInteger(id) && id > 0);
	return ids.length ? kinds[Math.floor(turn / ids.length) % kinds.length].replace("#", ids[turn % ids.length]) : null;
}

/** One path a minute, independently of the three league jobs: a common list, then a hero, in turn. */
export async function warmGame(env, now) {
	const open = await openFor(env, "schedule", now);
	const minute = Math.floor(now / MINUTE);
	const turn = Math.floor(minute / 2);
	const lists = POPULAR.filter(open);
	if (!lists.length) return;
	const hero = minute % 2 ? await heroKey(env, turn, PER_HERO.filter(open)) : null;
	let key = hero ?? lists[turn % lists.length];
	// Only follow numeric IDs from an already stored list. Never construct an upstream URL here.
	if (key.endsWith("/latest")) {
		const list = key.slice(0, -7);
		const saved = await readAnswer(env, list);
		if (!saved) return;
		const { data } = await saved.json();
		const id = list === RECOMMENDED ? data.records?.[0]?.id : data.list?.[0]?.subject;
		if (!/^[1-9]\d{0,18}$/.test(String(id))) return;
		key = list + "/" + id;
	}
	key = pagePlan(key)?.key ?? key;
	const stored = await headAnswer(env, key);
	if (stored && now - Date.parse(fetchedAt(stored)) < FRESH) return;
	// A hero's empty answer would hide the copy in its bundle, so it is never kept.
	return collectGame(env, key, now, !!stored || !!hero, "schedule");
}

// When a stored page covers every requested row, preserve the reader's envelope and total.
// An incomplete page must never masquerade as a complete response.
async function coveredPage(env, key) {
	const [path, search] = key.split("?");
	const query = new URLSearchParams(search);
	if (!query.has("size") && !query.has("index")) return null;
	if (["size", "index"].some(name => query.has(name) && !/^\d+$/.test(query.get(name)))) return null;
	const size = Number(query.get("size") ?? (path.endsWith("/wallpapers") ? 12 : 20));
	const index = Number(query.get("index") ?? 1);
	if (![size, index].every(n => Number.isSafeInteger(n) && n > 0)) return null;
	query.delete("size");
	query.delete("index");
	const base = gameKey(path, query);
	const stored = await readAnswer(env, base);
	if (!stored) return null;
	const answer = await stored.json();
	const { records, total } = answer.data;
	if (!Array.isArray(records) || !Number.isSafeInteger(total)) return null;
	const from = (index - 1) * size;
	if (from < total && records.length < Math.min(from + size, total)) return null;
	answer.data.records = records.slice(from, from + size);
	return { stored, base, body: JSON.stringify(answer) };
}

// The academy roster starts at the first hero and the main roster starts at the newest.
// A name outside these pages still goes to the reader, which has the complete name index.
async function byId(env, path, query, extra) {
	if (!gameRoute(path)?.includes("{hero_identifier}")) return null;
	const parts = path.split("/");
	const position = parts[2] === "heroes" ? 3 : 4;
	const input = parts[position];
	const number = /^[+-]?\d+$/.test(input) ? Number(input) : null;
	const name = normalName(input);
	const badId = max => problem(422, "VALIDATION_ERROR", "Validation failed.", [{
		type: max ? "less_than_equal" : "greater_than_equal", loc: ["path", "hero_identifier"],
		msg: max ? "Input should be less than or equal to " + max : "Input should be greater than or equal to 1",
		input: number, ctx: max ? { le: max } : { ge: 1 },
	}], extra);
	if (number !== null && number < 1) return badId();
	const lang = /\/(patches|voice|lore)$/.test(path) ? "en" : query.getAll("lang").at(-1) ?? "en";
	for (const list of [FULL + "/api/heroes", "/api/academy/heroes", "/api/heroes"]) {
		const roster = await readAnswer(env, gameKey(list, new URLSearchParams({ lang })));
		if (!roster) continue;
		const { data } = await roster.json();
		const rows = data.records ?? [];
		if (number !== null) {
			if (complete(data) && rows.length) {
				const max = Math.max(...rows.map(row => row.data.hero_id));
				if (number > max) return badId(max);
			}
			break;
		}
		const id = rows.find(row => normalName(row.data?.hero?.data?.name ?? "") === name)?.data.hero_id;
		if (Number.isSafeInteger(id) && id > 0) {
			parts[position] = String(id);
			return gameKey(parts.join("/"), query);
		}
		if (complete(data) && rows.length && rows.every(row => row.data.hero?.data?.name)) {
			return problem(404, "RESOURCE_NOT_FOUND", "Hero not found", "No hero found with name: " + input, extra);
		}
	}
	if (number !== null) {
		parts[position] = String(number);
		return gameKey(parts.join("/"), query);
	}
	return null;
}

export async function sendGame(request, env, ctx, path, query, extra, now) {
	let key = gameKey(path, query);
	if (!key) return problem(422, "VALIDATION_ERROR", "Too many or too long query values.", null, extra);
	const errors = validationErrors(key);
	if (errors.length) return problem(422, "VALIDATION_ERROR", "Validation failed.", errors, extra);
	const resolved = await byId(env, path, query, extra);
	if (resolved instanceof Response) return resolved;
	key = resolved ?? key;
	const plan = pagePlan(key);
	if (plan?.invalid) return problem(422, "VALIDATION_ERROR", "Invalid page or filter.", null, extra);
	if (plan?.path === "/api/academy/heroes" && (plan.roles.size || plan.lanes.size) && !await headAnswer(env, plan.positions)) {
		await collectGame(env, plan.positions, now, false);
	}
	const respond = async (object, bundled = null, translation = null) => {
		const page = await renderPage(env, object, plan, bundled, translation);
		return page && reply(request, object, CACHE, extra, page.body, encodeURIComponent(key) + page.variant, new Date(page.time).toISOString());
	};
	if (plan) {
		const full = await readAnswer(env, plan.key);
		if (full) {
			const response = await respond(full);
			if (response) {
				if (now - Date.parse(fetchedAt(full)) >= FRESH) ctx.waitUntil(collectGame(env, plan.key, now, true));
				return response;
			}
		}
		const localized = await localizedRank(env, plan);
		if (localized) return respond(localized.metrics, localized.answer, localized);
	}
	const exact = await readAnswer(env, key);
	const page = exact ? null : await coveredPage(env, key);
	const stored = exact ?? page?.stored;
	if (stored) {
		if (now - Date.parse(fetchedAt(stored)) >= FRESH) ctx.waitUntil(collectGame(env, plan?.key ?? page?.base ?? key, now, true));
		return reply(request, stored, CACHE, extra, page?.body);
	}
	// A bulk snapshot contains exact public responses for one hero, keyed by path
	// and source filters. Prefer independently refreshed answers above.
	const hero = plan && /^\/api\/(?:academy\/)?heroes\/([1-9]\d{0,8})(?:\/|$)/.exec(plan.path);
	if (hero) {
		const saved = await heroSnapshot(env, plan, hero[1]);
		if (saved?.answer?.code === 0 && complete(saved.answer.data)) {
			if (now - Date.parse(fetchedAt(saved.source)) >= FRESH) ctx.waitUntil(collectGame(env, plan.key, now, true));
			return respond(saved.source, saved.answer, saved.translation);
		}
	}
	const target = plan?.key ?? key;
	const result = await collectGame(env, target, now, false);
	const fresh = await readAnswer(env, target);
	if (fresh) {
		if (!plan) return reply(request, fresh, CACHE, extra);
		const response = await respond(fresh);
		if (response) return response;
	}
	// Both ratings routes were retired by the publisher in December 2026. Keep
	// the local API's error contract during the outage, while still trying to refresh.
	if (result.offline) {
		return problem(503, result.code, "Hero ratings are not available from the game's server right now.",
			{ upstream_code: 10407, upstream_message: "接口下线" }, extra);
	}
	const status = result.status === 200 ? 503 : result.status;
	const retry = [429, 503].includes(status) ? { "retry-after": "60" } : {};
	const code = result.code ?? "DATA_NOT_COLLECTED";
	return problem(status, code, GAME_ERRORS[code] ?? "Game data is temporarily unavailable.", null, { ...extra, ...retry });
}

const GAME_ERRORS = {
	RESOURCE_NOT_FOUND: "No game record was found for this identifier.",
	VALIDATION_ERROR: "Check the path and query parameters.",
	DATA_NOT_COLLECTED: "No saved data is available for these filters yet. Try again later.",
	UPSTREAM_RATE_LIMITED: "Data collection is paused. Please retry later.",
	UPSTREAM_TIMEOUT: "The game data request timed out.",
	UPSTREAM_INCOMPLETE: "The collection was incomplete. Please retry later.",
	UPSTREAM_INVALID_RESPONSE: "The data did not pass validation.",
};
