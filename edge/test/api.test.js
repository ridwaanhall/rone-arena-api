import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { createKey, dayOf } from "../src/apps.js";
import worker, { handle } from "../src/index.js";
import { forgetKeys } from "../src/keys.js";
import { forgetSwitches } from "../src/switches.js";
import { storeAnswer } from "../src/answers.js";
import { fakeCtx, fakeEnv } from "./fakes.js";

const SITE = "https://arena.rone.dev";
let env, ctx, key, origin;

beforeEach(async () => {
	forgetKeys();
	forgetSwitches();
	env = fakeEnv();
	ctx = fakeCtx();
	const made = await createKey();
	key = made.key;
	env.DB.sqlite.exec("INSERT INTO apps (id, name, daily_limit, created_at) VALUES (7, 'Test app', 1000, 0)");
	addKey(made);
	// No call is written to the database unless a test wants it.
	Math.random = () => 0.99;
	origin = [];
	globalThis.fetch = async (input, init) => {
		const request = new Request(input, init);
		origin.push(request);
		return new Response("from origin", { status: 200, headers: { "content-type": "text/html" } });
	};
});

const random = Math.random;
const addKey = ({ hash, tail }, ends = null) => env.DB.sqlite.prepare("INSERT INTO app_keys (key_hash, app_id, tail, created_at, ends_at) VALUES (?, 7, ?, 0, ?)").run(hash, tail, ends);
const set = (text, id = 7) => { env.DB.sqlite.exec(`UPDATE apps SET ${text} WHERE id = ${id}`); forgetKeys(); };
const total = (column, id) => env.DB.sqlite.prepare(`SELECT SUM(${column}) AS n FROM usage WHERE app_id = ?`).get(id).n ?? 0;
const code = async (response) => [response.status, (await response.json()).code];
const call = (path, init = {}) => handle(new Request(SITE + path, init), env, ctx);
const withKey = (path, headers = {}) => call(path, { headers: { "X-API-Key": key, ...headers } });
const store = (path, data) => storeAnswer(env, path, JSON.stringify(data), "application/json", Date.UTC(2026, 11, 31));
const requireKey = () => set("ends_on = '2026-01-01'", 2);

const SCHEDULE = { weeks: [{ week: 1, days: [] }, { week: 2, days: [{ label: "x", matches: [] }] }] };

test("a stored answer is sent as it was stored, with its age, and never asks the origin", async () => {
	await store("/api/esports/id/standings?lang=en", { standings: [1] });
	const response = await withKey("/api/esports/id/standings");
	assert.equal(response.status, 200);
	assert.deepEqual(await response.json(), { standings: [1] });
	assert.equal(response.headers.get("x-rone-fetched-at"), "2026-12-31T00:00:00.000Z");
	assert.equal(response.headers.get("access-control-allow-origin"), "*");
	assert.match(response.headers.get("cache-control"), /^private/);
	assert.equal(origin.length, 0);
});

test("the league language picks its own copy; an unknown one is refused", async () => {
	await store("/api/esports/id/standings?lang=id", { standings: ["id"] });
	assert.deepEqual(await (await withKey("/api/esports/id/standings?lang=id")).json(), { standings: ["id"] });
	assert.equal((await withKey("/api/esports/id/standings?lang=xx")).status, 422);
});

test("unknown query parameters and a trailing slash find the same copy", async () => {
	await store("/api/esports/ph/standings", { standings: [] });
	assert.equal((await withKey("/api/esports/ph/standings/?utm=1&lang=zz")).status, 200);
});

test("one week is cut from the stored season", async () => {
	await store("/api/esports/my/schedule", SCHEDULE);
	assert.deepEqual((await (await withKey("/api/esports/my/schedule?week=2")).json()).weeks, [SCHEDULE.weeks[1]]);
	const missing = await withKey("/api/esports/my/schedule?week=9");
	assert.equal(missing.status, 404);
	assert.equal((await missing.json()).code, "WEEK_NOT_FOUND");
	for (const bad of ["0", "-1", "x", "1.5"]) assert.equal((await withKey(`/api/esports/my/schedule?week=${bad}`)).status, 422);
});

