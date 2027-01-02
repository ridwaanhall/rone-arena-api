import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { handle } from "../src/index.js";
import { gameKey, gameRoute, warmGame } from "../src/game.js";
import { GAME_APIS, GATES, gateName } from "../src/gates.js";
import { HOUR, MINUTE } from "../src/collector.js";
import { forgetKeys } from "../src/keys.js";
import { forgetSwitches } from "../src/switches.js";
import { fakeCtx, fakeEnv } from "./fakes.js";

const START = Date.UTC(2027, 0, 1);
const record = { code: 0, data: { records: [{ data: { hero_id: 1 } }], total: 1 } };
let env, ctx, seen, now;
const ALL = Object.keys(GATES).flatMap(who => GAME_APIS.map(({ id }) => gateName(who, id)));
const open = (...names) => {
	env.DB.sqlite.exec("DELETE FROM switches");
	for (const name of names) env.DB.sqlite.prepare("INSERT INTO switches (name, active) VALUES (?, 1)").run(name);
	forgetSwitches();
};
const get = (path, headers = {}, method = "GET") => handle(new Request(env.PUBLIC_URL + path, { headers, method }), env, ctx, now);

beforeEach(() => {
	forgetSwitches();
	forgetKeys();
	env = fakeEnv();
	ctx = fakeCtx();
	open(...ALL);
	now = START;
	seen = [];
	env.READER.fetch = async (url, options) => {
		seen.push(new Request(url, options));
		return Response.json(record);
	};
});

test("all hero and academy route shapes stay under the two public prefixes", () => {
	const heroes = ["", "/rank", "/positions", "/wallpapers", "/1", ...["lore", "patches", "voice", "stats", "skill-combos", "wallpapers", "trends", "relations", "counters", "compatibility"].map(name => "/Yi Sun-shin/" + name)];
	const academy = ["meta/version", "heroes/catalog", "roles", "equipment", "equipment/expanded", "spells", "emblems", "ranks", "ranks/1", "recommended", "recommended/123", "heroes", "heroes/ratings", "heroes/ratings/1234567",
		...["stats", "lane", "win-rate/timeline", "builds", "counters", "teammates", "trends", "recommended"].map(name => "heroes/1/" + name)];
	for (const path of heroes) assert.ok(gameRoute("/api/heroes" + path), path);
	for (const path of academy) assert.ok(gameRoute("/api/academy/" + path), path);
	for (const path of ["/api/heroes/../stats", "/api/heroes/%2e", "/api/heroes/a?x", "/api/academy/user/info", "/api/heroes/1/not-a-route"]) assert.equal(gameRoute(path), null);
});

test("one shared fill, no forwarded credentials, and a conditional read from R2", async () => {
	const first = await get("/api/heroes?index=1&lang=en&size=20&token=ignored", {
		authorization: "Bearer private", cookie: "secret", "cf-connecting-ip": "8.8.8.8", "user-agent": "PrivateApp", "accept-language": "id",
	});
	assert.equal(first.status, 200);
	assert.deepEqual(await first.json(), record);
	assert.equal(seen[0].url, env.PUBLIC_URL + "/api/heroes?size=500");
	assert.deepEqual(Object.fromEntries(seen[0].headers), { accept: "application/json", "user-agent": "RoneArenaCollector/1.0" });
	assert.equal((await get("/api/heroes", { "if-none-match": first.headers.get("etag") })).status, 304);
	assert.equal(await (await get("/api/heroes", {}, "HEAD")).text(), "");
	assert.equal(seen.length, 1);
	assert.equal((await get("/api/heroes", { "x-api-key": "bad" })).status, 401);
	assert.equal((await get("/api/heroes", {}, "POST")).status, 405);
});

