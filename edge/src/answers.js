/** Stored answers: one R2 object per API path, written by the collector and sent to visitors as it is. */
import { CORS, problem } from "./replies.js";

// Raise the version when the shape of the answers changes, so an old copy is never sent as a new one.
const PREFIX = "v1";
const NOT_FOUND = { matches: "MATCH_NOT_FOUND", teams: "TEAM_NOT_FOUND", players: "PLAYER_NOT_FOUND" };
// Indonesia's site has two languages; its other pages and the other leagues have one.
const WITH_LANGUAGE = /^\/api\/esports\/id\/(schedule|playoffs|standings)$/;
const LEAGUE_PATH = /^\/api\/esports\/(id|ph|my|kh)\//;
const IMAGE_PATH = /^\/api\/esports\/(id|kh)\/images\//;

export async function storeAnswer(env, path, body, contentType, now) {
	await env.ANSWERS.put(PREFIX + path, body, {
		httpMetadata: { contentType },
		customMetadata: { fetched_at: new Date(now).toISOString() },
	});
}

export const readAnswer = (env, path) => env.ANSWERS.get(PREFIX + path);
export const headAnswer = (env, path) => env.ANSWERS.head(PREFIX + path);
// An initial snapshot uploaded to R2 directly uses the object's own timestamp.
export const fetchedAt = (stored) => stored.customMetadata?.fetched_at ?? stored.uploaded.toISOString();

export const isLeaguePath = (path) => LEAGUE_PATH.test(path);
export const isImagePath = (path) => IMAGE_PATH.test(path);

const sameTag = (header, tag) => header?.split(",").some((item) => item.trim().replace(/^W\//, "") === tag || item.trim() === "*");

export function reply(request, stored, cacheControl, extra, body = stored.body, variant = null, sourceTime = fetchedAt(stored)) {
	const headers = {
		...CORS,
		...extra,
		"content-type": stored.httpMetadata.contentType,
		"cache-control": cacheControl,
		"x-rone-fetched-at": sourceTime,
	};
	// A slice of the original answer cannot reuse the whole object's tag.
	if (body === stored.body || variant) {
		headers.etag = variant ? stored.httpEtag.slice(0, -1) + "-" + variant + '"' : stored.httpEtag;
		if (sameTag(request.headers.get("if-none-match"), headers.etag)) return new Response(null, { status: 304, headers });
	}
	return new Response(request.method === "HEAD" ? null : body, { headers });
}

const invalid = (name, message) => problem(422, "VALIDATION_ERROR", "Validation failed.", [{ loc: ["query", name], msg: message }]);

/** One league answer. `path` is decoded and has no trailing slash. */
export async function sendAnswer(request, env, path, query, extra) {
	let key = path;
	if (WITH_LANGUAGE.test(path)) {
		const language = query.get("lang") ?? "en";
		if (language !== "en" && language !== "id") return invalid("lang", "Input should be 'en' or 'id'");
		key += `?lang=${language}`;
	}
	const week = path.endsWith("/schedule") ? query.get("week") : null;
	if (week !== null && !/^[1-9]\d{0,3}$/.test(week)) return invalid("week", "Input should be a whole number from 1");

	const stored = await readAnswer(env, key);
	if (!stored) {
		const [, , , , kind, id] = path.split("/");
		if (id && NOT_FOUND[kind]) return problem(404, NOT_FOUND[kind], "It does not exist, or it has not been collected yet.");
		return problem(503, "DATA_NOT_COLLECTED", "This data has not been collected yet. Try again later.", null, { "retry-after": "600" });
	}
	// Private: a shared cache would hand the answer to callers without a key.
	const cacheControl = "private, max-age=300";
	if (week === null) return reply(request, stored, cacheControl, extra);

	const { weeks } = await stored.json();
	const chosen = weeks.filter((item) => item.week === Number(week));
	if (!chosen.length) {
		const available = weeks.map((item) => item.week).join(", ") || "none";
		return problem(404, "WEEK_NOT_FOUND", `Week ${week} is not in the regular season. Available weeks: ${available}.`);
	}
	return reply(request, stored, cacheControl, extra, JSON.stringify({ weeks: chosen }));
}

// Images come from the leagues' sites. An SVG can hold a script, which must not run on our own address.
const ONLY_AN_IMAGE = { "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox", "x-content-type-options": "nosniff" };

export async function sendImage(request, env, path) {
	const stored = await readAnswer(env, path);
	return stored ? reply(request, stored, "public, max-age=86400", ONLY_AN_IMAGE) : problem(404, "IMAGE_NOT_FOUND", "There is no image here.");
}
