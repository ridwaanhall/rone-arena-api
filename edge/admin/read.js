/** Everything the admin pages read from the database. */
import { dayOf, reserved, DAY_TOTAL } from "../src/apps.js";
import { stillOn } from "../src/switches.js";

const rows = async (statement) => (await statement.all()).results;

/** Every app and own share with today's use, and what is still free to give. */
export async function everything(db, now) {
	const day = dayOf(now);
	const all = await rows(db.prepare(
		"SELECT a.*, COALESCE(u.requests, 0) AS used, COALESCE(u.refused, 0) AS refused, (SELECT MAX(last_at) FROM usage WHERE app_id = a.id) AS last_at FROM apps a LEFT JOIN usage u ON u.app_id = a.id AND u.day = ? ORDER BY a.name",
	).bind(day));
	return {
		own: Object.fromEntries(all.filter((app) => app.own).map((app) => [app.id, app])),
		apps: all.filter((app) => !app.own).sort((a, b) => b.used + b.refused - a.used - a.refused),
		free: Math.max(0, DAY_TOTAL - all.reduce((sum, app) => sum + reserved(app, day), 0)),
	};
}

export async function today(db, day, now) {
	const refusals = await rows(db.prepare("SELECT what, SUM(n) AS n FROM calls WHERE day = ? AND what LIKE '!%' GROUP BY what").bind(day));
	return { stops: Object.fromEntries(refusals.map((row) => [row.what.slice(1), row.n])), sources: await sources(db), on: await switches(db, now) };
}

export const sources = (db) => rows(db.prepare(
	"SELECT j.source AS name, COUNT(*) AS paths, SUM(j.stored_at IS NOT NULL) AS stored, MAX(j.stored_at) AS stored_at, SUM(j.fails > 0) AS failing, MAX(s.paused_until) AS paused_until FROM jobs j LEFT JOIN sources s ON s.name = j.source GROUP BY j.source",
));

export const changes = (db) => rows(db.prepare("SELECT at, text FROM changes ORDER BY id DESC LIMIT 200"));

export const keysOf = (db, app, now) => rows(db.prepare(
	"SELECT tail, created_at, ends_at, used_at, locked IS NOT NULL AS copies FROM app_keys WHERE app_id = ? AND (ends_at IS NULL OR ends_at > ?) ORDER BY ends_at IS NOT NULL, created_at DESC",
).bind(app.id, now));

export const switches = async (db, now) => stillOn(await rows(db.prepare("SELECT name, until FROM switches WHERE active = 1")), now);