test("an answer that has not changed is a bodyless 304", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	const tag = (await withKey("/api/esports/ph/teams")).headers.get("etag");
	const again = await withKey("/api/esports/ph/teams", { "If-None-Match": `W/${tag}` });
	assert.equal(again.status, 304);
	assert.equal(await again.text(), "");
});

test("data never collected is a clear 503, not an empty list", async () => {
	const response = await withKey("/api/esports/ph/standings");
	assert.equal(response.status, 503);
	const body = await response.json();
	assert.equal(body.code, "DATA_NOT_COLLECTED");
	assert.equal(body.status, "error");
	assert.equal(origin.length, 0);
});

test("an unknown match, team or player is a 404", async () => {
	for (const [path, code] of [["matches/99", "MATCH_NOT_FOUND"], ["teams/nobody", "TEAM_NOT_FOUND"], ["players/nobody", "PLAYER_NOT_FOUND"]]) {
		const response = await withKey(`/api/esports/kh/${path}`);
		assert.equal(response.status, 404);
		assert.equal((await response.json()).code, code);
	}
});

test("player and game data answer 503 without a key and without asking anyone", async () => {
	for (const path of ["/api/user/info", "/api/user/auth/login"]) {
		const response = await call(path, { method: path.endsWith("login") ? "POST" : "GET" });
		assert.equal(response.status, 503);
		assert.equal((await response.json()).code, "USER_ENDPOINT_NOT_AVAILABLE");
	}
	for (const path of ["/api/heroes", "/api/heroes/miya/stats", "/api/academy/roles", "/api/news", "/api/media/videos", "/api/lore/heroes", "/api/patches/latest", "/api/search?q=a", "/api/feeds/news.rss"]) {
		const response = await call(path);
		assert.equal(response.status, 503, path);
		assert.equal((await response.json()).code, "DATA_NOT_COLLECTED");
	}
	assert.equal(origin.length, 0);
});

test("a wrong or ended key is refused", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	const other = await createKey();
	for (const bad of ["hello", other.key]) {
		const response = await call("/api/esports/ph/teams", { headers: { "X-API-Key": bad } });
		assert.equal(response.status, 401);
		assert.equal((await response.json()).code, "INVALID_API_KEY");
	}
	env.DB.sqlite.exec("DELETE FROM app_keys");
	forgetKeys();
	assert.equal((await withKey("/api/esports/ph/teams")).status, 401);
});

test("without a key: a shared daily limit at first, then a key is required", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	assert.equal((await call("/api/esports/ph/teams")).status, 200);
	requireKey();
	forgetKeys();
	const refused = await call("/api/esports/ph/teams");
	assert.equal(refused.status, 401);
	assert.equal((await refused.json()).code, "API_KEY_REQUIRED");
	assert.equal(refused.headers.get("access-control-allow-origin"), "*");
	assert.equal((await withKey("/api/esports/ph/teams")).status, 200);
});

test("the site's own pages need no key", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	requireKey();
	assert.equal((await call("/api/esports/ph/teams", { headers: { "Sec-Fetch-Site": "same-origin" } })).status, 200);
	assert.equal((await call("/api/esports/ph/teams", { headers: { "Sec-Fetch-Site": "cross-site" } })).status, 401);
});

test("a key stops at its daily limit and starts again the next day", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	set("daily_limit = 3");
	const seen = [];
	for (let i = 0; i < 5; i += 1) seen.push((await withKey("/api/esports/ph/teams")).status);
	assert.deepEqual(seen, [200, 200, 200, 429, 429]);
	const over = await withKey("/api/esports/ph/teams");
	assert.equal((await over.json()).code, "DAILY_LIMIT_REACHED");
	assert.ok(Number(over.headers.get("retry-after")) > 0);
	assert.equal(over.headers.get("x-ratelimit-limit"), "3");
	assert.equal(over.headers.get("x-ratelimit-remaining"), "0");
	assert.match(over.headers.get("x-ratelimit-reset"), /T00:00:00Z$/);
	const tomorrow = new Date(Date.now() + 86_400_000);
	const next = await handle(new Request(`${SITE}/api/esports/ph/teams`, { headers: { "X-API-Key": key } }), env, ctx, tomorrow.getTime());
	assert.equal(next.status, 200);
});

