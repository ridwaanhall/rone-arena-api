/**
 * The website: plain files, drawn once by `scripts/build_site.py`. Cloudflare answers nearly all of them without running
 * this Worker (free, and not counted in the day). Only `/` (maintenance) and `/api...` come here first: see `wrangler.jsonc`.
 */
import { dated } from "./dated.js";
import { CORS, problem } from "./replies.js";

// The open paths that share /api/ with the data, and the file of each.
const FILES = new Map([
	["/api", "/api/index.json"],
	["/api/buckme", "/api/buckme.json"],
	["/api/openapi.json", "/api/openapi.json"],
	["/api/docs", "/api/docs"],
	["/api/redoc", "/api/redoc"],
]);

// The files whose answer also depends on the day.
const DATED = new Set(["/api/index.json", "/api/buckme.json"]);

export const isOpen = (path) => FILES.has(path) || path === "/api/support";

export async function sendPage(request, env, path) {
	if (path === "/api/support") return new Response(null, { status: 308, headers: { ...CORS, location: "/api/buckme" } });
	if (request.method !== "GET" && request.method !== "HEAD") return problem(405, "METHOD_NOT_ALLOWED", "This address only answers GET.", null, { allow: "GET, HEAD" });
	const file = FILES.get(path) ?? (path === "/" ? "/" : null);
	if (!file) return problem(404, "NOT_FOUND", "There is no page at this address.");
	const ask = new Headers();
	// A dated file is read whole: its fingerprint would say "unchanged" on a day that changes the answer.
	for (const name of DATED.has(file) ? [] : ["if-none-match", "accept-encoding"]) if (request.headers.has(name)) ask.set(name, request.headers.get(name));
	const stored = await env.SITE.fetch(new Request(new URL(file, request.url), { method: request.method, headers: ask }));
	if (file === "/" || !file.endsWith(".json")) return stored;
	const change = DATED.has(file) && request.method === "GET" && stored.ok;
	const answer = new Response(change ? JSON.stringify(dated(await stored.json(), new Date().toISOString().slice(0, 10))) : stored.body, stored);
	if (DATED.has(file)) for (const name of ["etag", "last-modified", "content-length", "content-encoding"]) answer.headers.delete(name);
	for (const [name, value] of Object.entries(CORS)) answer.headers.set(name, value);
	answer.headers.set("cache-control", "public, max-age=300");
	return answer;
}
