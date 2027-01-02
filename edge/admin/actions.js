/** Everything the admin can change. Each answers `{ go }` (saved), `{ text }` (a copied key), or what to `show` with an `error`, a `question` or a new key. */
import { KEY_REQUIRED_FROM, NO_KEY, OTHER_SITES, PAGES, REFUSED, WEBSITE, baseLimit, createKey, dayAfter, dayOf, hasEnded, hashKey, limitOn, reserved, startOf } from "../src/apps.js";
import { GAME_APIS, GATES, gateName } from "../src/gates.js";
import { date, number, when } from "./html.js";
import { lock, unlock } from "./lock.js";
import { keysOf } from "./read.js";

const OLD_KEY_DAYS = 7;
const clean = (text, most = 200) => String(text ?? "").replace(/\s+/g, " ").trim().slice(0, most);
const amountOf = (text) => {
	const digits = String(text ?? "").replace(/[,.\s]/g, "");
	return /^[1-9]\d{0,5}$/.test(digits) ? Number(digits) : 0;
};
const log = (db, now, text) => db.prepare("INSERT INTO changes (at, text) VALUES (?, ?)").bind(now, text);
const here = (app) => `/apps/${app.uid}`;
const addKey = (db, id, made, now) => db.prepare("INSERT INTO app_keys (key_hash, app_id, tail, created_at, locked) VALUES (?, ?, ?, ?, ?)").bind(made.hash, id, made.tail, now, made.locked);
const makeKey = async (env) => {
	const made = await createKey();
	return { ...made, locked: await lock(env, made.key) };
};

/** Contact, purpose and last day, from either form. */
function facts(form, day) {
	const contact = clean(form.contact);
	const ends = clean(form.ends) || null;
	if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contact)) return { error: "Type an email address where the owner can be reached." };
	if (ends && (!/^\d{4}-\d\d-\d\d$/.test(ends) || Number.isNaN(startOf(ends)))) return { error: "Type the last day as a date." };
	if (ends && ends < day) return { error: "The last day has already passed." };
	return { contact, ends, about: clean(form.about) };
}

export async function create({ env, db, apps, free, form, now, day }) {
	const show = "/apps/new";
	const name = clean(form.name, 60);
	const limit = amountOf(form.limit);
	if (!name) return { show, error: "Type the name of the app." };
	// The four own rows share the table, so their names are taken too.
	if (await db.prepare("SELECT id FROM apps WHERE name = ?").bind(name).first()) return { show, error: "Another app has this name." };
	const { error, contact, about, ends } = facts(form, day);
	if (error) return { show, error };
	if (!limit) return { show, error: "Choose an allowance." };
	if (limit > free) return { show, error: `Only ${number(free)} a day are free to give.` };

	const made = await makeKey(env);
	const uid = crypto.randomUUID();
	const { id } = await db.prepare("INSERT INTO apps (uid, name, contact, about, daily_limit, ends_on, created_at) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id").bind(uid, name, contact, about, limit, ends, now).first();
	await db.batch([addKey(db, id, made, now), log(db, now, `${name} was added with ${number(limit)} a day${ends ? ` until ${date(startOf(ends))}` : ""}.`)]);
	return { show: `/apps/${uid}`, fresh: made.key };
}

async function newKey({ env, db, app, now, day }) {
	const show = here(app);
	const keys = await keysOf(db, app, now);
	if (keys.length > 1) return { show, error: "It already has two keys. End one first." };
	const made = await makeKey(env);
	const ends = startOf(dayAfter(day, OLD_KEY_DAYS));
	await db.batch([
		db.prepare("DELETE FROM app_keys WHERE app_id = ? AND ends_at <= ?").bind(app.id, now),
		db.prepare("UPDATE app_keys SET ends_at = ? WHERE app_id = ? AND ends_at IS NULL").bind(ends, app.id),
		addKey(db, app.id, made, now),
		log(db, now, `${app.name} got a new key${keys.length ? `. The old one stops on ${when(ends)}` : ""}.`),
	]);
	return { show, fresh: made.key };
}

/** The key itself, for the owner's clipboard. Checked against its hash, so a changed row cannot hand out another app's key. */
async function copyKey({ env, db, app, form, now }) {
	const tail = clean(form.tail, 4);
	const row = await db.prepare("SELECT key_hash, locked FROM app_keys WHERE app_id = ? AND tail = ? AND (ends_at IS NULL OR ends_at > ?)").bind(app.id, tail, now).first();
	if (!row) return { text: "That key has ended.", status: 404 };
	const key = row.locked && (await unlock(env, row.locked).catch(() => null));
	if (!key || (await hashKey(key)) !== row.key_hash) return { text: "This key cannot be copied.", status: 409 };
	await log(db, now, `${app.name}: the key ending in ${tail} was copied.`).run();
	return { text: key, status: 200 };
}