test("use is counted in the database, so every copy of the Worker sees it", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	Math.random = random;
	for (let i = 0; i < 400; i += 1) await withKey("/api/esports/ph/teams");
	await ctx.done();
	assert.ok(total("requests", 7) > 250 && total("requests", 7) < 550, String(total("requests", 7)));
	env.DB.sqlite.exec("UPDATE usage SET requests = 1000");
	forgetKeys();
	assert.equal((await withKey("/api/esports/ph/teams")).status, 429);
});

test("a database failure does not take the data down", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	env.DB.broken = true;
	assert.equal((await withKey("/api/esports/ph/teams")).status, 200);
	assert.equal((await call("/api/esports/ph/teams", { headers: { "X-API-Key": "hello" } })).status, 401);
	Math.random = () => 0;
	await call("/docs");
	await ctx.done();
});

test("league images need no key, because an image tag cannot send one", async () => {
	requireKey();
	await storeAnswer(env, "/api/esports/kh/images/teams/team rvz.webp", new Uint8Array([1, 2]), "image/webp", 0);
	const response = await call("/api/esports/kh/images/teams/team%20rvz.webp");
	assert.equal(response.status, 200);
	assert.equal(response.headers.get("content-type"), "image/webp");
	assert.match(response.headers.get("cache-control"), /^public/);
	assert.equal((await call("/api/esports/kh/images/none.webp")).status, 404);
	assert.equal(origin.length, 0);
});

test("the calculators go to the app; the key stays here", async () => {
	await call("/api/esports/standings/calculate", { method: "POST", body: "{}", headers: { "X-API-Key": key } });
	assert.deepEqual([origin[0].method, origin[0].headers.get("x-api-key")], ["POST", null]);
	await withKey("/api/addon/win-rate-calculator?match-now=1");
	assert.equal(origin.length, 2);
	requireKey();
	forgetKeys();
	assert.equal((await call("/api/addon/win-rate-calculator")).status, 401);
});

test("the website is files: it never asks the app, and needs no key", async () => {
	requireKey();
	assert.match(await (await call("/")).text(), /home/);
	assert.match(await (await call("/api/docs/")).text(), /swagger/);
	const about = await call("/api");
	assert.deepEqual([about.status, about.headers.get("access-control-allow-origin"), about.headers.get("cache-control")], [200, "*", "public, max-age=300"]);
	const moved = await call("/api/support");
	assert.deepEqual([moved.status, moved.headers.get("location")], [308, "/api/buckme"]);
	assert.equal((await call("/api", { method: "POST" })).status, 405);
	assert.deepEqual(await code(await call("/wp-login.php")), [404, "NOT_FOUND"]);
	assert.equal(origin.length, 0);
});

test("the app's compression is not passed on: Cloudflare compresses for each visitor", async () => {
	globalThis.fetch = async () => new Response("plain", { headers: { "content-encoding": "br", "content-length": "3" } });
	const response = await withKey("/api/addon/win-rate-calculator");
	assert.equal(response.headers.get("content-encoding"), null);
	assert.equal(response.headers.get("content-length"), null);
});

test("an unreachable app is a clear 502", async () => {
	globalThis.fetch = async () => { throw new TypeError("no route"); };
	const response = await withKey("/api/addon/win-rate-calculator");
	assert.equal(response.status, 502);
});

test("browsers may send the key header from any site", async () => {
	const response = await call("/api/esports/ph/teams", { method: "OPTIONS", headers: { Origin: "https://a.test", "Access-Control-Request-Headers": "x-api-key" } });
	assert.equal(response.status, 204);
	assert.match(response.headers.get("access-control-allow-headers").toLowerCase(), /x-api-key/);
	assert.ok(Number(response.headers.get("access-control-max-age")) >= 7200);
	assert.equal(env.DB.queries, 0);
});

