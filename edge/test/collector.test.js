import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { FIXED_JOBS, HOUR, MINUTE, collect } from "../src/collector.js";
import { fakeEnv } from "./fakes.js";

const START = Date.UTC(2027, 0, 1);
let env, asked, answers;

beforeEach(() => {
	env = fakeEnv();
	asked = [];
	answers = () => ({ teams: [{ team_id: "onic" }] });
	globalThis.fetch = async (url) => {
		const path = String(url).replace("https://arena.rone.dev", "");
		asked.push(path);
		const result = answers(path);
		return result instanceof Response ? result : Response.json(result);
	};
});

const jobs = (where = "1") => env.DB.sqlite.prepare(`SELECT * FROM jobs WHERE ${where} ORDER BY path`).all();
const job = (path) => env.DB.sqlite.prepare("SELECT * FROM jobs WHERE path = ?").get(path);
const only = (...paths) => {
	env.DB.sqlite.exec("DELETE FROM jobs");
	for (const path of paths) env.DB.sqlite.prepare("INSERT INTO jobs (path, source, priority, every) VALUES (?, ?, 0, ?)").run(path, path.split("/")[3], 10 * MINUTE);
};
const refuse = (status, code) => Response.json({ status: "error", code }, { status });
const body = (path) => env.ANSWERS.objects.get(`v1${path}`)?.body.toString();

test("every league list is a fixed job", () => {
	const paths = FIXED_JOBS.map((item) => item.path);
	assert.equal(new Set(paths).size, paths.length);
	// 43 GET esports paths, less 8 with an id, plus Indonesia's schedule, playoffs and standings in its own language.
	assert.equal(paths.length, 43 - 8 + 3);
});

test("a run fetches a small number of answers, one after another, and stores them", async () => {
	let open = 0;
	answers = () => { assert.equal(open, 0); return { teams: [1] }; };
	const report = await collect(env, START);
	assert.ok(asked.length > 0 && asked.length <= 3);
	assert.equal(report.stored, asked.length);
	assert.equal(env.ANSWERS.puts, asked.length);
	const [key, stored] = [...env.ANSWERS.objects][0];
	assert.ok(key.startsWith("v1/api/esports/"));
	assert.equal(stored.customMetadata.fetched_at, "2027-01-01T00:00:00.000Z");
});

test("everything is stored after a few runs, then nothing until it is due", async () => {
	answers = () => ({ rows: [1] });
	for (let run = 0; run < 14; run += 1) await collect(env, START + run);
	assert.equal(env.ANSWERS.objects.size, FIXED_JOBS.length);
	asked.length = 0;
	await collect(env, START + MINUTE);
	assert.equal(asked.length, 0);
	await collect(env, START + 11 * MINUTE);
	assert.ok(asked.length > 0);
});

test("a source that refuses is left alone for an hour, then twice as long; the others go on", async () => {
	only("/api/esports/id/teams", "/api/esports/id/statistics/teams", "/api/esports/ph/teams");
	answers = (path) => (path.includes("/id/") ? refuse(429, "UPSTREAM_RATE_LIMITED") : { teams: [1] });
	await collect(env, START);
	assert.equal(asked.filter((path) => path.includes("/id/")).length, 1);
	assert.ok(asked.includes("/api/esports/ph/teams"));
	asked.length = 0;
	await collect(env, START + HOUR - 1);
	assert.equal(asked.filter((path) => path.includes("/id/")).length, 0);
	await collect(env, START + HOUR + 1);
	assert.equal(asked.filter((path) => path.includes("/id/")).length, 1);
	asked.length = 0;
	await collect(env, START + 2 * HOUR + 30 * MINUTE);
	assert.equal(asked.filter((path) => path.includes("/id/")).length, 0);
	answers = () => ({ teams: [1] });
	await collect(env, START + 3 * HOUR + 2);
	assert.equal(asked.filter((path) => path.includes("/id/")).length, 2);
	assert.equal(env.DB.sqlite.prepare("SELECT count(*) AS n FROM sources").get().n, 0);
});

