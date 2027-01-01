/**
 * The public front of Rone Arena API: checks the caller, sends stored answers, and runs the collector on a schedule.
 *
 * League, hero and academy answers come from R2. Only calculators, enabled player calls and collector
 * requests reach the private Worker `rone-arena-reader` (`READER`).
 */
import { isImagePath, isLeaguePath, sendAnswer, sendImage } from "./answers.js";
import { collect } from "./collector.js";
import { gameRoute, sendGame, warmGame } from "./game.js";
import { DAY, PAGES, REFUSED, dayOf } from "./apps.js";
import { checkCaller, tally } from "./keys.js";
import { isOpen, sendPage } from "./pages.js";
import { CORS, backAt, maintenancePage, preflight, problem } from "./replies.js";
import { endMaintenance, switches } from "./switches.js";

// Game data the collector does not fetch yet (docs/rebuild-plan.md). Asking for it must call nobody.
const NOT_COLLECTED = /^\/api\/(news|media|lore|patches|search|feeds)(\/|$)/;
// Worked out by the reader. The simulator reads the league's schedule there, at most once every 5 minutes for a league.
const TOOLS = /^\/api\/(addon\/win-rate-calculator|esports\/(standings\/calculate|(id|ph|my|kh)\/standings\/simulate))$/;

const PASSED_ON = ["accept", "content-type"];
const PLAYER_HEADERS = ["authorization", "user-agent", "accept-language"];
// The longest real one, a full season for the simulator, is about half of this.
const MAX_BODY = 100_000;
const SIGN_IN = /^\/api\/user\/auth\/(login|send-vc)$/;

/** The body of a request, or `null` when it is too large. Reading stops there: a Worker copy has 128 MB for everyone. */
async function bodyOf(request) {
	if (Number(request.headers.get("content-length")) > MAX_BODY) return null;
	const parts = [];
	let size = 0;
	for await (const part of request.body ?? []) {
		size += part.byteLength;
		if (size > MAX_BODY) return null;
		parts.push(part);
	}
	return new Blob(parts).arrayBuffer();
}

/**
 * A sign-in code has four digits, so tries are counted per game account, whoever sends them: 5 a minute. The account's
 * numbers are sent on as they were counted, so no other way of writing them gets more tries.
 */
async function signIn(env, action, body) {
	let form;
	try {
		form = JSON.parse(new TextDecoder().decode(body));
	} catch {
		form = null;
	}
	const [role_id, zone_id] = ["role_id", "zone_id"].map((name) => (["number", "string"].includes(typeof form?.[name]) ? Number(form[name]) : 0));
	if (![role_id, zone_id].every((id) => Number.isSafeInteger(id) && id > 0)) return { refusal: problem(422, "VALIDATION_ERROR", "Send role_id and zone_id as whole numbers, in JSON.") };
	const { success } = await env.SIGN_INS.limit({ key: `${action}:${role_id}:${zone_id}` });
	if (!success) return { refusal: problem(429, "TOO_MANY_SIGN_INS", "Too many sign-in tries for this account. Wait a minute.", null, { "retry-after": "60" }) };
	return { body: JSON.stringify({ ...form, role_id, zone_id }) };
}

async function passOn(request, env, url, path, extra, player = false) {
	const headers = new Headers();
	for (const name of PASSED_ON) if (request.headers.has(name)) headers.set(name, request.headers.get(name));
	if (player) {
		headers.set("x-rone-game-server", "on");
		for (const name of PLAYER_HEADERS) if (request.headers.has(name)) headers.set(name, request.headers.get(name));
		// Preserve the public hop across the private binding. Never copy a caller's forwarding chain.
		const ip = request.headers.get("cf-connecting-ip");
		if (ip) headers.set("x-rone-client-ip", ip);
	}
	let body;
	if (request.method !== "GET" && request.method !== "HEAD") {
		body = await bodyOf(request);
		if (body === null) return problem(413, "BODY_TOO_LARGE", "The body is too large.");
		const [, action] = SIGN_IN.exec(path) ?? [];
		if (action) {
			const checked = await signIn(env, action, body);
			if (checked.refusal) return checked.refusal;
			body = checked.body;
		}
	}
	let response;
	try {
		response = await env.READER.fetch(url.href, {
			method: request.method,
			headers,
			body,
			redirect: "manual",
		});
	} catch (error) {
		console.error(`the reader cannot be reached: ${error.message}`);
		return problem(502, "NOT_AVAILABLE", "This is not available right now. Try again in a few minutes.");
	}
	const answer = new Response(response.body, response);
	// The body is already unpacked here; Cloudflare compresses it again for visitors who accept that.
	answer.headers.delete("content-encoding");
	answer.headers.delete("content-length");
	for (const [name, value] of Object.entries(extra)) answer.headers.set(name, value);
	return answer;
}

function whereFrom(request) {
	const { city = null, region = null, country = null } = request.cf ?? {};
	if (!country) return problem(503, "LOCATION_NOT_AVAILABLE", "Your location is not known.");
	const data = { city, state: region, country: country.toLowerCase(), lang: "en" };
	return Response.json({ code: 0, msg: "ok", data }, { headers: { ...CORS, "cache-control": "private, no-store" } });
}