test("the location lookup is answered from Cloudflare's own data", async () => {
	const request = new Request(`${SITE}/api/addon/ip`, { headers: { "X-API-Key": key } });
	Object.defineProperty(request, "cf", { value: { city: "Yogyakarta", region: "Yogyakarta", country: "ID" } });
	const response = await handle(request, env, ctx);
	assert.deepEqual(await response.json(), { code: 0, msg: "ok", data: { city: "Yogyakarta", state: "Yogyakarta", country: "id", lang: "en" } });
	assert.equal(response.headers.get("cache-control"), "private, no-store");
	assert.equal(origin.length, 0);
});

test("an unknown API path or a write to stored data is refused here", async () => {
	assert.equal((await call("/api/nothing")).status, 404);
	assert.equal((await withKey("/api/esports/ph/teams", {})).status, 503);
	assert.equal((await call("/api/esports/ph/teams", { method: "POST", headers: { "X-API-Key": key } })).status, 405);
	assert.equal((await withKey("/api/esports/xx/teams")).status, 404);
	assert.equal(origin.length, 0);
});

const TODAY = dayOf(Date.now());
const TOMORROW = dayOf(Date.now() + 86_400_000);
const used = (requests, id = 7, day = TODAY) => { env.DB.sqlite.prepare("INSERT INTO usage (day, app_id, requests, last_at) VALUES (?, ?, ?, 0)").run(day, id, requests); forgetKeys(); };

test("an allowance for today only, and one from tomorrow, apply on their own days", async () => {
	set(`today_limit = 5000, today_day = '${TODAY}', next_limit = 2000, next_day = '${TOMORROW}'`);
	const limit = async (now) => (await handle(new Request(`${SITE}/api/esports/ph/teams`, { headers: { "X-API-Key": key } }), env, ctx, now)).status && (await handle(new Request(`${SITE}/api/addon/win-rate-calculator`, { headers: { "X-API-Key": key } }), env, ctx, now)).headers.get("x-ratelimit-limit");
	assert.equal(await limit(Date.now()), "5000");
	assert.equal(await limit(Date.now() + 86_400_000), "2000");
	set("next_limit = NULL, next_day = NULL");
	assert.equal(await limit(Date.now() + 86_400_000), "1000");
});

test("two keys of one app share its allowance; an old key stops at its time", async () => {
	const second = await createKey();
	addKey(second, Date.now() + 60_000);
	set("daily_limit = 3");
	await store("/api/esports/ph/teams", { teams: [1] });
	const other = (now) => handle(new Request(`${SITE}/api/esports/ph/teams`, { headers: { "X-API-Key": second.key } }), env, ctx, now);
	assert.deepEqual([(await withKey("/api/esports/ph/teams")).status, (await other()).status, (await withKey("/api/esports/ph/teams")).status, (await other()).status], [200, 200, 200, 429]);
	assert.deepEqual(await code(await other(Date.now() + 120_000)), [401, "INVALID_API_KEY"]);
});

test("a paused app is told so, with the reason; an app after its last day is refused", async () => {
	set("paused_at = 1, pause_reason = 'Please cache.'");
	const response = await withKey("/api/esports/ph/teams");
	assert.equal(response.status, 403);
	const body = await response.json();
	assert.deepEqual([body.code, body.details], ["APP_PAUSED", "Please cache."]);
	set("paused_at = NULL, ends_on = '2026-01-01'");
	assert.deepEqual(await code(await withKey("/api/esports/ph/teams")), [401, "INVALID_API_KEY"]);
	set(`ends_on = '${TODAY}'`);
	assert.deepEqual(await code(await withKey("/api/esports/ph/teams")), [503, "DATA_NOT_COLLECTED"]);
});

test("near the day's total, callers without a key stop first, then apps, never the website", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	const all = async () => [(await call("/api/esports/ph/teams")).status, (await withKey("/api/esports/ph/teams")).status, (await call("/api/esports/ph/teams", { headers: { "Sec-Fetch-Site": "same-origin" } })).status];
	used(90_000, 3);
	assert.deepEqual(await all(), [503, 200, 200]);
	used(7_000, 4);
	assert.deepEqual(await all(), [503, 503, 200]);
	assert.deepEqual(await code(await withKey("/api/esports/ph/teams")), [503, "SERVICE_BUSY"]);
});