test("filters, pages and languages are separate, equivalent queries reuse the same key", async () => {
	const path = "/api/academy/heroes";
	const query = "role=tank&role=mage&lane=mid&lang=id&index=2";
	await Promise.all([get(path + "?" + query), get(path + "?lang=id&lane=mid&index=2&role=tank&role=mage")]);
	assert.equal(seen.length, 2);
	assert.equal(new URL(seen[0].url).searchParams.has("role"), false);
	assert.equal(gameKey(path, new URLSearchParams(query)), path + "?index=2&lane=mid&lang=id&role=tank&role=mage");
	await get(path + "?lang=en&index=2");
	await get(path + "?lang=id&index=2");
	assert.equal(seen.length, 3); // roster and position metadata for id, then English roster
	await get("/api/heroes/Yi%20Sun-shin/stats");
	assert.ok(seen.at(-1).url.endsWith("/Yi%20Sun-shin/stats?size=500"));
});

test("scheduled collection and visits share answers, a refusal leaves the last good copy and pauses new fills", async () => {
	await warmGame(env, 0);
	assert.deepEqual(await (await get("/api/heroes")).json(), record);
	await ctx.done();
	now += 3 * HOUR;
	let attempts = 0;
	env.READER.fetch = async () => { attempts++; return new Response("private", { status: 429 }); };
	assert.deepEqual(await (await get("/api/heroes")).json(), record);
	await ctx.done();
	assert.equal((await get("/api/academy/roles")).status, 503);
	assert.equal(attempts, 1);
	now += HOUR + 1;
	assert.equal((await get("/api/academy/roles")).status, 429);
	assert.equal(attempts, 2);
});

test("reader validation passes through, other errors and bad responses are never stored", async () => {
	for (const [answer, status] of [[Response.json({ code: "VALIDATION_ERROR" }, { status: 422 }), 422], [Response.json({ code: 10407, data: {} }), 502], [new Response("blocked"), 502], [new Response("", { status: 503 }), 503]]) {
		env.READER.fetch = async () => answer;
		assert.equal((await get("/api/academy/heroes/ratings")).status, status);
		now += 2 * MINUTE;
	}
	assert.equal(env.ANSWERS.puts, 0);
});

test("ratings use the retired poll response, reject invalid inputs and recover on a successful read", async () => {
	const base = "/api/academy/heroes/ratings";
	env.READER.fetch = async () => Response.json({ details: { upstream_code: 10407 } }, { status: 503 });
	for (const path of [base, base + "/3275335", base + "/3275335?lang=id"]) {
		const res = await get(path);
		assert.equal(res.status, 503);
		assert.match(res.headers.get("cache-control"), /no-store/);
		const body = await res.json();
		assert.equal(body.code, "UPSTREAM_UNAVAILABLE");
		assert.equal(body.details.upstream_code, 10407);
	}
	assert.equal(env.ANSWERS.puts, 0);
	assert.equal((await get(base + "/12")).status, 422);
	assert.equal((await get(base + "?lang=wrong")).status, 422);
	now += 2 * MINUTE;
	env.READER.fetch = async () => Response.json({ code: 0, data: { total: 1, list: [{ subject: 3275335 }] } });
	assert.equal((await get(base)).status, 200);
});

test("patch names use the English roster and validation works without an upstream call", async () => {
	const roster = { data: { total: 1, records: [{ data: { hero_id: 1, hero: { data: { name: "Miya" } } } }] } };
	await env.ANSWERS.put("v1/full/api/heroes", JSON.stringify(roster));
	const history = { code: 0, data: { hero_id: 1, patches_checked: 12, total: 0, records: [] } };
	await env.ANSWERS.put("v1/api/heroes/1/patches", JSON.stringify(history), {
		httpMetadata: { contentType: "application/json" }, uploaded: new Date(now),
	});
	for (const hero of ["001", "MIYA", "1"]) {
		assert.deepEqual(await (await get("/api/heroes/" + hero + "/patches?lang=id&size=0")).json(), history);
	}
	assert.equal((await get("/api/heroes/missing/patches")).status, 404);
	for (const path of ["/api/heroes/0/patches", "/api/heroes/2/patches", "/api/heroes/rank?days=2", "/api/heroes/1/trends?past-days=3",
		"/api/academy/heroes/1/builds", "/api/academy/heroes/1/win-rate/timeline?lane=bad", "/api/academy/ranks/10000"]) {
		const res = await get(path);
		assert.equal(res.status, 422, path);
		assert.equal((await res.json()).code, "VALIDATION_ERROR");
	}
	assert.equal(seen.length, 0);
});

