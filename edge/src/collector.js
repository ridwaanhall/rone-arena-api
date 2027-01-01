/**
 * Fetch what is due, a little at a time, and store it. The only code that causes a call to a league's site.
 *
 * The parsing happens in the private reader (`READER`, src/app/reader.py): it answers the same paths live, so this only asks for a path and keeps the
 * answer. One request at a time. A source that refuses is left alone for an hour, then twice as long each time, up to a
 * day. It never tries another way in.
 */
import { readAnswer, storeAnswer } from "./answers.js";

export const MINUTE = 60_000;
export const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

// A run may use 10 ms of CPU on Cloudflare's free plan: 5 jobs took 8 to 17 ms, so 3. About 1.8 a minute are due once
// everything is stored, so fewer than 2 would never catch up.
const JOBS_A_RUN = 3;
const RUN_MS = 40_000;
// A picked job is not due again for this long, so a slow run and the next one never fetch the same path.
const CLAIM_MS = 3 * MINUTE;
const TIMEOUT_MS = 40_000;
const REFUSED = new Set([403, 429]);

// Ids and image names come from the leagues' sites, so a path made from them must stay under the league's own.
const SAFE = /^\/api\/esports\/(id|ph|my|kh)(\/[^/?#\\%\x00-\x1f]+)+(\?lang=(en|id))?$/;
const isSafe = ({ path }) => path.length <= 300 && SAFE.test(path) && !path.split("/").some((part) => part === "." || part === "..");

const job = (path, priority, every) => ({ path, source: path.split("/")[3], priority, every });

function fixedJobs() {
	const jobs = [];
	for (const league of ["id", "ph", "my", "kh"]) {
		const base = `/api/esports/${league}`;
		const languages = league === "id" ? ["?lang=en", "?lang=id"] : [""];
		for (const list of ["schedule", "playoffs", "standings"]) {
			for (const language of languages) jobs.push(job(`${base}/${list}${language}`, 0, 10 * MINUTE));
		}
		jobs.push(job(`${base}/teams`, 0, DAY));
		const statistics = ["teams", "players", "heroes"];
		if (league === "id" || league === "kh") statistics.push("hero-pools", "player-pools", "mvp");
		if (league === "my") statistics.push("savage-maniac");
		for (const name of statistics) jobs.push(job(`${base}/statistics/${name}`, 1, 2 * HOUR));
	}
	return jobs;
}

export const FIXED_JOBS = fixedJobs();

/** Every list in the answer is empty: a page read at a bad moment, or a season that has not started. */
function isEmpty(data) {
	const lists = Object.values(data).filter(Array.isArray);
	return lists.length > 0 && lists.every((list) => list.length === 0);
}

function* matchesIn(value) {
	if (Array.isArray(value)) for (const item of value) yield* matchesIn(item);
	else if (value && typeof value === "object") {
		if (value.match_id && value.status) yield value;
		else for (const item of Object.values(value)) if (typeof item === "object") yield* matchesIn(item);
	}
}

/** The further paths an answer leads to: its teams, matches, players and images. */
function linksIn(path, data, text) {
	const [, , , league, kind, id] = path.split("?")[0].split("/");
	const base = `/api/esports/${league}`;
	const found = [];
	if (kind === "schedule" || kind === "playoffs") {
		for (const { match_id: match, status } of matchesIn(data)) {
			// Cambodia's site has no match pages.
			if (league === "kh" || status === "scheduled") continue;
			found.push(job(`${base}/matches/${match}`, 2, status === "finished" ? 14 * DAY : 10 * MINUTE));
		}
	}
	if (kind === "teams" && !id) for (const { team_id: team } of data.teams ?? []) if (team) found.push(job(`${base}/teams/${team}`, 2, DAY));
	if (kind === "teams" && id && league === "kh") {
		for (const { player_id: player } of data.players ?? []) if (player) found.push(job(`${base}/players/${player}`, 3, 3 * DAY));
	}
	for (const [, encoded] of text.matchAll(/%2Fapi%2F(esports%2F(?:id|kh)%2Fimages%2F[^"&\\]+)/g)) {
		// The proxy's address holds the image's own address, so it is encoded twice.
		try {
			found.push(job(`/api/${decodeURIComponent(decodeURIComponent(encoded))}`, 4, 30 * DAY));
		} catch {
			// Not an address.
		}
	}
	return found.filter(isSafe);
}

/** Add new paths. A match that has just ended is due again now, for its final figures. The database compares, not this code. */
async function addJobs(env, jobs) {
	const unique = [...new Map(jobs.map((item) => [item.path, item])).values()];
	if (!unique.length) return;
	await env.DB.prepare(
		"INSERT INTO jobs (path, source, priority, every) SELECT value ->> 'path', value ->> 'source', value ->> 'priority', value ->> 'every' FROM json_each(?1) WHERE true ON CONFLICT (path) DO UPDATE SET every = excluded.every, next_at = 0 WHERE every <> excluded.every",
	).bind(JSON.stringify(unique)).run();
}

const isImage = (path) => path.includes("/images/");

export async function askReader(env, path) {
	const headers = { "user-agent": "RoneArenaCollector/1.0", accept: isImage(path) ? "image/*" : "application/json" };
	const [name, query] = path.split("?");
	const url = env.PUBLIC_URL + name.split("/").map(encodeURIComponent).join("/") + (query ? `?${query}` : "");
	return env.READER.fetch(url, { headers, signal: AbortSignal.timeout(TIMEOUT_MS), redirect: "manual" });
}

/** What came back: `stored`, `refused`, `missing` or `failed`, with the links of a stored answer. */
async function read(env, item, response, now) {
	if (REFUSED.has(response.status)) return { outcome: "refused", why: response.status };
	const type = response.headers.get("content-type") ?? "";
	if (response.status === 404) {
		// The reader says why in JSON. Anything else means that something else answered, not that the page is gone.
		if (!type.startsWith("application/json")) throw new Error("the reader did not answer");
		return { outcome: "missing" };
	}
	if (response.status !== 200) return { outcome: "failed", why: response.status };
	if (isImage(item.path)) {
		if (!type.startsWith("image/")) return { outcome: "failed", why: type };
		await storeAnswer(env, item.path, await response.arrayBuffer(), type, now);
		return { outcome: "stored", links: [] };
	}
	const text = await response.text();
	let data;
	try {
		data = JSON.parse(text);
	} catch {
		return { outcome: "failed", why: "not JSON" };
	}
	if (!data || typeof data !== "object" || Array.isArray(data)) return { outcome: "failed", why: "unexpected shape" };
	if (item.stored_at && isEmpty(data)) {
		const since = item.empty_since ?? now;
		if (now - since < DAY) {
			const before = await readAnswer(env, item.path);
			if (before && !isEmpty(await before.json())) return { outcome: "failed", why: "empty", emptySince: since };
		}
	}
	await storeAnswer(env, item.path, text, "application/json", now);
	return { outcome: "stored", links: linksIn(item.path, data, text) };
}

export async function collect(env, now = Date.now()) {
	const started = Date.now();
	const db = env.DB;
	const report = { stored: 0, failed: 0, refused: [] };
	const { n } = await db.prepare("SELECT count(*) AS n FROM jobs WHERE priority < 2").first();
	if (n === 0) await addJobs(env, FIXED_JOBS);

	const { results: due } = await db.prepare(
		"UPDATE jobs SET next_at = ?1 + ?3 WHERE path IN (SELECT j.path FROM jobs j LEFT JOIN sources s ON s.name = j.source WHERE j.next_at <= ?1 AND COALESCE(s.paused_until, 0) <= ?1 ORDER BY j.priority, j.next_at LIMIT ?2) RETURNING *",
	).bind(now, JOBS_A_RUN, CLAIM_MS).all();
	due.sort((a, b) => a.priority - b.priority);
	const { results: paused } = await db.prepare("SELECT * FROM sources").all();
	const pauses = new Map(paused.map((row) => [row.name, row.pause]));
	const stopped = new Set();
	const links = [];

	for (const item of due) {
		if (stopped.has(item.source)) continue;
		if (Date.now() - started > RUN_MS) break;
		let result;
		let unreachable = false;
		try {
			result = await read(env, item, await askReader(env, item.path), now);
		} catch (error) {
			unreachable = true;
			result = { outcome: "failed", why: error.message };
		}

		if (result.outcome === "stored") {
			report.stored += 1;
			links.push(...result.links);
			await db.prepare("UPDATE jobs SET next_at = ?, fails = 0, stored_at = ?, empty_since = NULL WHERE path = ?").bind(now + item.every, now, item.path).run();
			if (pauses.delete(item.source)) await db.prepare("DELETE FROM sources WHERE name = ?").bind(item.source).run();
			continue;
		}
		if (result.outcome === "missing") {
			await db.prepare("UPDATE jobs SET next_at = ? WHERE path = ?").bind(now + DAY, item.path).run();
			continue;
		}
		console.warn(`not collected: ${item.path}: ${result.outcome} (${result.why})`);
		if (result.outcome === "refused") {
			const pause = Math.min((pauses.get(item.source) ?? HOUR / 2) * 2, DAY);
			await db.prepare("INSERT INTO sources (name, paused_until, pause) VALUES (?1, ?2, ?3) ON CONFLICT (name) DO UPDATE SET paused_until = ?2, pause = ?3").bind(item.source, now + pause, pause).run();
			report.refused.push(item.source);
			stopped.add(item.source);
			continue;
		}
		report.failed += 1;
		const wait = Math.min(10 * MINUTE * 2 ** item.fails, DAY);
		await db.prepare("UPDATE jobs SET next_at = ?, fails = fails + 1, empty_since = ? WHERE path = ?").bind(now + wait, result.emptySince ?? null, item.path).run();
		if (unreachable) break;
	}
	await addJobs(env, links);
	return report;
}
