/**
 * The admin's switches that are on, each with its `until`, as the public Worker sees them: read at most once a minute, all
 * off until the first read works. Maintenance with a time ends by itself at that time, to the second.
 */
const KEEP_MS = 60_000;
let known = { readAt: -Infinity, rows: [] };

/** The rows that are really on at `now`, as a map of name and `until`. */
export const stillOn = (rows, now) => new Map(rows.filter((row) => !row.until || row.until > now).map((row) => [row.name, row.until]));

export const forgetSwitches = () => { known = { readAt: -Infinity, rows: [] }; };

export async function switches(env, now) {
	if (now - known.readAt < KEEP_MS && now >= known.readAt) return stillOn(known.rows, now);
	// Set first: if the database is down, the last known switches stay for another minute instead of every call waiting for it.
	known = { readAt: now, rows: known.rows };
	try {
		const { results } = await env.DB.prepare("SELECT name, until FROM switches WHERE active = 1").all();
		known = { readAt: now, rows: results };
	} catch (error) {
		console.error(`switches not read: ${error.message}`);
	}
	return stillOn(known.rows, now);
}

/** Maintenance whose time has come is also switched off in the database, with a line in the admin's changes. */
export async function endMaintenance(env, now) {
	const over = "name = 'maintenance' AND active = 1 AND until <= ?";
	await env.DB.batch([
		env.DB.prepare(`INSERT INTO changes (at, text) SELECT until, 'Maintenance ended by itself at the time you set.' FROM switches WHERE ${over}`).bind(now),
		env.DB.prepare(`UPDATE switches SET active = 0, until = NULL WHERE ${over}`).bind(now),
	]);
}
