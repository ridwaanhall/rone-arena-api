import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";
import { handle } from "../admin/index.js";
import { dayAfter, dayOf, hashKey } from "../src/apps.js";
import { fakeCtx, fakeEnv } from "./fakes.js";

const SITE = "https://admin.test";
const NOW = Date.UTC(2027, 0, 5, 12);
const TODAY = dayOf(NOW);
// The admin's secret, made for this run.
const pair = await crypto.subtle.generateKey({ name: "RSA-OAEP", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["encrypt", "decrypt"]);
const KEY_LOCK = JSON.stringify(await crypto.subtle.exportKey("jwk", pair.privateKey));
let env, ctx;

const signedIn = (email) => ({ ...fakeCtx(), access: { getIdentity: async () => ({ email }) } });

beforeEach(() => {
	env = { ...fakeEnv(), ADMIN_EMAILS: "owner@example.com, Second@example.com", KEY_LOCK };
	ctx = signedIn("owner@example.com");
});

const sql = (text, ...values) => env.DB.sqlite.prepare(text).all(...values);
const get = async (path, now = NOW) => { const response = await handle(new Request(SITE + path), env, ctx, now); return { status: response.status, text: await response.text(), headers: response.headers }; };
const post = async (path, form = {}, headers = { origin: SITE }, now = NOW) => {
	const response = await handle(new Request(SITE + path, { method: "POST", body: new URLSearchParams(form), headers }), env, ctx, now);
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

test("a new app gets a key that no page or table shows in the open", async () => {
	const { key, app, text } = await add();
	assert.ok(text.includes(key));
	assert.equal(sql("SELECT * FROM app_keys")[0].key_hash, await hashKey(key));
	assert.ok(!JSON.stringify([sql("SELECT * FROM app_keys"), sql("SELECT * FROM changes"), sql("SELECT * FROM apps")]).includes(key));
	assert.ok(!(await get(`/apps/${app.uid}`)).text.includes(key));
	assert.equal((await get("/apps/999")).status, 404);
});

test("a key can be copied again from the app's page, and each copy is written down", async () => {
	const { key, app } = await add();
	const other = await add("Other Bot");
	const tail = key.slice(-4);
	assert.ok((await get(`/apps/${app.uid}`)).text.includes(`data-key="${tail}"`));
	const copied = await handle(new Request(`${SITE}/apps/${app.uid}/copy-key`, { method: "POST", body: new URLSearchParams({ tail }), headers: { origin: SITE } }), env, ctx, NOW);
	assert.equal(await copied.text(), key);
	assert.equal(copied.headers.get("content-type"), "text/plain; charset=utf-8");
	assert.equal(copied.headers.get("cache-control"), "private, no-store");
	assert.ok((await get("/changes")).text.includes(`Stats Bot: the key ending in ${tail} was copied.`));

	// Not from another site, not by a stranger, not another app's key, not an ended one.
	assert.equal((await post(`/apps/${app.uid}/copy-key`, { tail }, { origin: "https://evil.test" })).status, 403);
	assert.equal((await post(`/apps/${other.app.uid}/copy-key`, { tail })).status, 404);
	sql("UPDATE app_keys SET ends_at = ? WHERE app_id = ?", NOW - 1, app.id);
	assert.equal((await post(`/apps/${app.uid}/copy-key`, { tail })).status, 404);
	ctx = signedIn("stranger@example.com");
	assert.equal((await post(`/apps/${other.app.uid}/copy-key`, { tail: other.key.slice(-4) })).status, 403);
});

test("a key whose locked copy is missing or not its own is never handed out", async () => {
	const { key, app } = await add();
	const other = await add("Other Bot");
	const tail = key.slice(-4);
	sql("UPDATE app_keys SET locked = (SELECT locked FROM app_keys WHERE app_id = ?) WHERE app_id = ?", other.app.id, app.id);
	const swapped = await post(`/apps/${app.uid}/copy-key`, { tail });
	assert.equal(swapped.status, 409);
	assert.ok(!swapped.text.includes("rone_"));
	sql("UPDATE app_keys SET locked = NULL WHERE app_id = ?", app.id);
	assert.equal((await post(`/apps/${app.uid}/copy-key`, { tail })).status, 409);
	const { text } = await get(`/apps/${app.uid}`);
	assert.ok(!text.includes("data-key=") && text.includes("cannot be copied"));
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

test("an allowance for today, from a later day and from now on", async () => {
	const { app } = await add();
	const save = (limit, start, more) => post(`/apps/${app.uid}/allowance`, { limit, start, day: TODAY, from: dayAfter(TODAY), ...more });
	assert.equal((await save("5,000", "today")).to, `/apps/${app.uid}?done=allowance`);
	assert.deepEqual([row(app.id).daily_limit, row(app.id).today_limit, row(app.id).today_day], [1000, 5000, TODAY]);
	await save("3000", "later");
	assert.deepEqual([row(app.id).today_limit, row(app.id).next_limit, row(app.id).next_day], [5000, 3000, dayAfter(TODAY)]);
	await save("2000", "now");
	assert.deepEqual([row(app.id).daily_limit, row(app.id).today_day, row(app.id).next_day], [2000, null, null]);
	for (const bad of ["0", "-5", "x", "1e3", ""]) assert.equal((await save(bad, "now")).status, 422);
	assert.equal((await save("20000", "now")).status, 303);
	assert.equal((await save("20001", "later")).status, 422);
});

test("an allowance at or below today's use asks first", async () => {
	const { app } = await add();
	used(app.id, 800);
	const asked = await post(`/apps/${app.uid}/allowance`, { limit: "500", start: "now", day: TODAY });
	assert.ok(asked.text.includes('data-ask="lower"') && asked.text.includes("Stop Stats Bot for today?"));
	assert.equal(row(app.id).daily_limit, 1000);
	assert.equal((await post(`/apps/${app.uid}/allowance`, { limit: "500", start: "later", from: dayAfter(TODAY) })).status, 303);
	await post(`/apps/${app.uid}/allowance`, { limit: "500", start: "now", day: TODAY, sure: "1" });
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
	for (const text of ["149,100 requests left until 00:00 UTC", "Stats Bot runs out near", "45 stopped", "Indonesia refused us", "19,000"]) assert.ok(today.includes(text), text);
	const one = (await get(`/apps/${app.uid}`)).text;
	assert.ok(one.includes("DAILY_LIMIT_REACHED"));
	for (const text of ["/api/esports/id/standings", "6 Jan 2027"]) assert.ok(one.includes(text), text);
	for (const path of ["/apps", "/apps/new", "/data", "/switches", "/changes", "/limits", "/analytics"]) {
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
	assert.ok((await get("/apps")).text.includes("80,000 requests a day are still free"));
	await add("Big app", { limit: "10000" });
	await post("/switches", { name: "no-key", active: "1" });
	assert.equal(row(2).ends_on, "2027-01-31");
});

test("maintenance can carry the time it ends, in UTC", async () => {
	const save = (until) => post("/switches", { name: "maintenance", active: "1", until });
	for (const bad of ["2027-01-05T11:59", "tomorrow", "2027-13-01T00:00"]) assert.equal((await save(bad)).status, 422);
	await save("2027-01-06T07:00");
	assert.equal(sql("SELECT until FROM switches")[0].until, Date.UTC(2027, 0, 6, 7));
	assert.match((await get("/switches")).text, /opens again by itself on 6 Jan 07:00 UTC/);
	assert.match((await get("/changes")).text, /switched on, until 6 Jan 07:00 UTC/);
	assert.match((await get("/switches", Date.UTC(2027, 0, 6, 7))).text, /Everything is open/);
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

test("the allowance form starts at the usual choice, and the plan is shown by date", async () => {
	const { app } = await add();
	assert.match((await get(`/apps/${app.uid}`)).text, /value="now" checked/);
	await post(`/apps/${app.uid}/allowance`, { limit: "1000", start: "later", from: dayAfter(TODAY) });
	assert.match((await get(`/apps/${app.uid}`)).text, /From tomorrow, Wed 6 Jan 2027/);
	await post(`/apps/${app.uid}/allowance`, { limit: "2000", start: "later", from: dayAfter(TODAY) });
	assert.match((await get(`/apps/${app.uid}`)).text, /2,000 a day/);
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

test("a day in the plan is named by its date, so it reads right on the next day too", async () => {
	const { app } = await add();
	const next = NOW + 86_400_000;
	const page = `/apps/${app.uid}`;
	const plan = async (now) => /id="limit">([\s\S]*?)<form method="post"[^>]*class="top"/.exec((await get(page, now)).text)[1].replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
	assert.match(await plan(NOW), /Every day, today \(Tue 5 Jan 2027\) included 1,000 a day/);

	await post(`${page}/allowance`, { limit: "5000", start: "today", day: TODAY });
	assert.match(await plan(NOW), /Today, Tue 5 Jan 2027 Today only\. Ends at 00:00 UTC, in 12 h.* 5,000 a day From tomorrow, Wed 6 Jan 2027 Back to the usual number 1,000 a day/);
	// The next day: yesterday's extra is gone by itself, and nothing else says "today" about it.
	assert.match(await plan(next), /Every day, today \(Wed 6 Jan 2027\) included 1,000 a day/);

	await post(`${page}/allowance`, { limit: "3000", start: "later", from: "2027-01-08" });
	assert.match(await plan(NOW), /From tomorrow, Wed 6 Jan|Tomorrow, Wed 6 Jan 2027 to Thu 7 Jan 2027/);
	assert.match(await plan(next), /Today to Thu 7 Jan 2027 1,000 a day From Fri 8 Jan 2027 The later change 3,000 a day/);
	assert.match(await plan(next + 86_400_000), /Today, Thu 7 Jan 2027 1,000 a day From tomorrow, Fri 8 Jan 2027/);
	assert.match(await plan(next + 2 * 86_400_000), /Every day, today \(Fri 8 Jan 2027\) included 3,000 a day/);

	assert.equal((await post(`${page}/allowance`, { start: "cancel" })).to, `${page}?done=cancelled`);
	assert.equal(row(app.id).next_day, null);
	assert.equal((await post(`${page}/allowance`, { start: "cancel" })).status, 422);
});

test("a form left open past midnight does not change the wrong day", async () => {
	const { app } = await add();
	const next = NOW + 86_400_000;
	for (const start of ["today", "now"]) {
		const late = await post(`/apps/${app.uid}/allowance`, { limit: "5000", start, day: TODAY }, { origin: SITE }, next);
		assert.ok(late.status === 422 && late.text.includes("A new day has started"));
	}
	assert.deepEqual([row(app.id).daily_limit, row(app.id).today_day], [1000, null]);
});

test("a later change needs a real day after today, within the app's life", async () => {
	const { app } = await add("Short app", { ends: "2027-01-20" });
	const save = async (from) => (await post(`/apps/${app.uid}/allowance`, { limit: "2000", start: "later", from })).status;
	for (const bad of ["", "2027-01-04", TODAY, "2027-02-30", "2027-01-21", "soon"]) assert.equal(await save(bad), 422, bad);
	assert.equal(await save("2027-01-20"), 303);
});

test("Data separates saved copies from source pauses, counts each hero once and reads all pages", async () => {
	const files = ["v1/api/heroes/1/patches", "v1/api/heroes/2/patches", "v1/api/heroes/1/voice",
		"v1/api/heroes/1/voice?lang=id", "v1/api/heroes/3/patches", "v1/bundles/heroes/1"];
	await env.ANSWERS.put("v1/full/api/academy/heroes", JSON.stringify({ data: {
		total: 2, records: [1, 2].map(hero_id => ({ data: { hero_id } })),
	} }));
	env.ANSWERS.list = async ({ prefix, cursor }) => {
		const matches = files.filter(key => key.startsWith(prefix));
		const start = Number(cursor || 0);
		return { objects: matches.slice(start, start + 2).map(key => ({ key, size: 42, uploaded: new Date(NOW) })),
			truncated: matches.length > start + 2, cursor: String(start + 2) };
	};
	sql("INSERT INTO sources(name,paused_until,pause) VALUES ('patches',?,3600000)", NOW + 3600000);
	const { text } = await get("/data");
	assert.match(text, /Patch history · Refresh paused until 5 Jan 13:00 UTC/);
	assert.match(text, /Patch history<\/b>[^]*?Complete[^]*?2 of 2/);
	assert.match(text, /Voice[^]*?Partial[^]*?1 of 2[^]*?Hero IDs · 2/);
	assert.match(text, /Hero ratings[^]*?Unavailable/);
	assert.doesNotMatch(text, /None yet|Waiting for the game's server/);
});

test("Data never reports missing copies when an inventory is incomplete or unavailable", async () => {
	env.ANSWERS.list = async () => ({ objects: [], truncated: true });
	const { text } = await get("/data");
	assert.match(text, /Unknown/);
	assert.match(text, /Roster unavailable/);
	assert.match(text, /League data/);
	assert.doesNotMatch(text, /No copy|Publisher offline|0 of 17/);
});

test("Limits distinguishes today's cap from the daily allocation and only replaces edited overrides", async () => {
	sql("UPDATE apps SET daily_limit = 10000 WHERE id = 2");
	sql("UPDATE apps SET today_day=?, today_limit=14000 WHERE id=2", TODAY);
	used(2, 14031);
	const { text } = await get("/limits");
	assert.match(text, /14,031 of 14,000/);
	assert.match(text, /Temporary limit/);
	assert.match(text, /Unallocated/);
	const form = { "share-1": "19000", "share-2": "10000", "share-3": "20000", "share-4": "20000" };
	assert.equal((await post("/limits", form)).status, 303);
	assert.equal(row(2).today_limit, 14000);
	assert.equal((await post("/limits", { ...form, "share-2": "24000" })).status, 303);
	assert.equal(row(2).today_limit, null);
	assert.equal(row(2).today_day, null);
	assert.match((await get("/limits")).text, /14,031 of 24,000.*9,969 left/);
});

test("our own parts of the day can be set together, never past the day's total or below what must stay", async () => {
	sql("UPDATE apps SET daily_limit = 10000 WHERE id = 2");
	const now = { "share-1": "20000", "share-2": "10000", "share-3": "20000", "share-4": "30000" };
	const save = (more) => post("/limits", { ...now, ...more });
	await add();
	assert.equal((await save({ "share-2": "15000", "share-1": "18,000" })).to, "/limits?done=allowance");
	assert.deepEqual([row(1).daily_limit, row(2).daily_limit], [18000, 15000]);
	assert.match((await get("/changes")).text, /Callers without a key went from 10,000 to 15,000 a day/);
	for (const [bad, error] of [[{ "share-4": "19999" }, "at least 20,000"], [{ "share-2": "x" }, "type a number"], [{ "share-3": "140000" }, "more than the day has"]]) {
		const answer = await save({ "share-1": "18000", "share-2": "15000", ...bad });
		assert.ok(answer.status === 422 && answer.text.includes(error), error);
	}
	used(2, 500);
	assert.match((await save({ "share-1": "18000", "share-2": "400" })).text, /500 are already used today/);
	assert.equal(row(2).daily_limit, 15000);
});

test("analytics by minute, hour, day, week and month add up in UTC", async () => {
	const { app } = await add();
	const call = (day, hour, what, n, minutes) => sql("INSERT INTO calls (day, app_id, hour, what, n, minutes) VALUES (?, ?, ?, ?, ?, ?)", day, app.id, hour, what, n, JSON.stringify(minutes));
	call(TODAY, 11, "/api/esports/id/standings", 12, { 5: 5, 59: 7 });
	call(TODAY, 12, "!DAILY_LIMIT_REACHED", 3, { 0: 3 });
	call("2027-01-04", 23, "/api/esports/ph/teams", 4, { 30: 4 });
	for (const [day, n] of [[TODAY, 12], ["2027-01-04", 4], ["2027-01-03", 100], ["2026-12-31", 50]]) sql("INSERT INTO usage (day, app_id, requests, refused, last_at) VALUES (?, ?, ?, 0, 0)", day, app.id, n);
	const facts = async (query, path = `/apps/${app.uid}`) => {
		const { status, text } = await get(`${path}?${query}`);
		assert.equal(status, 200);
		assert.ok(!/undefined|NaN|\[object|Invalid/.test(text), query);
		return [/<b>([\d,]+)<\/b>Answered/, /<b>([\d,]+)<\/b>Refused<\/div><div>/].map((find) => find.exec(text)[1]);
	};
	assert.deepEqual(await facts("by=minute"), ["12", "3"]);
	assert.deepEqual(await facts("by=minute&to=2027-01-05T12:00"), ["12", "0"]);
	assert.deepEqual(await facts("by=hour"), ["16", "3"]);
	assert.deepEqual(await facts("by=hour&to=2027-01-05T00:00"), ["4", "0"]);
	assert.deepEqual(await facts("by=day"), ["166", "0"]);
	assert.deepEqual(await facts("by=day&to=2027-01-04T00:00"), ["150", "0"]);
	// Monday 4 January starts a new week; the Sunday before belongs to the last one.
	assert.match((await get(`/apps/${app.uid}?by=week`)).text, /week from 4 Jan 2027: 16 answered/);
	assert.match((await get(`/apps/${app.uid}?by=week`)).text, /week from 28 Dec 2026: 150 answered/);
	assert.match((await get(`/apps/${app.uid}?by=month`)).text, /Dec 2026: 50 answered/);
	assert.match((await get(`/apps/${app.uid}?by=month`)).text, /Jan 2027: 116 answered/);
	for (const odd of ["by=constructor", "by=hour&to=x", "by=hour&to=2099-01-01T00:00", "by=minute&to=1970-01-01T00:00"]) await facts(odd);
	assert.deepEqual(await facts("by=hour", "/analytics"), ["16", "3"]);
	assert.match((await get("/analytics")).text, /Stats Bot[\s\S]*Open/);
});

test("the admin wears the site's dark theme, links to the site and stays out of search engines", async () => {
	const { text, headers } = await get("/");
	const css = readFileSync(new URL("../../public/static/css/arena.css", import.meta.url), "utf8");
	const tokens = (part) => Object.fromEntries([...part.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})/g)].map(([, name, value]) => [name, value]));
	const block = (start) => css.slice(css.indexOf(start), css.indexOf("}", css.indexOf(start)));
	const { mark, "mark-ink": ink } = tokens(block(":root {"));
	assert.deepEqual(tokens(text.slice(0, text.indexOf("</style>"))), { mark, "mark-ink": ink, ...tokens(block(':root[data-theme="dark"]')) });
	assert.match(text, /<a href="https:\/\/arena\.rone\.dev\/"[^>]*>Open site<\/a>/);
	assert.match(text, /<meta name="robots" content="noindex, nofollow, noarchive">/);
	assert.match(headers.get("x-robots-tag"), /noindex, nofollow/);
});

test("calls to the game's server are set by kind of data, for visitors and our schedule, and closed together", async () => {
	assert.match((await get("/switches")).text, /All closed\. Nobody calls it/);
	for (const name of ["visitors-heroes", "schedule-lore", "game-server"]) assert.equal((await post("/switches", { name, active: "1" })).to, "/switches?done=switched");
	assert.match((await get("/switches")).text, /3 ways open/);
	assert.match((await get("/changes")).text, /by our schedule for &quot;Lore and voice&quot; was switched on/);
	await post("/switches", { name: "maintenance", active: "1" });
	await post("/switches", { name: "game-all" });
	assert.deepEqual(sql("SELECT name FROM switches WHERE active = 1").map((item) => item.name), ["maintenance"]);
	assert.equal((await post("/switches", { name: "visitors-everything", active: "1" })).status, 422);
});