/** An address without its ids, to count by. Only for a good answer: a refused one can hold any made-up words. */
const shape = (path) => path.replace(/^(\/api\/user\/[^/]+(?:\/[a-z-]+)?).*$/, "$1").replace(/\/(matches|teams|players)\/[^/]+$/, "/$1/{id}");

/** The answer, and what to count: `{ response, app, what }`. `app` is `null` when the caller could not be looked up. */
async function route(request, env, ctx, now, url) {
	const pages = async (response) => ({ response: await response, app: PAGES, what: "page" });
	const refuse = (status, code, ...rest) => ({ response: problem(status, code, ...rest), app: REFUSED, what: `!${code}` });
	if (request.method === "OPTIONS" && url.pathname.startsWith("/api")) return pages(preflight(request));
	const on = await switches(env, now);
	if (url.pathname === "/" && on.has("maintenance")) return pages(maintenancePage(on.get("maintenance"), now));
	if (url.pathname !== "/api" && !url.pathname.startsWith("/api/")) return pages(sendPage(request, env, url.pathname));

	let path;
	try {
		path = decodeURIComponent(url.pathname).replace(/\/+$/, "");
	} catch {
		return refuse(400, "BAD_REQUEST", "The address is not valid.");
	}
	if (isOpen(path)) return pages(sendPage(request, env, path));
	if (on.has("maintenance")) {
		const back = backAt(on.get("maintenance"), now);
		return refuse(503, "SERVICE_UNAVAILABLE", `The API is under maintenance. ${back.text}`, back.at && { available_at: back.at }, { "retry-after": back.wait });
	}
	const player = path.startsWith("/api/user/");
	if (player && !on.has("game-server")) {
		return refuse(503, "USER_ENDPOINT_NOT_AVAILABLE", "Player endpoints are not available right now.", "Sign-in, profile, matches and friends are turned off. Other endpoints are not affected.");
	}
	if (NOT_COLLECTED.test(path)) return refuse(503, "DATA_NOT_COLLECTED", "This data is not available yet. League data under /api/esports is.");

	const tool = TOOLS.test(path);
	const game = gameRoute(path);
	const reads = request.method === "GET" || request.method === "HEAD";
	if (!tool && !player && !game && path !== "/api/addon/ip" && !isLeaguePath(path)) return refuse(404, "NOT_FOUND", "There is no endpoint at this address.");
	if (!tool && !player && !reads) return refuse(405, "METHOD_NOT_ALLOWED", "This endpoint only answers GET.", null, { allow: "GET, HEAD, OPTIONS" });
	if (isImagePath(path)) return pages(sendImage(request, env, path));

	const { app, code, refusal, headers } = await checkCaller(request, env, ctx, now, on.has("high-traffic"));
	if (refusal) return { response: refusal, app, what: `!${code}` };
	let response;
	// The edge never stores player data. The reader can reuse a read for the same account for a minute.
	if (player) response = await passOn(request, env, url, path, { ...CORS, ...headers, "cache-control": "private, no-store" }, player);
	else if (tool) response = await passOn(request, env, url, path, { ...CORS, ...headers, "cache-control": "private" });
	else if (path === "/api/addon/ip") response = whereFrom(request);
	else if (game) {
		try {
			response = await sendGame(request, env, ctx, path, url.searchParams, headers, now);
		} catch {
			response = problem(503, "SERVICE_UNAVAILABLE", "Game data is temporarily unavailable.", null, { ...headers, "retry-after": "60" });
		}
	}
	else response = await sendAnswer(request, env, path, url.searchParams, headers);
	return { response, app, what: response.status < 400 ? game ?? shape(path) : response.status === 404 ? "not found" : "error" };
}

export async function handle(request, env, ctx, now = Date.now()) {
	const { response, app, what } = await route(request, env, ctx, now, new URL(request.url));
	if (app !== null) tally(env, ctx, now, app, what, response.status === 304);
	return request.method === "HEAD" && response.body ? new Response(null, response) : response;
}

/** Once a day: details are kept for 14 days, daily totals for 13 months. */
async function forgetOld(env, now) {
	await env.DB.batch([
		env.DB.prepare("DELETE FROM game_fills WHERE started < ?").bind(now - DAY),
		env.DB.prepare("DELETE FROM calls WHERE day < ?").bind(dayOf(now - 14 * DAY)),
		env.DB.prepare("DELETE FROM usage WHERE day < ?").bind(dayOf(now - 400 * DAY)),
	]);
}

export default {
	fetch: (request, env, ctx) => handle(request, env, ctx),
	async scheduled(event, env) {
		try {
			await endMaintenance(env, event.scheduledTime);
		} catch (error) {
			console.error(`maintenance not ended: ${error.message}`);
		}
		const at = new Date(event.scheduledTime);
		// Its own run, so a collector run keeps all its CPU.
		if (at.getUTCHours() === 0 && at.getUTCMinutes() === 5) return forgetOld(env, event.scheduledTime);
		const report = await collect(env);
		const game = await warmGame(env, event.scheduledTime);
		console.log(JSON.stringify({ collected: report, game: game?.status }));
	},
};
