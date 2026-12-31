import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { handle } from "../admin/index.js";
import { dayAfter, dayOf, hashKey } from "../src/apps.js";
import { fakeCtx, fakeEnv } from "./fakes.js";

const SITE = "https://admin.test";
const NOW = Date.UTC(2027, 0, 5, 12);
const TODAY = dayOf(NOW);
let env, ctx;

const signedIn = (email) => ({ ...fakeCtx(), access: { getIdentity: async () => ({ email }) } });

beforeEach(() => {
	env = { ...fakeEnv(), ADMIN_EMAILS: "owner@example.com, Second@example.com" };
	ctx = signedIn("owner@example.com");
});

const sql = (text, ...values) => env.DB.sqlite.prepare(text).all(...values);
const get = async (path) => { const response = await handle(new Request(SITE + path), env, ctx, NOW); return { status: response.status, text: await response.text(), headers: response.headers }; };
const post = async (path, form = {}, headers = { origin: SITE }) => {
	const response = await handle(new Request(SITE + path, { method: "POST", body: new URLSearchParams(form), headers }), env, ctx, NOW);
	return { status: response.status, text: await response.text(), to: response.headers.get("location") };
};
const add = async (name = "Stats Bot", more = {}) => {
	const { text } = await post("/apps", { name, contact: "bot@app.example", limit: "1000", ...more });
	return { key: /rone_[0-9a-f]{40}/.exec(text)?.[0], app: sql("SELECT * FROM apps WHERE name = ?", name)[0], text };
};
const used = (id, requests) => sql("INSERT INTO usage (day, app_id, requests, last_at) VALUES (?, ?, ?, ?)", TODAY, id, requests, NOW);
const row = (id) => sql("SELECT * FROM apps WHERE id = ?", id)[0];

test("only the allowed addresses get in, signed in through Access", async () => {
	assert.equal((await get("/")).status, 200);
	for (const other of [signedIn("second@EXAMPLE.com")]) { ctx = other; assert.equal((await get("/apps")).status, 200); }
	for (const other of [signedIn("stranger@example.com"), signedIn(undefined), signedIn(""), fakeCtx()]) {
		ctx = other;
		for (const path of ["/", "/apps", "/data", "/changes"]) assert.equal((await get(path)).status, 403);
		assert.equal((await post("/apps", { name: "x", contact: "a@b.co", limit: "1000" })).status, 403);
	}
	ctx = signedIn("");
	env.ADMIN_EMAILS = "";
	assert.equal((await get("/")).status, 403);
	assert.equal(sql("SELECT * FROM apps WHERE own = 0").length, 0);
});

test("a form on another site cannot change anything", async () => {
	for (const headers of [{}, { origin: "https://evil.test" }]) assert.equal((await post("/apps", { name: "x", contact: "a@b.co", limit: "1000" }, headers)).status, 403);
	assert.equal(sql("SELECT * FROM apps WHERE own = 0").length, 0);
});

test("a new app gets a key that is shown once and stored only as a hash", async () => {
	const { key, app, text } = await add();
	assert.ok(text.includes("Shown once"));
	assert.equal(sql("SELECT * FROM app_keys")[0].key_hash, await hashKey(key));
	assert.ok(!JSON.stringify([sql("SELECT * FROM app_keys"), sql("SELECT * FROM changes"), sql("SELECT * FROM apps")]).includes(key));
	assert.ok(!(await get(`/apps/${app.uid}`)).text.includes(key));
	assert.equal((await get("/apps/999")).status, 404);
});

test("a wrong form is refused and keeps what was typed", async () => {
	await add();
	for (const [form, error] of [[{ name: "" }, "Type the name"], [{ name: "stats bot" }, "Another app"], [{ name: "website" }, "Another app"], [{ contact: "nope" }, "email address"], [{ limit: "50000" }, "free to give"], [{ ends: "2026-01-01" }, "already passed"]]) {
		const result = await post("/apps", { name: "New & <b>one", contact: "a@b.co", limit: "1000", ...form });
		assert.equal(result.status, 422);
		assert.ok(result.text.includes(error), error);
	}
	assert.ok((await post("/apps", { name: "New <b>one", contact: "nope", limit: "1000" })).text.includes("New &lt;b&gt;one"));
	assert.equal(sql("SELECT * FROM apps WHERE own = 0").length, 1);
});

