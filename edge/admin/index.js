/**
 * The admin: apps, keys and allowances. Its own Worker with its own address, so nothing public can reach its code.
 *
 * Two locks: Cloudflare Access in front asks for a code sent by email, and this checks the address again against the
 * secret ADMIN_EMAILS. Pages are plain HTML and forms; a change is a POST that answers with a redirect.
 */
import { dayOf } from "../src/apps.js";
import * as actions from "./actions.js";
import { analytics, use, windowOf } from "./analytics.js";
import { html, page } from "./html.js";
import * as pages from "./pages.js";
import * as read from "./read.js";
import { coverage } from "./coverage.js";

async function mayEnter(env, ctx) {
	const identity = ctx.access ? await ctx.access.getIdentity() : null;
	const email = identity?.email?.trim().toLowerCase();
	const allowed = (env.ADMIN_EMAILS ?? "").toLowerCase().split(",").map((item) => item.trim()).filter(Boolean);
	return Boolean(email) && allowed.includes(email);
}

function send(body, status = 200) {
	const nonce = crypto.randomUUID();
	return new Response(String(body).replaceAll("NONCE", nonce), {
		status,
		headers: {
			"content-type": "text/html; charset=utf-8",
			"cache-control": "private, no-store",
			"content-security-policy": `default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'nonce-${nonce}'; img-src data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'`,
			"referrer-policy": "same-origin",
			"x-content-type-options": "nosniff",
			"x-robots-tag": "noindex, nofollow",
		},
	});
}

const go = (path) => new Response(null, { status: 303, headers: { location: path, "cache-control": "no-store" } });
const message = (title, text, status) => send(page({ title, body: html`<div class="alone"><h1>${title}</h1><p>${text}</p><p><a href="/">Go to Today</a></p></div>` }), status);

/** What a visitor sees at `path`, with `extra` such as an error or a question that must be answered first. */
async function show(env, path, now, extra = {}, params = new URLSearchParams()) {
	const state = await read.everything(env.DB, now);
	const view = { ...state, now, day: dayOf(now), ...extra };
	if (path === "/") return page({ title: "Today", tab: "/", now, body: pages.today({ ...view, ...(await read.today(env.DB, view.day, now)) }) });
	if (path === "/apps") return page({ title: "Apps", tab: "/apps", now, body: pages.apps(view) });
	if (path === "/apps/new") return page({ title: "Add an app", tab: "/apps", now, body: pages.newApp(view) });
	if (path === "/limits") return page({ title: "Limits", tab: "/limits", now, body: pages.limits(view) });
	if (path === "/analytics") return page({ title: "Analytics", tab: "/analytics", now, body: analytics({ ...view, data: await use(env.DB, windowOf(params, now), null, now) }) });
	if (path === "/data") {
		const [sources, game] = await Promise.all([read.sources(env.DB), coverage(env)]);
		return page({ title: "Stored data", tab: "/data", now, body: pages.data({ ...view, sources, game }) });
	}
	if (path === "/changes") return page({ title: "Changes", tab: "/changes", now, body: pages.changes({ ...view, changes: await read.changes(env.DB) }) });
	if (path === "/switches") return page({ title: "Switches", tab: "/switches", now, body: pages.switches({ ...view, on: await read.switches(env.DB, now) }) });
	const app = view.apps.find((item) => path === `/apps/${item.uid}`);
	if (!app) return null;
	const [keys, data] = await Promise.all([read.keysOf(env.DB, app, now), use(env.DB, windowOf(params, now), app, now)]);
	return page({ title: app.name, tab: "/apps", now, body: pages.app({ ...view, app, keys, data }) });
}

export async function handle(request, env, ctx, now = Date.now()) {
	if (!(await mayEnter(env, ctx))) return message("You cannot open this page", "Sign in with an allowed email address.", 403);
	const url = new URL(request.url);
	const path = url.pathname.replace(/(.)\/+$/, "$1");

	if (request.method === "GET" || request.method === "HEAD") {
		const body = await show(env, path, now, { done: url.searchParams.get("done") }, url.searchParams);
		return body ? send(body) : message("Page not found", "There is nothing at this address.", 404);
	}
	if (request.method !== "POST") return message("Not possible", "This page only opens or saves.", 405);
	// A form on another site must not be able to change anything here.
	if (request.headers.get("origin") !== url.origin) return message("Not saved", "The form did not come from this admin.", 403);

	const [, id, action] = /^\/apps(?:\/([0-9a-f-]{36})\/([a-z-]+))?$/.exec(path) ?? [];
	const act = path === "/apps" ? actions.create : path === "/switches" ? actions.flip : path === "/limits" ? actions.shares : Object.hasOwn(actions.onApp, action ?? "") && actions.onApp[action];
	if (!act) return message("Page not found", "There is nothing at this address.", 404);
	const form = Object.fromEntries(await request.formData());
	const { apps, own, free } = await read.everything(env.DB, now);
	const app = id && apps.find((item) => item.uid === id);
	if (id && !app) return message("App not found", "It may have been removed.", 404);

	const result = await act({ env, db: env.DB, app, apps, own, free, form, now, day: dayOf(now) });
	if (result.go) return go(result.go);
	if (result.text) return new Response(result.text, { status: result.status, headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "private, no-store", "x-content-type-options": "nosniff" } });
	return send(await show(env, result.show, now, { form, ...result }), result.error ? 422 : 200);
}

export default { fetch: (request, env, ctx) => handle(request, env, ctx) };