async function endKey({ db, app, form, now }) {
	const tail = clean(form.tail, 4);
	const [ended] = (await db.prepare("DELETE FROM app_keys WHERE app_id = ? AND tail = ? RETURNING tail").bind(app.id, tail).all()).results;
	if (!ended) return { show: here(app), error: "That key has already ended." };
	// The key that is left must not stop as an "old" one.
	await db.batch([
		db.prepare("UPDATE app_keys SET ends_at = NULL WHERE app_id = ? AND ends_at > ?").bind(app.id, now),
		log(db, now, `${app.name}: the key ending in ${tail} was ended.`),
	]);
	return { go: `${here(app)}?done=key` };
}

/** `start`: `now` (every day from today), `later` (every day from `form.from`), `today` (this UTC day alone) or `cancel` (drop a later change). */
async function allowance({ db, app, free, form, now, day }) {
	const show = here(app);
	const later = app.next_day > day;
	if (form.start === "cancel") {
		if (!later) return { show, error: "There is no later change to cancel." };
		await db.batch([
			db.prepare("UPDATE apps SET next_limit = NULL, next_day = NULL WHERE id = ?").bind(app.id),
			log(db, now, `${app.name}: the change to ${number(app.next_limit)} a day from ${date(startOf(app.next_day))} was cancelled.`),
		]);
		return { go: `${show}?done=cancelled` };
	}
	const limit = amountOf(form.limit);
	const start = form.start;
	if (!["today", "later", "now"].includes(start)) return { show, error: "Choose when it starts." };
	if (!limit) return { show, error: "Type a number of 1 or more." };
	// "Today" on a page that was opened before 00:00 UTC means a day that is over.
	if (start !== "later" && form.day !== day) return { show, error: "A new day has started since you opened this page. Check the dates below, then save again." };
	const from = clean(form.from);
	if (start === "later") {
		if (!/^\d{4}-\d\d-\d\d$/.test(from) || Number.isNaN(startOf(from)) || dayOf(startOf(from)) !== from) return { show, error: "Choose the day it starts." };
		if (from <= day) return { show, error: `Choose a day after today, ${date(startOf(day))}.` };
		if (app.ends_on && from > app.ends_on) return { show, error: `The app ends before that: its last day is ${date(startOf(app.ends_on))}.` };
	}
	const base = baseLimit(app, day);
	const after = {
		today: { daily_limit: base, today_limit: limit, today_day: day, next_limit: later ? app.next_limit : null, next_day: later ? app.next_day : null },
		later: { daily_limit: base, today_limit: app.today_limit, today_day: app.today_day, next_limit: limit, next_day: from },
		now: { daily_limit: limit, today_limit: null, today_day: null, next_limit: null, next_day: null },
	}[start];
	const room = free + reserved(app, day);
	if (reserved({ ...app, ...after }, day) > room) return { show, error: `Only ${number(free)} more a day are free to give.` };
	if (start !== "later" && limit <= app.used && limit < limitOn(app, day) && form.sure !== "1") return { show, question: { limit, start } };

	const words = { today: `for ${date(startOf(day))} only`, later: `a day from ${date(startOf(from || day))}`, now: `a day from ${date(startOf(day))}` }[start];
	await db.batch([
		db.prepare("UPDATE apps SET daily_limit = ?, today_limit = ?, today_day = ?, next_limit = ?, next_day = ? WHERE id = ?").bind(after.daily_limit, after.today_limit, after.today_day, after.next_limit, after.next_day, app.id),
		log(db, now, `${app.name} got ${number(limit)} ${words}.`),
	]);
	return { go: `${show}?done=${start === "later" ? "planned" : "allowance"}` };
}

const SHARES = [[NO_KEY, "Callers without a key"], [WEBSITE, "Our website's data"], [PAGES, "Pages and pictures"], [REFUSED, "Spare"]];

/** The parts of the day the service keeps for itself, all four at once. */
export async function shares({ db, own, free, form, now, day }) {
	const show = "/limits";
	const next = new Map(SHARES.map(([id]) => [id, amountOf(form[`share-${id}`])]));
	let more = 0;
	const changed = [];
	for (const [id, name] of SHARES) {
		const limit = next.get(id);
		const before = own[id];
		if (!limit) return { show, error: `${name}: type a number of 1 or more.` };
		if (limit === before.daily_limit) continue;
		if (id === REFUSED && limit < OTHER_SITES) return { show, error: `${name}: at least ${number(OTHER_SITES)}, or our other sites could stop.` };
		if ((id === NO_KEY || id === WEBSITE) && limit < before.used) return { show, error: `${name}: ${number(before.used)} are already used today. Choose at least that, or wait for the new day at 00:00 UTC.` };
		more += reserved({ ...before, daily_limit: limit, today_day: null, today_limit: null }, day) - reserved(before, day);
		changed.push([id, name, limit, before.daily_limit]);
	}
	if (more > free) return { show, error: `That is ${number(more - free)} more than the day has. Lower another number first.` };
	if (changed.length) {
		await db.batch(changed.flatMap(([id, name, limit, before]) => [
			db.prepare("UPDATE apps SET daily_limit = ?, today_day = NULL, today_limit = NULL WHERE id = ? AND own = 1").bind(limit, id),
			log(db, now, `${name} went from ${number(before)} to ${number(limit)} a day.` +
				(own[id].today_day === day ? " This replaces today's temporary limit." : "")),
		]));
	}
	return { go: "/limits?done=allowance" };
}

