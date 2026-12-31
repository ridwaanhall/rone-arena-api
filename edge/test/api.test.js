import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { createKey } from "../src/keys.js";
import { handle } from "../src/index.js";
import { forgetKeys } from "../src/keys.js";
import { storeAnswer } from "../src/answers.js";
import { fakeCtx, fakeEnv } from "./fakes.js";

const SITE = "https://arena.rone.dev";
let env, ctx, key, origin;

beforeEach(async () => {
	forgetKeys();
	env = fakeEnv();
	ctx = fakeCtx();
	const made = await createKey();
	key = made.key;
	env.DB.sqlite.prepare("INSERT INTO api_keys (id, name, key_hash, daily_limit) VALUES (7, 'Test app', ?, 1000)").run(made.hash);
	origin = [];
	globalThis.fetch = async (input, init) => {
		const request = new Request(input, init);
		origin.push(request);
		return new Response("from origin", { status: 200, headers: { "content-type": "text/html" } });
	};
});

const call = (path, init = {}) => handle(new Request(SITE + path, init), env, ctx);
const withKey = (path, headers = {}) => call(path, { headers: { "X-API-Key": key, ...headers } });
const store = (path, data) => storeAnswer(env, path, JSON.stringify(data), "application/json", Date.UTC(2026, 11, 31));
const requireKey = () => env.DB.sqlite.exec("UPDATE api_keys SET active = 0 WHERE name = 'no-key'");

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
	assert.equal(env.DB.queries, 0);
});

test("a wrong or switched-off key is refused", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	const other = await createKey();
	for (const bad of ["hello", other.key]) {
		const response = await call("/api/esports/ph/teams", { headers: { "X-API-Key": bad } });
		assert.equal(response.status, 401);
		assert.equal((await response.json()).code, "INVALID_API_KEY");
	}
	env.DB.sqlite.exec("UPDATE api_keys SET active = 0 WHERE id = 7");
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
	env.DB.sqlite.exec("UPDATE api_keys SET daily_limit = 3 WHERE id = 7");
	const seen = [];
	for (let i = 0; i < 5; i += 1) seen.push((await withKey("/api/esports/ph/teams")).status);
	assert.deepEqual(seen, [200, 200, 200, 429, 429]);
	const over = await withKey("/api/esports/ph/teams");
	assert.equal((await over.json()).code, "DAILY_LIMIT_REACHED");
	assert.ok(Number(over.headers.get("retry-after")) > 0);
	assert.equal(over.headers.get("x-ratelimit-limit"), "3");
	assert.equal(over.headers.get("x-ratelimit-remaining"), "0");
	const tomorrow = new Date(Date.now() + 86_400_000);
	const next = await handle(new Request(`${SITE}/api/esports/ph/teams`, { headers: { "X-API-Key": key } }), env, ctx, tomorrow.getTime());
	assert.equal(next.status, 200);
});

test("use is counted in the database, so every copy of the Worker sees it", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	for (let i = 0; i < 400; i += 1) await withKey("/api/esports/ph/teams");
	await ctx.done();
	const { total } = env.DB.sqlite.prepare("SELECT SUM(requests) AS total FROM usage WHERE key_id = 7").get();
	assert.ok(total > 250 && total < 550, String(total));
	env.DB.sqlite.exec("UPDATE usage SET requests = 1000");
	forgetKeys();
	assert.equal((await withKey("/api/esports/ph/teams")).status, 429);
});

test("a database failure does not take the data down", async () => {
	await store("/api/esports/ph/teams", { teams: [1] });
	env.DB.broken = true;
	assert.equal((await withKey("/api/esports/ph/teams")).status, 200);
	assert.equal((await call("/api/esports/ph/teams", { headers: { "X-API-Key": "hello" } })).status, 401);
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

test("the site and the calculators go to the app; the key stays here", async () => {
	env.ORIGIN_KEY = "shared";
	const page = await call("/docs/heroes?x=1");
	assert.equal(await page.text(), "from origin");
	assert.equal(origin[0].url, "https://origin.test/docs/heroes?x=1");
	assert.equal(origin[0].headers.get("x-rone-origin-key"), "shared");
	await call("/api/esports/standings/calculate", { method: "POST", body: "{}", headers: { "X-API-Key": key } });
	assert.equal(origin[1].method, "POST");
	assert.equal(origin[1].headers.get("x-api-key"), null);
	await withKey("/api/addon/win-rate-calculator?match-now=1");
	assert.equal(origin.length, 3);
	requireKey();
	forgetKeys();
	assert.equal((await call("/api/addon/win-rate-calculator")).status, 401);
	assert.equal((await call("/api/docs")).status, 200);
});

test("the app's compression is not passed on: Cloudflare compresses for each visitor", async () => {
	globalThis.fetch = async () => new Response("plain", { headers: { "content-encoding": "br", "content-length": "3" } });
	const response = await call("/docs");
	assert.equal(response.headers.get("content-encoding"), null);
	assert.equal(response.headers.get("content-length"), null);
});

test("a redirect from the app never shows its own address", async () => {
	globalThis.fetch = async () => new Response(null, { status: 307, headers: { location: "https://origin.test/buckme" } });
	assert.equal((await call("/support")).headers.get("location"), "https://arena.rone.dev/buckme");
});

test("an unreachable app is a clear 502", async () => {
	globalThis.fetch = async () => { throw new TypeError("no route"); };
	const response = await call("/docs");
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