test("timeouts, invalid data and storage failures have safe, distinct HTTP errors", async () => {
	env.READER.fetch = async () => { throw new DOMException("private", "TimeoutError"); };
	const timeout = await get("/api/heroes/2");
	assert.equal(timeout.status, 504);
	assert.equal((await timeout.json()).code, "UPSTREAM_TIMEOUT");
	env.READER.fetch = async () => Response.json(record);
	assert.equal((await get("/api/heroes/2/patches")).status, 502);
	env.ANSWERS.get = async () => { throw new Error("private"); };
	const res = await get("/api/heroes");
	assert.equal(res.status, 503);
	assert.equal(res.headers.get("retry-after"), "60");
	assert.doesNotMatch(await res.text(), /private/);
	assert.equal((await get("/api/heroes", {}, "HEAD")).body, null);
});

test("with every gate closed nobody calls the game's server, and saved copies are still answered at any age", async () => {
	await get("/api/heroes");
	assert.equal(seen.length, 1);
	open();
	now += 100 * HOUR;
	assert.deepEqual(await (await get("/api/heroes")).json(), record);
	assert.deepEqual([(await get("/api/heroes/1/lore")).status, (await get("/api/academy/roles")).status, (await get("/api/academy/heroes/ratings")).status], [503, 503, 503]);
	for (let i = 0; i < 400; i++) await warmGame(env, now + i * MINUTE);
	await ctx.done();
	assert.equal(seen.length, 1);
	assert.equal(env.DB.sqlite.prepare("SELECT count(*) AS n FROM game_fills WHERE started >= ?").get(now).n, 0);
});

test("each kind of data opens by itself, for visitors and for the schedule apart", async () => {
	open("visitors-academy");
	assert.equal((await get("/api/academy/roles")).status, 200);
	assert.equal((await get("/api/heroes")).status, 503);
	for (let i = 0; i < 10; i++) await warmGame(env, now + i * MINUTE);
	assert.equal(seen.length, 1);
	open("schedule-patches");
	assert.equal((await get("/api/heroes/1/patches")).status, 503);
	await warmGame(env, now);
	assert.deepEqual(seen.slice(1).map(({ url }) => new URL(url).pathname), ["/api/heroes/1/patches"]);
});

test("the schedule takes every hero of the stored roster in turn and never saves an empty answer over a bundle", async () => {
	const roster = { code: 0, data: { records: [3, 8].map(hero_id => ({ data: { hero_id } })), total: 2 } };
	await env.ANSWERS.put("v1/full/api/academy/heroes", JSON.stringify(roster), { httpMetadata: { contentType: "application/json" }, customMetadata: { fetched_at: new Date(now).toISOString() } });
	env.READER.fetch = async url => { seen.push(new URL(url).pathname); return Response.json({ code: 0, data: { records: [], total: 0 } }); };
	open("schedule-academy");
	for (let i = 1; i < 130; i += 2) await warmGame(env, now + i * MINUTE);
	for (const id of [3, 8]) for (const kind of ["builds", "counters", "teammates"]) assert.ok(seen.includes(`/api/academy/heroes/${id}/${kind}`), id + kind);
	assert.ok(seen.every(path => path.startsWith("/api/academy/")));
	assert.deepEqual([...env.ANSWERS.objects.keys()], ["v1/full/api/academy/heroes"]);
});

test("after a pause one call goes first, and a refusal of it pauses everyone again", async () => {
	env.DB.sqlite.prepare("INSERT INTO sources (name, paused_until, pause) VALUES ('game', ?, ?)").run(now, HOUR);
	let attempts = 0;
	env.READER.fetch = async () => { attempts++; return new Response("", { status: 429 }); };
	await Promise.all([1, 2, 3, 4, 5, 6].map(id => get("/api/heroes/" + id)));
	assert.equal(attempts, 1);
	assert.deepEqual({ ...env.DB.sqlite.prepare("SELECT paused_until, pause FROM sources").get() }, { paused_until: now + 2 * HOUR, pause: 2 * HOUR });
	now += 2 * HOUR;
	env.READER.fetch = async () => { attempts++; return Response.json(record); };
	assert.equal((await get("/api/heroes/1")).status, 200);
	assert.equal(env.DB.sqlite.prepare("SELECT count(*) AS n FROM sources").get().n, 0);
	assert.equal((await get("/api/heroes/2")).status, 200);
});