test("every call is counted where it belongs: apps, pages and refusals", async () => {
	Math.random = () => 0;
	await store("/api/esports/id/matches/12", { games: [1] });
	const tag = (await withKey("/api/esports/id/matches/12")).headers.get("etag");
	await withKey("/api/esports/id/matches/12", { "If-None-Match": tag });
	await call("/docs");
	await call("/api/heroes");
	await call("/api/esports/ph/teams", { headers: { "X-API-Key": "hello" } });
	set("paused_at = 1");
	await withKey("/api/esports/id/matches/12");
	await ctx.done();
	assert.deepEqual([total("requests", 7), total("refused", 7), total("requests", 3), total("refused", 4)], [2, 1, 1, 2]);
	const rows = env.DB.sqlite.prepare("SELECT what, n, same FROM calls ORDER BY what").all().map((row) => Object.values(row));
	assert.deepEqual(rows, [["!APP_PAUSED", 1, 0], ["!DATA_NOT_COLLECTED", 1, 0], ["!INVALID_API_KEY", 1, 0], ["/api/esports/id/matches/{id}", 2, 1], ["page", 1, 0]]);
	assert.ok(env.DB.sqlite.prepare("SELECT used_at FROM app_keys").get().used_at);
});

const flip = (name, active = 1, until = null) => { env.DB.sqlite.prepare("INSERT OR REPLACE INTO switches VALUES (?, ?, ?)").run(name, active, until); forgetSwitches(); };

test("maintenance refuses every API call and closes the home page, not the docs", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	flip("maintenance");
	assert.deepEqual(await code(await withKey("/api/esports/ph/teams")), [503, "SERVICE_UNAVAILABLE"]);
	const home = await call("/");
	assert.equal(home.status, 503);
	assert.match(await home.text(), /Under maintenance/);
	assert.equal((await call("/api/docs")).status, 200);
	flip("maintenance", 0);
	assert.equal((await withKey("/api/esports/ph/teams")).status, 200);
});

test("high traffic refuses only callers without a key", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	flip("high-traffic");
	assert.deepEqual(await code(await call("/api/esports/ph/teams")), [503, "SERVICE_BUSY"]);
	assert.equal((await withKey("/api/esports/ph/teams")).status, 200);
	assert.equal((await call("/api/esports/ph/teams", { headers: { "Sec-Fetch-Site": "same-origin" } })).status, 200);
});

test("player calls reach the app only with the game's server on, through the gate, and are never kept", async () => {
	const send = (headers) => call("/api/user/info", { headers: { Authorization: "Bearer x", ...headers } });
	await send({ "X-Rone-Game-Server": "on" });
	await withKey("/api/addon/win-rate-calculator", { headers: { "X-Rone-Game-Server": "on", "X-API-Key": key } });
	assert.equal(origin.length, 1);
	assert.equal(origin[0].headers.get("x-rone-game-server"), null);
	flip("game-server");
	const response = await send({ "X-API-Key": key });
	assert.equal(response.headers.get("cache-control"), "private, no-store");
	assert.deepEqual([origin[1].headers.get("x-rone-game-server"), origin[1].headers.get("authorization"), origin[1].headers.get("x-api-key")], ["on", "Bearer x", null]);
	requireKey();
	assert.equal((await send()).status, 401);
});

test("maintenance with a time opens by itself at that second, and the switch goes off", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	const at = Date.UTC(2030, 0, 1, 7);
	flip("maintenance", 1, at);
	const ask = (path, now) => handle(new Request(SITE + path, { headers: { "X-API-Key": key } }), env, ctx, now);
	const response = await ask("/api/esports/ph/teams", at - 3_600_000);
	assert.equal(response.headers.get("retry-after"), "3600");
	const body = await response.json();
	assert.equal(body.details.available_at, "2030-01-01T07:00:00Z");
	assert.match(body.message, /opens again on 01 Jan 2030 07:00 UTC/);
	assert.match(await (await ask("/", at - 1000)).text(), /07:00 UTC/);
	// Without reading the switches again: what this copy knows is enough.
	assert.equal((await ask("/", at)).status, 200);
	assert.equal((await ask("/api/esports/ph/teams", at)).status, 200);

	const rows = (text) => env.DB.sqlite.prepare(text).all();
	env.DB.sqlite.exec("UPDATE jobs SET next_at = 9e15");
	await worker.scheduled({ scheduledTime: at - 60_000 }, env);
	assert.equal(rows("SELECT active FROM switches")[0].active, 1);
	for (const minute of [0, 1]) await worker.scheduled({ scheduledTime: at + minute * 60_000 }, env);
	assert.equal(rows("SELECT active FROM switches")[0].active, 0);
	assert.deepEqual(rows("SELECT at, text FROM changes").map((row) => [row.at, /ended by itself/.test(row.text)]), [[at, true]]);
});

