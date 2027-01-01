import { readFileSync, readdirSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

/** D1's binding over a real SQLite database, with the real migrations. */
export function fakeDb() {
	const sqlite = new DatabaseSync(":memory:");
	const folder = new URL("../migrations/", import.meta.url);
	for (const name of readdirSync(folder).sort()) sqlite.exec(readFileSync(new URL(name, folder), "utf8"));
	const db = {
		sqlite,
		queries: 0,
		broken: false,
		prepare(sql) {
			const bound = (values) => {
				const run = (method) => async () => {
					if (db.broken) throw new Error("D1 is down");
					db.queries += 1;
					return sqlite.prepare(sql)[method](...values);
				};
				return {
					bind: (...next) => bound(next),
					first: async () => (await run("get")()) ?? null,
					all: async () => ({ results: await run("all")() }),
					run: run("run"),
				};
			};
			return bound([]);
		},
		batch: async (statements) => {
			for (const statement of statements) await statement.run();
		},
	};
	return db;
}

/** R2's binding: put, get and head, in memory. */
export function fakeBucket() {
	const objects = new Map();
	const view = (key) => {
		const found = objects.get(key);
		if (!found) return null;
		const text = Buffer.from(found.body).toString();
		return { ...found, body: found.body, httpEtag: `"${text.length}-${text.slice(0, 8).replace(/\W/g, "")}"`, text: async () => text, json: async () => JSON.parse(text) };
	};
	return {
		objects,
		puts: 0,
		async put(key, body, options = {}) {
			this.puts += 1;
			objects.set(key, { body: typeof body === "string" ? Buffer.from(body) : Buffer.from(body), ...options });
		},
		get: async (key) => view(key),
		head: async (key) => view(key),
	};
}

/** The built website: a few files, answered as Cloudflare's own file server would. */
export const SITE = { "/": "<h1>home</h1>", "/docs": "<h1>docs</h1>", "/api/docs": "<h1>swagger</h1>", "/api/index.json": '{"status":"available"}', "/api/buckme.json": '{"links":[]}' };
const fakeSite = () => ({
	fetch: async (request) => {
		const { pathname } = new URL(request.url);
		return pathname in SITE ? new Response(SITE[pathname], { headers: { "content-type": pathname.endsWith(".json") ? "application/json" : "text/html" } }) : new Response(null, { status: 404 });
	},
});

/** The rate limiter's binding, for one minute that never ends. */
const fakeLimit = (limit) => {
	const counts = new Map();
	return { limit: async ({ key }) => {
		counts.set(key, (counts.get(key) ?? 0) + 1);
		return { success: counts.get(key) <= limit };
	} };
};

export function fakeEnv() {
	return { SIGN_INS: fakeLimit(5), SITE: fakeSite(), DB: fakeDb(), ANSWERS: fakeBucket(), PUBLIC_URL: "https://arena.rone.dev", READER: { fetch: (...args) => globalThis.fetch(...args) } };
}

export function fakeCtx() {
	const waiting = [];
	return { waitUntil: (promise) => waiting.push(promise), done: () => Promise.all(waiting) };
}
