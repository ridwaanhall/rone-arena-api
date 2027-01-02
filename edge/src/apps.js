/** The rules about apps, keys and the day, shared by the public Worker and the admin. */

export const DAY = 86_400_000;
/**
 * What we plan the whole account's day on. Cloudflare's free plan says 100,000, but the account served more than that on most
 * days of December 2026 (1.18 million on the 30th) without being stopped. It is not promised: go back to 100,000 if a day is
 * ever cut off. The next limits are D1's 100,000 written rows a day (about 0.5 a request) and R2's 10 million free reads a month.
 */
export const DAY_TOTAL = 150_000;
/** Kept free for the other sites on the account, which use the same day and are not seen here. */
export const OTHER_SITES = 20_000;
/** Over these totals callers without a key stop, then apps. The website's own data is never stopped by the total. */
export const NO_KEY_STOPS_AT = 135_000;
export const APPS_STOP_AT = 145_000;

/** Announced in the terms: from this day every app needs a key. The migration sets the day before it as the last. */
export const KEY_REQUIRED_FROM = "2027-02-01";

export const WEBSITE = 1;
export const NO_KEY = 2;
export const PAGES = 3;
export const REFUSED = 4;

export const dayOf = (now) => new Date(now).toISOString().slice(0, 10);
export const startOf = (day) => Date.parse(`${day}T00:00:00Z`);
export const dayAfter = (day, days = 1) => dayOf(startOf(day) + days * DAY);

/** The allowance without a "today only" change. */
export const baseLimit = (app, day) => (app.next_day && app.next_day <= day ? app.next_limit : app.daily_limit);
export const limitOn = (app, day) => (app.today_day === day ? app.today_limit : baseLimit(app, day));
export const hasEnded = (app, day) => Boolean(app.ends_on && app.ends_on < day);
/** What an app holds of the day, today or later: the most it may ever use as things are set now. */
export const reserved = (app, day) => (hasEnded(app, day) ? 0 : Math.max(limitOn(app, day), baseLimit(app, day), app.next_day > day ? app.next_limit : 0));

const hex = (bytes) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");

export async function hashKey(key) {
	return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key))));
}

export async function createKey() {
	const key = `rone_${hex(crypto.getRandomValues(new Uint8Array(20)))}`;
	return { key, hash: await hashKey(key), tail: key.slice(-4) };
}