async function pause({ db, app, form, now }) {
	const reason = clean(form.reason);
	await db.batch([
		db.prepare("UPDATE apps SET paused_at = ?, pause_reason = ? WHERE id = ?").bind(now, reason, app.id),
		log(db, now, `${app.name} was paused${reason ? `: "${reason}"` : "."}`),
	]);
	return { go: `${here(app)}?done=paused` };
}

async function resume({ db, app, now }) {
	await db.batch([db.prepare("UPDATE apps SET paused_at = NULL, pause_reason = '' WHERE id = ?").bind(app.id), log(db, now, `${app.name} was resumed.`)]);
	return { go: `${here(app)}?done=resumed` };
}

async function edit({ db, app, free, form, now, day }) {
	const { error, contact, about, ends } = facts(form, day);
	if (error) return { show: here(app), error };
	// An app past its last day holds nothing, so giving it a new one takes its allowance again.
	if (reserved({ ...app, ends_on: ends }, day) - reserved(app, day) > free) return { show: here(app), error: "There is not enough left to give for its allowance." };
	await db.batch([
		db.prepare("UPDATE apps SET contact = ?, about = ?, ends_on = ? WHERE id = ?").bind(contact, about, ends, app.id),
		log(db, now, `${app.name}: contact, purpose or last day was changed.`),
	]);
	return { go: `${here(app)}?done=edited` };
}

async function remove({ db, app, form, now, day }) {
	if (clean(form.typed, 60) !== app.name) return { show: here(app), ask: "remove", error: `Type the name exactly: ${app.name}` };
	await db.batch([
		...["app_keys", "usage", "calls"].map((table) => db.prepare(`DELETE FROM ${table} WHERE app_id = ?`).bind(app.id)),
		db.prepare("DELETE FROM apps WHERE id = ? AND own = 0").bind(app.id),
		log(db, now, `${app.name} was removed. Its allowance was ${number(baseLimit(app, day))} a day.`),
	]);
	return { go: "/apps?done=removed" };
}

export const onApp = { key: newKey, "copy-key": copyKey, "end-key": endKey, allowance, pause, resume, edit, remove };

const GAME_SWITCHES = Object.fromEntries(GAME_APIS.flatMap(({ id, name }) => Object.entries(GATES).map(([who, label]) => [gateName(who, id), `Calls to the game's server by ${label} for "${name}"`])));
/** The switches, in the words the log uses. `no-key` is not a stored switch but the last day of the callers without a key. */
const SWITCHES = { maintenance: "Maintenance", "high-traffic": "High traffic", "game-server": "Player data", "no-key": "Callers without a key", ...GAME_SWITCHES };
// Closes every way to the game's server at once.
const ALL_GAME = ["game-server", ...Object.keys(GAME_SWITCHES)];

export async function flip({ db, own, free, form, now, day }) {
	if (form.name === "game-all") {
		await db.batch([
			db.prepare("UPDATE switches SET active = 0 WHERE name IN (SELECT value FROM json_each(?))").bind(JSON.stringify(ALL_GAME)),
			log(db, now, "All calls to the game's server were switched off."),
		]);
		return { go: "/switches?done=switched" };
	}
	const name = Object.hasOwn(SWITCHES, form.name) && form.name;
	const active = form.active === "1";
	if (!name) return { show: "/switches", error: "There is no such switch." };
	let until = null;
	if (name === "maintenance" && active && form.until) {
		// The browser sends the time without a zone; the admin works in UTC.
		until = /^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(form.until) ? Date.parse(`${form.until}:00Z`) : NaN;
		if (!(until > now)) return { show: "/switches", error: "Choose a time that is still to come, or leave it empty." };
	}
	const noKey = own[NO_KEY];
	if (name === "no-key" && active && hasEnded(noKey, day) && noKey.daily_limit > free) return { show: "/switches", error: `They need ${number(noKey.daily_limit)} requests a day, and only ${number(free)} are free.` };
	// Turned on again, they stop at the announced day, or keep going when that day has passed.
	const last = active ? (day < KEY_REQUIRED_FROM ? dayAfter(KEY_REQUIRED_FROM, -1) : null) : dayAfter(day, -1);
	await db.batch([
		name === "no-key"
			? db.prepare("UPDATE apps SET ends_on = ? WHERE id = ?").bind(last, NO_KEY)
			: db.prepare("INSERT INTO switches (name, active, until) VALUES (?1, ?2, ?3) ON CONFLICT (name) DO UPDATE SET active = ?2, until = ?3").bind(name, active ? 1 : 0, until),
		log(db, now, `${SWITCHES[name]} was switched ${active ? "on" : "off"}${until ? `, until ${when(until)}` : ""}.`),
	]);
	return { go: "/switches?done=switched" };
}