test("the collector bounds distinct fills across the whole service each minute", async () => {
	for (let i = 1; i <= 20; i++) assert.equal((await get("/api/heroes/" + i)).status, 200);
	assert.equal((await get("/api/heroes/21")).status, 503);
	assert.equal((await get("/api/heroes/1")).status, 200);
	now += MINUTE;
	assert.equal((await get("/api/heroes/21")).status, 200);
});

test("a direct R2 snapshot can answer covered pages without guessing missing rows", async () => {
	const path = "/api/heroes";
	const rows = [1, 2, 3, 4].map(hero_id => ({ data: { hero_id } }));
	await env.ANSWERS.put("v1" + path, JSON.stringify({ code: 0, data: { total: 40, records: rows } }), {
		httpMetadata: { contentType: "application/json" }, uploaded: new Date(now),
	});
	const page = await get(path + "?index=2&size=2&order=desc");
	assert.equal(page.headers.get("x-rone-fetched-at"), new Date(now).toISOString());
	assert.equal(page.headers.get("etag"), null);
	assert.deepEqual((await page.json()).data, { total: 40, records: rows.slice(2) });
	assert.equal(seen.length, 0);
	await get(path + "?size=5");
	await get(path + "?lang=id&size=2");
	assert.equal(seen.length, 2);
});

test("the same cached detail answers a name in the roster and its numeric ID", async () => {
	const roster = { code: 0, data: { records: [{ data: { hero_id: 1, hero: { data: { name: "Miya" } } } }] } };
	await env.ANSWERS.put("v1/api/academy/heroes", JSON.stringify(roster));
	await get("/api/heroes/1");
	assert.deepEqual(await (await get("/api/heroes/MIYA")).json(), record);
	assert.equal(seen.length, 1);
});

test("hero bundles paginate exact matches without crossing ranks, languages or heroes", async () => {
	const path = "/api/academy/heroes/2/stats";
	await env.ANSWERS.put("v1/bundles/heroes/2", JSON.stringify({ [path]: record }), {
		httpMetadata: { contentType: "application/json" }, uploaded: new Date(now),
	});
	assert.deepEqual(await (await get(path + "?size=200")).json(), record);
	assert.deepEqual((await (await get(path + "?index=2")).json()).data.records, []);
	assert.equal(seen.length, 0);
	await get(path + "?rank=legend");
	await get(path + "?lang=id");
	await get("/api/academy/heroes/3/stats");
	assert.equal(seen.length, 3);
});