test("the wait never grows past a day", async () => {
	only("/api/esports/id/teams");
	answers = () => refuse(403, "UPSTREAM_REQUEST_FAILED");
	let now = START;
	for (let i = 0; i < 12; i += 1) { await collect(env, now); now += 25 * HOUR; }
	assert.equal(env.DB.sqlite.prepare("SELECT pause FROM sources").get().pause, 24 * HOUR);
	assert.equal(asked.length, 12);
});

test("two runs at the same time never fetch the same thing", async () => {
	await Promise.all([collect(env, START), collect(env, START + 1)]);
	assert.equal(new Set(asked).size, asked.length);
	assert.equal(asked.length, 6);
});

test("a bad answer never replaces a good one", async () => {
	const path = "/api/esports/ph/teams";
	only(path);
	await collect(env, START);
	const good = body(path);
	let now = START;
	for (const bad of [refuse(502, "UPSTREAM_PAGE_CHANGED"), new Response("<html>", { headers: { "content-type": "text/html" } }), new Response("{\"teams\":[", { headers: { "content-type": "application/json" } }), Response.json([]), Response.json({ teams: [] })]) {
		answers = () => bad;
		env.DB.sqlite.exec("UPDATE jobs SET next_at = 0");
		now += MINUTE;
		await collect(env, now);
		assert.equal(body(path), good);
	}
});

test("a list that stays empty for a day is really empty", async () => {
	const path = "/api/esports/ph/playoffs";
	only(path);
	answers = () => ({ seeds: [1], days: [1] });
	await collect(env, START);
	answers = () => ({ seeds: [], days: [] });
	await collect(env, START + HOUR);
	assert.match(body(path), /1/);
	env.DB.sqlite.exec("UPDATE jobs SET next_at = 0");
	await collect(env, START + 26 * HOUR);
	assert.equal(body(path), '{"seeds":[],"days":[]}');
});

test("an answer that is empty from the start is stored", async () => {
	only("/api/esports/kh/playoffs");
	answers = () => ({ seeds: [], days: [] });
	await collect(env, START);
	assert.ok(body("/api/esports/kh/playoffs"));
});

test("a failing answer waits longer each time and does not hold up another league", async () => {
	only("/api/esports/id/teams", "/api/esports/ph/teams");
	answers = (path) => (path.includes("/id/") ? refuse(502, "UPSTREAM_PAGE_CHANGED") : { teams: [1] });
	await collect(env, START);
	assert.equal(job("/api/esports/id/teams").next_at, START + 10 * MINUTE);
	await collect(env, START + 11 * MINUTE);
	assert.equal(job("/api/esports/id/teams").next_at, START + 31 * MINUTE);
	assert.equal(env.DB.sqlite.prepare("SELECT count(*) AS n FROM sources").get().n, 0);
});

test("a run stops when the app itself cannot be reached", async () => {
	only("/api/esports/id/teams", "/api/esports/ph/teams");
	answers = () => { throw new TypeError("no route"); };
	await collect(env, START);
	assert.equal(asked.length, 1);
});

