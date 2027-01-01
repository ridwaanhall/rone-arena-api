import assert from "node:assert/strict";
import { test } from "node:test";
import { dated } from "../src/dated.js";
import { sendPage } from "../src/pages.js";
import { SITE, fakeEnv } from "./fakes.js";

const tier = (key, places, open) => ({ key, places, open });
const buckme = () => ({ data: {
	goal: { now: 10, since: "2027-01-01", period: "month" },
	tiers: [tier("supporter", null, null), tier("gold", 3, 2)],
	sponsors: [{ name: "Name", tier: "supporter", until: "2027-03-02" }, { name: "Logo", tier: "gold", until: "2027-02-10" }],
} });
const on = (day, body = buckme()) => dated(body, day).data;

test("the month's amount starts at 0 again on the first of the next month", () => {
	assert.deepEqual(on("2027-01-31").goal, { now: 10, since: "2027-01-01", period: "month" });
	assert.deepEqual(on("2027-02-01").goal, { now: 0, since: "2027-02-01", period: "month" });
	assert.equal(on("2028-01-05").goal.since, "2028-01-01");
	const about = (day) => dated({ meta: { support: { donation_now: 10, donation_since: "2027-01-01", donation_period: "month" } } }, day).meta.support;
	assert.equal(about("2027-01-31").donation_now, 10);
	assert.deepEqual([about("2027-02-01").donation_now, about("2027-02-01").donation_since], [0, "2027-02-01"]);
});

test("a sponsor leaves the day after the last paid day, and the place is open again", () => {
	assert.deepEqual(on("2027-02-10").sponsors.map((s) => s.name), ["Name", "Logo"]);
	assert.deepEqual([on("2027-02-11").sponsors.map((s) => s.name), on("2027-02-11").tiers[1].open], [["Name"], 3]);
	assert.equal(on("2027-03-02").sponsors.length, 1);
	assert.deepEqual([on("2027-03-03").sponsors, on("2027-03-03").tiers[0].open], [[], null]);
});

test("an answer without these parts is left as it is", () => {
	for (const body of [{ links: [] }, { status: "available" }, { data: null }]) assert.deepEqual(dated(structuredClone(body), "2030-01-01"), body);
});

test("the open answers are dated, and a browser cannot keep an old one by its fingerprint", async () => {
	const before = SITE["/api/buckme.json"];
	const old = buckme();
	old.data.goal.since = "2020-01-01";
	old.data.sponsors[1].until = "2020-01-31";
	old.data.sponsors[0].until = "2999-01-01";
	SITE["/api/buckme.json"] = JSON.stringify(old);
	const response = await sendPage(new Request("https://arena.rone.dev/api/buckme", { headers: { "if-none-match": '"x"' } }), fakeEnv(), "/api/buckme");
	SITE["/api/buckme.json"] = before;
	const { data } = await response.json();
	assert.deepEqual([data.goal.now, data.sponsors.map((s) => s.name)], [0, ["Name"]]);
	assert.equal(response.headers.get("etag"), null);
	assert.equal(response.headers.get("content-type"), "application/json");
	assert.equal(response.headers.get("cache-control"), "public, max-age=300");
});