test("maintenance without a time stays on", async () => {
	flip("maintenance");
	await worker.scheduled({ scheduledTime: Date.UTC(2040, 0, 1) }, env);
	forgetSwitches();
	assert.equal((await call("/")).status, 503);
});

test("calls are counted by minute, one by one on a quiet day and one in five on a busy one", async () => {
	Math.random = () => 0;
	await store("/api/esports/ph/teams", { teams: [1] });
	const at = Date.UTC(2030, 0, 1, 7, 5);
	const ask = (now) => handle(new Request(`${SITE}/api/esports/ph/teams`, { headers: { "X-API-Key": key } }), env, ctx, now);
	for (const now of [at, at + 1000, at + 60_000]) { await ask(now); await ctx.done(); }
	const calls = () => env.DB.sqlite.prepare("SELECT n, minutes FROM calls WHERE app_id = 7").all().map((row) => [row.n, JSON.parse(row.minutes)]);
	assert.deepEqual(calls(), [[3, { 5: 2, 6: 1 }]]);
	env.DB.sqlite.exec("INSERT INTO usage VALUES ('2030-01-01', 3, 20000, 0, 0)");
	await ask(at + 120_000);
	await ctx.done();
	assert.deepEqual(calls(), [[8, { 5: 2, 6: 1, 7: 5 }]]);
});

test("made-up addresses never fill the database: they are counted under one name", async () => {
	Math.random = () => 0;
	await store("/api/esports/ph/standings", { standings: [] });
	for (const path of ["/api/esports/ph/standings", "/api/esports/ph/aaaa", `/api/esports/my/${"b".repeat(5000)}`, "/api/esports/id/x/y/z"]) await withKey(path);
	flip("game-server");
	globalThis.fetch = async () => Response.json({}, { status: 422 });
	for (const word of ["abc", "def"]) await withKey(`/api/user/matches/${word}`);
	await ctx.done();
	const names = env.DB.sqlite.prepare("SELECT DISTINCT what FROM calls ORDER BY what").all().map((row) => row.what);
	assert.deepEqual(names, ["/api/esports/ph/standings", "error"]);
});

test("a body too large for any calculator is refused before it is read whole", async () => {
	const send = (body) => call("/api/esports/standings/calculate", { method: "POST", body, duplex: "half", headers: { "X-API-Key": key } });
	assert.equal((await send("x".repeat(100_000))).status, 200);
	assert.deepEqual(await code(await send("x".repeat(100_001))), [413, "BODY_TOO_LARGE"]);
	let sent = 0;
	const endless = new ReadableStream({ pull(controller) { sent += 1; controller.enqueue(new Uint8Array(50_000)); } });
	assert.equal((await send(endless)).status, 413);
	assert.ok(sent < 10);
	assert.equal(origin.length, 1);
});

test("the reader gets only the headers it needs, so nobody can pretend to be another address", async () => {
	flip("game-server");
	await withKey("/api/user/info", { authorization: "Bearer x", "x-forwarded-for": "8.8.8.8", forwarded: "for=8.8.8.8", "x-real-ip": "8.8.8.8", cookie: "a=b", "x-rone-game-server": "off", accept: "application/json" });
	assert.deepEqual([...origin[0].headers.keys()].sort(), ["accept", "authorization", "x-rone-game-server"]);
	assert.equal(origin[0].headers.get("x-rone-game-server"), "on");
});