test("a new key leaves the old one 7 days; two at most; ending one keeps the other for good", async () => {
	const { app } = await add();
	assert.equal((await post(`/apps/${app.uid}/key`)).status, 200);
	const [old, fresh] = sql("SELECT * FROM app_keys ORDER BY ends_at IS NULL");
	assert.equal(old.ends_at, Date.UTC(2027, 0, 12));
	assert.equal(fresh.ends_at, null);
	assert.equal((await post(`/apps/${app.uid}/key`)).status, 422);
	await post(`/apps/${app.uid}/end-key`, { tail: fresh.tail });
	assert.deepEqual(sql("SELECT tail, ends_at FROM app_keys").map((item) => Object.values(item)), [[old.tail, null]]);
});

test("an allowance for today, from tomorrow and from now on", async () => {
	const { app } = await add();
	const save = (limit, start, more) => post(`/apps/${app.uid}/allowance`, { limit, start, ...more });
	assert.equal((await save("5,000", "today")).to, `/apps/${app.uid}?done=allowance`);
	assert.deepEqual([row(app.id).daily_limit, row(app.id).today_limit, row(app.id).today_day], [1000, 5000, TODAY]);
	await save("3000", "tomorrow");
	assert.deepEqual([row(app.id).today_limit, row(app.id).next_limit, row(app.id).next_day], [5000, 3000, dayAfter(TODAY)]);
	await save("2000", "now");
	assert.deepEqual([row(app.id).daily_limit, row(app.id).today_day, row(app.id).next_day], [2000, null, null]);
	for (const bad of ["0", "-5", "x", "1e3", ""]) assert.equal((await save(bad, "now")).status, 422);
	assert.equal((await save("20000", "now")).status, 303);
	assert.equal((await save("20001", "tomorrow")).status, 422);
});

test("an allowance at or below today's use asks first", async () => {
	const { app } = await add();
	used(app.id, 800);
	const asked = await post(`/apps/${app.uid}/allowance`, { limit: "500", start: "now" });
	assert.ok(asked.text.includes('data-ask="lower"') && asked.text.includes("Stop Stats Bot for today?"));
	assert.equal(row(app.id).daily_limit, 1000);
	assert.equal((await post(`/apps/${app.uid}/allowance`, { limit: "500", start: "tomorrow" })).status, 303);
	await post(`/apps/${app.uid}/allowance`, { limit: "500", start: "now", sure: "1" });
	assert.equal(row(app.id).daily_limit, 500);
});

test("pause with a reason, and resume", async () => {
	const { app } = await add();
	await post(`/apps/${app.uid}/pause`, { reason: "Please <cache>" });
	assert.equal(row(app.id).pause_reason, "Please <cache>");
	assert.ok((await get(`/apps/${app.uid}`)).text.includes("Please &lt;cache&gt;"));
	await post(`/apps/${app.uid}/resume`);
	assert.equal(row(app.id).paused_at, null);
});

test("removing an app needs its exact name and leaves one line in the changes", async () => {
	const { app } = await add();
	used(app.id, 10);
	const wrong = await post(`/apps/${app.uid}/remove`, { typed: "stats" });
	assert.ok(wrong.status === 422 && wrong.text.includes('data-ask="remove"'));
	assert.ok(row(app.id));
	assert.equal((await post(`/apps/${app.uid}/remove`, { typed: "Stats Bot" })).to, "/apps?done=removed");
	for (const table of ["app_keys", "usage"]) assert.equal(sql(`SELECT * FROM ${table}`).length, 0);
	assert.match((await get("/changes")).text, /Stats Bot was removed/);
});

test("our own shares of the day are not apps and cannot be changed", async () => {
	for (const id of [1, 2, 3, 4]) {
		assert.equal((await get(`/apps/${id}`)).status, 404);
		assert.equal((await post(`/apps/${id}/remove`, { typed: "website" })).status, 404);
	}
	assert.equal(sql("SELECT * FROM apps").length, 4);
	assert.equal((await post("/apps/1/constructor")).status, 404);
});

