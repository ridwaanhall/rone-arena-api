/**
 * The public front of Rone Arena API: checks the caller, sends stored answers, and runs the collector on a schedule.
 *
 * No visitor's request reaches the game's server or makes a league's site work: league data comes from R2 only. The
 * website, the docs and the calculators are passed on to the app (`ORIGIN`).
 */
import { isImagePath, isLeaguePath, sendAnswer, sendImage } from "./answers.js";
import { collect } from "./collector.js";
import { checkCaller } from "./keys.js";
import { CORS, preflight, problem } from "./replies.js";

// Game data the collector does not fetch yet (docs/rebuild-plan.md). Asking for it must call nobody.
const NOT_COLLECTED = /^\/api\/(heroes|academy|news|media|lore|patches|search|feeds)(\/|$)/;
const OPEN = new Set(["/api", "/api/docs", "/api/docs/oauth2-redirect", "/api/redoc", "/api/openapi.json", "/api/buckme", "/api/support"]);
// Worked out by the app. The simulator reads the league's schedule there, at most once every 5 minutes for a league.
const TOOLS = /^\/api\/(addon\/win-rate-calculator|esports\/(standings\/calculate|(id|ph|my|kh)\/standings\/simulate))$/;

async function passOn(request, env, url, extra = {}) {
	const headers = new Headers(request.headers);
	headers.delete("x-api-key");
	headers.delete("x-rone-origin-key");
	headers.set("x-forwarded-host", url.host);
	if (env.ORIGIN_KEY) headers.set("x-rone-origin-key", env.ORIGIN_KEY);
	const hasBody = request.method !== "GET" && request.method !== "HEAD";
	let response;
	try {
		response = await fetch(env.ORIGIN + url.pathname + url.search, {
			method: request.method,
			headers,
			body: hasBody ? await request.arrayBuffer() : undefined,
			redirect: "manual",
		});
	} catch (error) {
		console.error(`the app cannot be reached: ${error.message}`);
		return problem(502, "ORIGIN_UNREACHABLE", "This page is not available right now. Try again in a few minutes.");
	}
	const answer = new Response(response.body, response);
	// The body is already unpacked here; Cloudflare compresses it again for visitors who accept that.
	answer.headers.delete("content-encoding");
	answer.headers.delete("content-length");
	for (const [name, value] of Object.entries(extra)) answer.headers.set(name, value);
	const location = answer.headers.get("location");
	if (location?.startsWith(env.ORIGIN)) answer.headers.set("location", url.origin + location.slice(env.ORIGIN.length));
	return answer;
}

function whereFrom(request) {
	const { city = null, region = null, country = null } = request.cf ?? {};
	if (!country) return problem(503, "LOCATION_NOT_AVAILABLE", "Your location is not known.");
	const data = { city, state: region, country: country.toLowerCase(), lang: "en" };
	return Response.json({ code: 0, msg: "ok", data }, { headers: { ...CORS, "cache-control": "private, no-store" } });
}

export async function handle(request, env, ctx, now = Date.now()) {
	const url = new URL(request.url);
	if (url.pathname !== "/api" && !url.pathname.startsWith("/api/")) return passOn(request, env, url);
	if (request.method === "OPTIONS") return preflight(request);

	let path;
	try {
		path = decodeURIComponent(url.pathname).replace(/\/+$/, "");
	} catch {
		return problem(400, "BAD_REQUEST", "The address is not valid.");
	}
	if (OPEN.has(path)) return passOn(request, env, url);
	if (path.startsWith("/api/user/")) {
		return problem(503, "USER_ENDPOINT_NOT_AVAILABLE", "Player endpoints are not available right now.", "Sign-in, profile, matches and friends are turned off. Other endpoints are not affected.");
	}
	if (NOT_COLLECTED.test(path)) return problem(503, "DATA_NOT_COLLECTED", "This data is not available yet. League data under /api/esports is.");

	const tool = TOOLS.test(path);
	const reads = request.method === "GET" || request.method === "HEAD";
	if (!tool && path !== "/api/addon/ip" && !isLeaguePath(path)) return problem(404, "NOT_FOUND", "There is no endpoint at this address.");
	if (!tool && !reads) return problem(405, "METHOD_NOT_ALLOWED", "This endpoint only answers GET.", null, { allow: "GET, HEAD, OPTIONS" });
	if (isImagePath(path)) return sendImage(request, env, path);

	const { refusal, headers } = await checkCaller(request, env, ctx, now);
	if (refusal) return refusal;
	if (tool) return passOn(request, env, url, { ...CORS, ...headers, "cache-control": "private" });
	if (path === "/api/addon/ip") return whereFrom(request);
	return sendAnswer(request, env, path, url.searchParams, headers);
}

export default {
	fetch: (request, env, ctx) => handle(request, env, ctx),
	async scheduled(event, env) {
		const report = await collect(env);
		console.log(JSON.stringify({ collected: report }));
	},
};