test("lane builds join localized fields by ID and include both dictionaries in freshness and ETags", async () => {
	const put = (key, value) => env.ANSWERS.put("v1/" + key, JSON.stringify(value),
		{ uploaded: new Date(now), httpMetadata: { contentType: "application/json" } });
	const rows = (data, age = 0) => ({ code: 0, _roneFetchedAt: now - age, data: { total: 1, records: [{ data }] } });
	const path = "/api/academy/heroes/2/";
	const filter = "?lane=mid&rank=epic";
	const build = { battleskill: { data: { battleskillid: 3, skillshortdesc: "Old", __data: { skillname: "Old" } } },
		emblem: { data: { emblemid: 7, emblemname: "Old" } }, equipid: [1, 2] };
	await put("bundles/heroes/2", {
		[path + "builds" + filter]: rows({ build: [build] }),
		[path + "win-rate/timeline" + filter]: rows({ total_win_rate: 0.52 }),
	});
	const url = path + "builds" + filter + "&lang=id";
	await put("full/api/academy/spells?lang=id", rows({ battleskillid: 3, skillshortdesc: "Baru",
		__data: { skillname: "Baru", other: "unused" }, skillvideo: "unused" }, MINUTE));
	const role = (emblemid, emblemname) => put("full/api/academy/roles?lang=id",
		rows({ emblem_detail: { data: { emblemid, emblemname } } }, HOUR));
	await role(7, "Satu");
	const res = await get(url);
	assert.equal(res.headers.get("x-rone-fetched-at"), new Date(now - HOUR).toISOString());
	assert.deepEqual((await res.json()).data.records[0].data.build, [{
		battleskill: { data: { battleskillid: 3, skillshortdesc: "Baru", __data: { skillname: "Baru" } } },
		emblem: { data: { emblemid: 7, emblemname: "Satu" } }, equipid: [1, 2],
	}]);
	const headers = { "if-none-match": res.headers.get("etag") };
	assert.equal((await get(url, headers)).status, 304);
	await role(7, "Dua");
	assert.equal((await get(url, headers)).status, 200);
	const timeline = await get(path + "win-rate/timeline" + filter + "&lang=ru");
	assert.equal((await timeline.json()).data.records[0].data.total_win_rate, 0.52);
	assert.equal(seen.length, 0);
	await role(8, "Other");
	await get(url);
	assert.equal(seen.length, 1);
});

test("the schedule covers all 37 route shapes using only IDs from successful lists", async () => {
	env.READER.fetch = async url => {
		const path = new URL(url).pathname;
		seen.push(path);
		if (path === "/api/academy/recommended") return Response.json({ code: 0, data: { records: [{ id: 123 }] } });
		if (path === "/api/academy/heroes/ratings") return Response.json({ code: 0, data: { list: [{ subject: 1234567 }] } });
		return Response.json(record);
	};
	for (let i = 0; i < 672; i++) await warmGame(env, i * MINUTE);
	assert.ok(seen.includes("/api/academy/recommended/123"));
	assert.ok(seen.includes("/api/academy/heroes/ratings/1234567"));
	assert.ok(seen.includes("/api/heroes/1/patches"));
	assert.ok(seen.every(gameRoute));
	// Rank details are projections of the complete rank list.
	assert.equal(new Set(seen.map(gameRoute)).size, 36);
	assert.equal(seen.filter(path => path === "/api/heroes/rank").length, 75);
});

test("academy rank IDs select the inclusive range from the requested language", async () => {
	const records = [1, 11].map(start => ({ data: { rankid_start: start, rankid_end: start + 9 } }));
	env.READER.fetch = async url => {
		seen.push(url);
		return Response.json({ code: 0, data: { total: 2, records } });
	};
	const base = "/api/academy/ranks/";
	assert.deepEqual((await (await get(base + "10?lang=ru")).json()).data.records, [records[0]]);
	assert.deepEqual((await (await get(base + "11?lang=ru")).json()).data.records, [records[1]]);
	assert.deepEqual((await (await get(base + "21?lang=ru")).json()).data, { total: 0, records: [] });
	assert.equal(seen.length, 1);
	assert.match(seen[0], /ranks\?lang=ru&size=500$/);
});

test("localized rankings join by hero ID, date the oldest source and do not leak storage fields", async () => {
	const base = "/api/heroes/rank";
	const put = (suffix, records, time) => env.ANSWERS.put("v1/full" + base + suffix,
		JSON.stringify({ code: 0, _roneFetchedAt: time, data: { total: records.length, records: records.map(data => ({ data })) } }),
		{ uploaded: new Date(now), httpMetadata: { contentType: "application/json" } });
	await put("?days=7&rank=mythic", [{ main_heroid: 2, main_hero_win_rate: 0.5 }, { main_heroid: 1, main_hero_win_rate: 0.9 }], now - MINUTE);
	await put("?lang=ru", [{ main_heroid: 1, main_hero: { data: { name: "Мия" } } }, { main_heroid: 2, main_hero: { data: { name: "Бальмонд" } } }], now - HOUR);
	const path = base + "?lang=ru&rank=mythic&days=7&size=1&index=2";
	const res = await get(path);
	assert.equal(res.status, 200);
	assert.equal(res.headers.get("x-rone-fetched-at"), new Date(now - HOUR).toISOString());
	const body = await res.json();
	assert.equal(body.data.records[0].data.main_hero.data.name, "Бальмонд");
	assert.equal(body._roneFetchedAt, undefined);
	assert.equal((await get(path, { "if-none-match": res.headers.get("etag") })).status, 304);
	assert.equal(seen.length, 0);
});

