import { LANG } from "../src/game-validation.js";

// Only metadata, except for the small roster that defines the current set of hero IDs.
// Keep the scan bounded. An incomplete listing must never look like missing data.
async function inventory(bucket, prefix) {
	const objects = new Map();
	let cursor;
	for (let page = 0; page < 4; page++) {
		const result = await bucket.list({ prefix: "v1/" + prefix, cursor, limit: 1000 });
		for (const item of result.objects) {
			if (item.size > 0) objects.set(item.key.slice(3), item.uploaded.getTime());
		}
		if (!result.truncated) return objects;
		if (!result.cursor) break;
		cursor = result.cursor;
	}
	throw new Error("Incomplete inventory");
}

async function roster(bucket) {
	const file = await bucket.get("v1/full/api/academy/heroes");
	if (!file) return [];
	const { data } = await file.json();
	const ids = new Set(data.records.map(row => row.data.hero_id));
	if (ids.size !== data.total || [...ids].some(id => !Number.isSafeInteger(id) || id < 1)) return [];
	return [...ids];
}

const locales = path => LANG.map(lang => path + (lang === "en" ? "" : "?lang=" + lang));

export async function coverage({ DB, ANSWERS }) {
	const { results } = await DB.prepare("SELECT name, paused_until FROM sources WHERE name IN ('game','patches','lore','ratings')").all();
	const pauses = Object.fromEntries(results.map(row => [row.name, row.paused_until]));
	const prefixes = ["full/api/heroes", "full/api/academy", "api/heroes", "api/academy", "bundles/heroes/", "localized/"];
	const [ids, ...sets] = await Promise.all([
		roster(ANSWERS).catch(() => []),
		...prefixes.map(prefix => inventory(ANSWERS, prefix).catch(() => null)),
	]);
	const [heroes, academy, stories, guides, bundles, localized] = sets;
	const rows = [];
	function check(name, unit, files, targets) {
		const missing = [];
		let newest = 0;
		if (files) for (const key of targets) {
			if (!files.has(key)) missing.push(key);
			else newest = Math.max(newest, files.get(key));
		}
		rows.push({ name, unit, total: targets.length, count: files && targets.length ? targets.length - missing.length : null,
			newest, missing });
	}
	check("Hero list", "languages", heroes, locales("full/api/heroes"));
	check("Positions", "languages", heroes, locales("full/api/heroes/positions"));
	check("Ranking names", "languages", heroes, locales("full/api/heroes/rank"));
	const metrics = [];
	for (const day of [1, 3, 7, 15, 30]) for (const rank of ["all", "epic", "legend", "mythic", "honor", "glory"]) {
		const filters = [day !== 1 && "days=" + day, rank !== "all" && "rank=" + rank].filter(Boolean);
		metrics.push("full/api/heroes/rank" + (filters.length ? "?" + filters.join("&") : ""));
	}
	check("Ranking statistics", "day and rank pairs", heroes, metrics);
	const wallpapers = locales("full/api/heroes/wallpapers");
	const mobile = LANG.map(lang => "full/api/heroes/wallpapers?device=mobile" + (lang === "en" ? "" : "&lang=" + lang));
	check("Wallpapers", "device and language pairs", heroes, [...wallpapers, ...mobile]);
	const shards = [...new Set(ids.map(id => Math.floor(id / 16)))];
	check("Profiles and skill combos", "language files", localized, LANG.flatMap(lang => shards.map(shard => "localized/" + lang + "/" + shard)));
	check("Stats, builds and matchups", "hero bundles", bundles, ids.map(id => "bundles/heroes/" + id));
	check("Patch history", "heroes", stories, ids.map(id => "api/heroes/" + id + "/patches"));
	for (const type of ["lore", "voice"]) {
		const keys = stories && new Map();
		if (stories) for (const [key, time] of stories) {
			const path = key.split("?")[0];
			if (path.endsWith("/" + type)) keys.set(path, Math.max(keys.get(path) ?? 0, time));
		}
		check(type === "lore" ? "Lore" : "Voice", "heroes in any language", keys, ids.map(id => "api/heroes/" + id + "/" + type));
	}
	for (const [name, paths] of [
		["Academy roster and catalog", ["heroes", "heroes/catalog"]],
		["Equipment and spells", ["equipment", "equipment/expanded", "spells"]],
		["Roles and emblems", ["roles", "emblems"]],
		["Ranks and game version", ["ranks", "meta/version"]],
	]) check(name, "localized lists", academy, paths.flatMap(path => locales("full/api/academy/" + path)));
	for (const [name, path, source] of [["Build guides", "recommended", "game"], ["Hero ratings", "heroes/ratings", "ratings"]]) {
		const matches = guides && [...guides].filter(([key]) => key.split("?")[0] === "api/academy/" + path);
		rows.push({ name, unit: "saved lists", count: matches?.length ?? null, newest: matches && Math.max(0, ...matches.map(([, time]) => time)),
			offline: source === "ratings" && matches?.length === 0 });
	}
	return { rows, pauses, heroes: ids.length, languages: LANG.length };
}