test("details can be changed, and every page opens with real numbers", async () => {
	const { app } = await add();
	await post(`/apps/${app.uid}/edit`, { contact: "new@app.example", about: "Bot", ends: "2027-01-06" });
	assert.equal(row(app.id).contact, "new@app.example");
	used(app.id, 900);
	sql("INSERT INTO calls (day, app_id, hour, what, n, same) VALUES (?, ?, 3, '/api/esports/id/standings', 900, 100), (?, ?, 4, '!DAILY_LIMIT_REACHED', 45, 0)", TODAY, app.id, TODAY, app.id);
	sql("INSERT INTO jobs (path, source, priority, every, stored_at) VALUES ('/a', 'id', 0, 1, ?)", NOW);
	sql("INSERT INTO sources (name, paused_until, pause) VALUES ('id', ?, 1)", NOW + 1000);
	const today = (await get("/")).text;
	for (const text of ["99,100 requests left until 07:00", "Stats Bot runs out near", "45 stopped", "Indonesia refused us", "19,000"]) assert.ok(today.includes(text), text);
	const one = (await get(`/apps/${app.uid}`)).text;
	for (const text of ["/api/esports/id/standings", "Red: used everything, 1 day", "6 Jan 2027"]) assert.ok(one.includes(text), text);
	for (const path of ["/apps", "/apps/new", "/data", "/switches", "/changes"]) {
		const { status, text, headers } = await get(path);
		assert.equal(status, 200);
		assert.ok(!/undefined|NaN|\[object|null<|>false/.test(text), path);
		assert.match(headers.get("content-security-policy"), /frame-ancestors 'none'/);
		assert.match(headers.get("cache-control"), /no-store/);
	}
	for (const text of [today, one]) assert.ok(!/undefined|NaN|\[object|null<|>false/.test(text));
});

test("switches are saved, written down and shown on Today", async () => {
	assert.equal((await post("/switches", { name: "maintenance", active: "1" })).to, "/switches?done=switched");
	assert.ok((await get("/")).text.includes("Maintenance is on"));
	assert.match((await get("/changes")).text, /Maintenance was switched on/);
	await post("/switches", { name: "maintenance", active: "0" });
	assert.equal(sql("SELECT * FROM switches WHERE active = 1").length, 0);
	for (const name of ["debug", "constructor", ""]) assert.equal((await post("/switches", { name, active: "1" })).status, 422);
});

test("callers without a key can be stopped early, and allowed again until the announced day", async () => {
	await post("/switches", { name: "no-key", active: "0" });
	assert.equal(row(2).ends_on, dayAfter(TODAY, -1));
	assert.ok((await get("/apps")).text.includes("30,000 requests a day are still free"));
	await add("Big app", { limit: "10000" });
	await post("/switches", { name: "no-key", active: "1" });
	assert.equal(row(2).ends_on, "2027-01-31");
});

test("maintenance can carry the time it is expected to be over, in WIB", async () => {
	const save = (until) => post("/switches", { name: "maintenance", active: "1", until });
	for (const bad of ["2027-01-05T18:59", "tomorrow", "2027-13-01T00:00"]) assert.equal((await save(bad)).status, 422);
	await save("2027-01-06T14:00");
	assert.equal(sql("SELECT until FROM switches")[0].until, Date.UTC(2027, 0, 6, 7));
	assert.match((await get("/switches")).text, /Expected back: 6 Jan 14:00 WIB/);
	assert.match((await get("/changes")).text, /switched on, expected back on 6 Jan 14:00 WIB/);
	await save("");
	assert.equal(sql("SELECT until FROM switches")[0].until, null);
});

test("a share too thin for its name is drawn without one, so names never overlap", async () => {
	await add();
	assert.doesNotMatch((await get("/")).text, /<b>Apps<\/b>/);
	assert.match((await get("/")).text, /<b>Spare<\/b>/);
	sql("UPDATE apps SET daily_limit = 6000 WHERE own = 0");
	assert.match((await get("/")).text, /<b>Apps<\/b>/);
});

test("the allowance form starts at the usual choice and says nothing about a plan that changes nothing", async () => {
	const { app } = await add();
	assert.match((await get(`/apps/${app.uid}`)).text, /value="now" checked/);
	await post(`/apps/${app.uid}/allowance`, { limit: "1000", start: "tomorrow" });
	assert.match((await get(`/apps/${app.uid}`)).text, /Now <b>1,000<\/b> every day/);
	await post(`/apps/${app.uid}/allowance`, { limit: "2000", start: "tomorrow" });
	assert.match((await get(`/apps/${app.uid}`)).text, /2,000 a day from/);
});

test("an app's address is a random UUID, never its row number", async () => {
	const { app } = await add();
	assert.match(app.uid, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
	assert.equal((await get(`/apps/${app.uid}`)).status, 200);
	for (const old of [app.id, 1, 2]) assert.equal((await get(`/apps/${old}`)).status, 404);
	assert.equal((await post(`/apps/${app.id}/pause`)).status, 404);
	for (const own of sql("SELECT uid FROM apps WHERE own = 1")) {
		assert.match(own.uid, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
		assert.equal((await get(`/apps/${own.uid}`)).status, 404);
	}
	for (const page of ["/", "/apps", "/changes"]) assert.doesNotMatch((await get(page)).text, /\/apps\/\d+["/]/);
});