test("a reader's raw errors never cross the public boundary", async () => {
	env.READER.fetch = async () => Response.json({ status: "error", code: "private", details: "private" }, { status: 404 });
	const response = await get("/api/heroes/12/lore");
	assert.equal(response.status, 404);
	assert.equal((await response.json()).code, "RESOURCE_NOT_FOUND");
});

test("localized hero wallpapers select the hero before slicing the requested page", async () => {
	const records = [[1], [2], [1, 2]].map((heroid, id) => ({ id, data: { heroid } }));
	await env.ANSWERS.put("v1/full/api/heroes/wallpapers?device=mobile&lang=ru",
		JSON.stringify({ code: 0, data: { total: 3, records } }),
		{ uploaded: new Date(now), httpMetadata: { contentType: "application/json" } });
	const response = await get("/api/heroes/2/wallpapers?size=1&index=2&lang=ru&device=mobile");
	assert.deepEqual((await response.json()).data, { total: 2, records: [records[2]] });
	assert.equal(seen.length, 0);
});

test("localized voice uses the saved English profile and never accepts a visitor slug", async () => {
	const data = { hero_id: 2, url: "/lore/hero/Example" };
	await env.ANSWERS.put("v1/full/api/heroes/2", JSON.stringify({ data: { records: [{ data }] } }));
	await get("/api/heroes/2/voice?lang=ms&slug=attacker");
	assert.equal(seen[0].url, env.PUBLIC_URL + "/internal/story/2?lang=ms&slug=Example&voice=true");
});

test("the collector joins capped pages and rejects overlapping data on refresh", async () => {
	let overlap = false;
	env.READER.fetch = async url => {
		const second = new URL(url).searchParams.get("index") === "2";
		const records = second ? [{ id: overlap ? 1 : 500 }] : Array.from({ length: 500 }, (_, id) => ({ id }));
		return Response.json({ code: 0, data: { records, total: 501 } });
	};
	const url = "/api/heroes/wallpapers?index=51&size=10";
	assert.deepEqual((await (await get(url)).json()).data.records, [{ id: 500 }]);
	now += 3 * HOUR;
	overlap = true;
	await get(url + "&rank=ignored&order=asc");
	await ctx.done();
	assert.equal(env.ANSWERS.puts, 1);
});

test("the complete ranking answers oversized requests, different sorts and later pages", async () => {
	const records = Array.from({ length: 134 }, (_, i) => ({ data: {
		main_heroid: i + 1, main_hero_win_rate: 1 - i / 134, main_hero_appearance_rate: i / 134, main_hero_ban_rate: i / 134,
	} }));
	env.READER.fetch = async url => {
		seen.push(url);
		return Response.json({ code: 0, data: { records, total: 134 } });
	};
	const url = "/api/heroes/rank";
	const all = await get(url + "?days=1&rank=all&sort_field=win_rate&sort_order=desc&size=22222222&index=1&lang=en");
	assert.deepEqual((await all.json()).data.records, records);
	const page = await get(url + "?size=10&index=3&sort_field=pick_rate", { "if-none-match": all.headers.get("etag") });
	assert.equal(page.status, 200);
	assert.deepEqual((await page.json()).data.records, records.slice().reverse().slice(20, 30));
	assert.equal((await (await get(url)).json()).data.records.length, 20);
	assert.equal((await (await get(url + "?size=20&index=8")).json()).data.records.length, 0);
	assert.equal((await get(url + "?size=0")).status, 422);
	assert.equal((await get(url + "?sort_field=wrong")).status, 422);
	assert.equal(seen.length, 1);
	await get(url + "?days=7&rank=mythic&lang=id");
	assert.equal(seen.length, 2);
});
