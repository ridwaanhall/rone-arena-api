/** The admin's switches that are on, each with its `until`, as the public Worker sees them: read at most once a minute, all off until the first read works. */
const KEEP_MS = 60_000;
let known = { readAt: -Infinity, on: new Map() };

export const forgetSwitches = () => { known = { readAt: -Infinity, on: new Map() }; };

export async function switches(env, now) {
	if (now - known.readAt < KEEP_MS && now >= known.readAt) return known.on;
	// Set first: if the database is down, the last known switches stay for another minute instead of every call waiting for it.
	known = { readAt: now, on: known.on };
	try {
		const { results } = await env.DB.prepare("SELECT name, until FROM switches WHERE active = 1").all();
		known = { readAt: now, on: new Map(results.map((row) => [row.name, row.until])) };
	} catch (error) {
		console.error(`switches not read: ${error.message}`);
	}
	return known.on;
}