test("only player calls carry visitor details and only Cloudflare supplies the address", async () => {
	flip("game-server");
	const headers = {
		"cf-connecting-ip": "2400:9800:61:9d1b::1", "x-rone-client-ip": "8.8.8.8", "x-forwarded-for": "8.8.8.8",
		"user-agent": "PlayerApp/1", "accept-language": "id-ID,en;q=0.8", cookie: "session=private", authorization: "Bearer x",
	};
	await withKey("/api/user/stats", headers);
	assert.deepEqual(Object.fromEntries(origin[0].headers), {
		"x-rone-client-ip": headers["cf-connecting-ip"], "x-rone-game-server": "on",
		"user-agent": headers["user-agent"], "accept-language": headers["accept-language"], authorization: "Bearer x",
	});
	await withKey("/api/addon/win-rate-calculator", headers);
	assert.deepEqual(Object.fromEntries(origin[1].headers), {});
	await withKey("/api/user/stats", { "x-rone-client-ip": "8.8.8.8" });
	assert.equal(origin[2].headers.has("x-rone-client-ip"), false);
});

test("an image can never run as a page on our address", async () => {
	await storeAnswer(env, "/api/esports/kh/images/a.svg", "<svg onload='x'/>", "image/svg+xml", 0);
	const { headers } = await call("/api/esports/kh/images/a.svg");
	assert.match(headers.get("content-security-policy"), /default-src 'none'.*sandbox/);
	assert.equal(headers.get("x-content-type-options"), "nosniff");
});

test("one game account gets few sign-in tries a minute, however the caller writes its number", async () => {
	flip("game-server");
	const sign = (action, body) => call(`/api/user/auth/${action}`, { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body), headers: { "X-API-Key": key } });
	const account = { role_id: 1234567890, zone_id: 1234, vc: 1 };
	for (let n = 0; n < 5; n += 1) assert.equal((await sign("login", { ...account, vc: n })).status, 200);
	for (const same of [1234567890, "1234567890", " 1234567890 "]) assert.deepEqual(await code(await sign("login", { ...account, role_id: same })), [429, "TOO_MANY_SIGN_INS"]);
	assert.equal((await sign("login", { ...account, role_id: 1234567891 })).status, 200);
	assert.equal((await sign("send-vc", account)).status, 200);
	for (const bad of ["{", "[]", "null", { ...account, role_id: "1_234567890" }, { ...account, zone_id: null }, { vc: 1 }]) assert.deepEqual(await code(await sign("login", bad)), [422, "VALIDATION_ERROR"]);
	assert.equal(origin.length, 7);
	assert.deepEqual(await origin[0].json(), { ...account, vc: 0 });
});

test("one visitor cannot use up the website's share, or go round the key rule for long by looking like the website", async () => {
	await store("/api/esports/ph/teams", { teams: [] });
	const site = (ip) => call("/api/esports/ph/teams", { headers: { "sec-fetch-site": "same-origin", "cf-connecting-ip": ip } });
	for (let n = 0; n < 1000; n += 1) assert.equal((await site("192.0.2.1")).status, 200);
	assert.deepEqual(await code(await site("192.0.2.1")), [429, "DAILY_LIMIT_REACHED"]);
	assert.equal((await site("192.0.2.2")).status, 200);
	assert.equal((await withKey("/api/esports/ph/teams", { "cf-connecting-ip": "192.0.2.1" })).status, 200);
	const tomorrow = await handle(new Request(`${SITE}/api/esports/ph/teams`, { headers: { "sec-fetch-site": "same-origin", "cf-connecting-ip": "192.0.2.1" } }), env, ctx, Date.now() + 86_400_000);
	assert.equal(tomorrow.status, 200);
});

test("Arena Academy's pages count as our website: a browser cannot keep a key secret", async () => {
	requireKey();
	await store("/api/esports/ph/teams", { teams: [] });
	const from = (origin) => call("/api/esports/ph/teams", { headers: { origin, "sec-fetch-site": "same-site" } });
	assert.equal((await from("https://arena-academy.rone.dev")).status, 200);
	for (const other of ["https://arena-academy.rone.dev.evil.test", "http://arena-academy.rone.dev", "https://other.rone.dev"]) assert.equal((await from(other)).status, 401);
});