test("teams, matches, players and images are found in the answers", async () => {
	only("/api/esports/kh/teams", "/api/esports/id/schedule?lang=en");
	const image = "https://wsrv.nl/?url=https%3A%2F%2Farena.rone.dev%2Fapi%2Fesports%2Fkh%2Fimages%2Fteams%2Fteam%2520rvz%2520w.webp";
	answers = (path) => {
		if (path.includes("/images/")) return new Response(new Uint8Array([1]), { headers: { "content-type": "image/webp" } });
		if (path.endsWith("/kh/teams")) return { teams: [{ team_id: "team-rvz", logo: image }] };
		if (path.includes("/kh/teams/")) return { team_id: "team-rvz", players: [{ player_id: "d7" }, { player_id: null }] };
		if (path.includes("schedule")) return { weeks: [{ days: [{ matches: [{ match_id: "1036", status: "finished" }, { match_id: "1037", status: "in_progress" }, { match_id: "1038", status: "scheduled" }, { match_id: null, status: "finished" }] }] }] };
		return { ok: true };
	};
	await collect(env, START);
	assert.ok(job("/api/esports/kh/teams/team-rvz"));
	assert.ok(job("/api/esports/id/matches/1036").every > 24 * HOUR);
	assert.ok(job("/api/esports/id/matches/1037").every <= 10 * MINUTE);
	assert.equal(job("/api/esports/id/matches/1038"), undefined);
	await collect(env, START + 1);
	await collect(env, START + 2);
	assert.ok(job("/api/esports/kh/players/d7"));
	assert.ok(env.ANSWERS.objects.has("v1/api/esports/kh/images/teams/team rvz w.webp"));
	assert.ok(asked.includes("/api/esports/kh/images/teams/team%20rvz%20w.webp"));
});

test("a match that has ended is fetched once more, then rarely", async () => {
	only("/api/esports/id/schedule?lang=en");
	let status = "in_progress";
	answers = (path) => (path.includes("schedule") ? { weeks: [{ days: [{ matches: [{ match_id: "1", status }] }] }] } : { games: [1] });
	await collect(env, START);
	await collect(env, START + 1);
	status = "finished";
	asked.length = 0;
	await collect(env, START + 11 * MINUTE);
	await collect(env, START + 12 * MINUTE);
	await collect(env, START + 13 * MINUTE);
	assert.ok(asked.includes("/api/esports/id/matches/1"));
	const { next_at: next, every } = job("/api/esports/id/matches/1");
	assert.ok(every > 24 * HOUR && next > START + 24 * HOUR);
	await collect(env, START + 25 * MINUTE);
	assert.equal(job("/api/esports/id/matches/1").next_at, next);
});

test("an empty 404 means the app is gone, not the page: tried again in 10 minutes, and the run stops", async () => {
	only("/api/esports/id/standings?lang=en", "/api/esports/my/standings");
	const asked = [];
	answers = (path) => {
		asked.push(path);
		return new Response(null, { status: 404 });
	};
	const report = await collect(env, START);
	assert.equal(asked.length, 1);
	assert.equal(report.failed, 1);
	assert.equal(env.DB.sqlite.prepare("SELECT max(next_at) AS n FROM jobs").get().n, START + 10 * MINUTE);
});

test("a page that does not exist is asked again a day later, and pauses nothing", async () => {
	only("/api/esports/id/matches/9");
	answers = () => refuse(404, "MATCH_NOT_FOUND");
	await collect(env, START);
	assert.equal(job("/api/esports/id/matches/9").next_at, START + 24 * HOUR);
	assert.equal(env.DB.sqlite.prepare("SELECT count(*) AS n FROM sources").get().n, 0);
});

test("a league page cannot lead the collector to any other address", async () => {
	only("/api/esports/kh/teams");
	const image = (text) => `https://proxy.test/?url=${encodeURIComponent(encodeURIComponent(`/api/esports/kh/images/${text}`)).replaceAll("%252F", "%2F")}`;
	const before = jobs().length;
	answers = () => ({ teams: [{ team_id: "../../../user/info" }, { team_id: "a?x=1" }, { team_id: "b#c" }, { team_id: "good-team" }, { team_id: "x".repeat(400) }], broken: "%2Fapi%2Fesports%2Fkh%2Fimages%2F%25E0%25A4%25A", up: image("..%2F..%2F..%2Fuser%2Finfo") });
	const report = await collect(env, START);
	assert.equal(report.stored, 1);
	assert.deepEqual(jobs().map((row) => row.path).slice(0), ["/api/esports/kh/teams", "/api/esports/kh/teams/good-team"]);
	assert.equal(before, 1);
});
