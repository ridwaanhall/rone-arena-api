/** A collection is the complete result for one set of source filters, before ordering and pagination.
 * Only the collector chooses an upstream page size. A caller's size is used to slice existing rows.
 */
import { fetchedAt, readAnswer } from "./answers.js";

export const FULL = "/full";
const ROLE = ["tank", "fighter", "assassin", "mage", "marksman", "support"];
const LANE = ["exp", "mid", "roam", "jungle", "gold"];
const RATES = { win_rate: "main_hero_win_rate", pick_rate: "main_hero_appearance_rate", ban_rate: "main_hero_ban_rate" };
const ASC = new Set(["/api/academy/heroes", "/api/academy/roles"]);
const SORT = {
	"/api/heroes": "hero_id",
	"/api/heroes/positions": "hero_id",
	"/api/academy/heroes": "hero_id",
	"/api/academy/roles": "emblem_id",
	"/api/academy/meta/version": "createdAt",
};
const RANK = "/api/heroes/rank";
const POSITIONS = "/api/heroes/positions";
const ROSTER = "/api/academy/heroes";

function selection(query, name, choices) {
	const values = query.getAll(name).map(value => value.trim().toLowerCase()).filter(Boolean);
	if (values.some(value => !choices.includes(value))) return null;
	return new Set(values.map(value => String(choices.indexOf(value) + 1)));
}

export function pagePlan(key) {
	const [path, search] = key.split("?");
	const rankId = /^\/api\/academy\/ranks\/(\d+)$/.exec(path)?.[1];
	if (rankId) {
		return { key: FULL + "/api/academy/ranks" + (search ? "?" + search : ""), path, size: 1, index: 1, rankId: Number(rankId) };
	}
	// Story and rating responses have no page contract. The large recommendations feed uses individual pages.
	if (/\/(lore|voice|patches)$/.test(path) || /^\/api\/academy\/(heroes\/ratings|ranks\/|recommended$)/.test(path)) return null;
	const query = new URLSearchParams(search);
	const size = query.get("size") ?? (path.endsWith("/wallpapers") ? "12" : "20");
	const index = query.get("index") ?? "1";
	if (![size, index].every(v => /^\d+$/.test(v) && Number(v) > 0)) return { invalid: true };
	query.delete("size");
	query.delete("index");
	let roles, lanes;
	if (path === POSITIONS || path === ROSTER) {
		roles = selection(query, "role", ROLE);
		lanes = selection(query, "lane", LANE);
		if (!roles || !lanes) return { invalid: true };
		query.delete("role");
		query.delete("lane");
	}
	let field = SORT[path];
	const direction = query.get(path === RANK ? "sort_order" : "order") ?? (ASC.has(path) ? "asc" : "desc");
	if (path === RANK) {
		const rate = query.get("sort_field") ?? "win_rate";
		if (!Object.hasOwn(RATES, rate)) return { invalid: true };
		field = RATES[rate];
		query.delete("sort_field");
		query.delete("sort_order");
	}
	if (field) {
		if (!["asc", "desc"].includes(direction)) return { invalid: true };
		query.delete("order");
	}
	const suffix = query.size ? "?" + query : "";
	return {
		key: FULL + path + suffix, path, size: Number(size), index: Number(index),
		roles, lanes, field, direction, positions: FULL + POSITIONS + suffix,
	};
}

export const PAGE_SIZE = 500;
export function readerPath(key, index = 1) {
	if (!key.startsWith(FULL + "/")) return key;
	return key.slice(FULL.length) + (key.includes("?") ? "&" : "?") + "size=" + PAGE_SIZE + (index > 1 ? "&index=" + index : "");
}

export const complete = data => Array.isArray(data?.records) && data.records.length === data.total;

function matches(row, roles, lanes) {
	const hero = row.data.hero?.data;
	return (!roles.size || hero?.sortid?.some(item => roles.has(String(item?.data?.sort_id)))) &&
		(!lanes.size || hero?.roadsort?.some(item => lanes.has(String(item?.data?.road_sort_id))));
}

// Ranking metrics depend on rank and days. Only main_hero varies by locale.
// Join by ID, never by position, and require a complete translation for every row.
export async function localizedRank(env, plan) {
	if (plan.path !== RANK) return null;
	const params = new URLSearchParams(plan.key.split("?")[1]);
	const lang = params.get("lang");
	if (!lang || params.size === 1) return null;
	params.delete("lang");
	const [metrics, names] = await Promise.all([
		readAnswer(env, FULL + RANK + "?" + params),
		readAnswer(env, FULL + RANK + "?lang=" + lang),
	]);
	if (!metrics || !names) return null;
	const [answer, translations] = await Promise.all([metrics.json(), names.json()]);
	if (!complete(answer.data) || !complete(translations.data)) return null;
	const heroes = new Map(translations.data.records.map(({ data }) => [data.main_heroid, data.main_hero]));
	for (const { data } of answer.data.records) {
		const hero = heroes.get(data.main_heroid);
		if (!hero?.data?.name) return null;
		data.main_hero = hero;
	}
	return { metrics, answer, names, translations };
}

// The build projection contains fewer fields than the spell and role lists.
// Require every requested field so a partial list never mixes two languages.
function project(template, localized) {
	if (!template || !localized || typeof localized !== "object") return null;
	const result = {};
	for (const [field, value] of Object.entries(template)) {
		if (!Object.hasOwn(localized, field) || localized[field] == null) return null;
		const nested = value && typeof value === "object" && !Array.isArray(value);
		result[field] = nested ? project(value, localized[field]) : localized[field];
		if (result[field] == null) return null;
	}
	return result;
}

async function localizedBuilds(env, source, answer, lang) {
	const [names, roles] = await Promise.all(["spells", "roles"].map(kind =>
		readAnswer(env, FULL + "/api/academy/" + kind + "?lang=" + lang)));
	if (!names || !roles) return null;
	const [translations, emblems] = await Promise.all([names.json(), roles.json()]);
	if (!complete(translations.data) || !complete(emblems.data)) return null;
	const spells = new Map(translations.data.records.map(({ data }) => [data.battleskillid, data]));
	const details = new Map(emblems.data.records.map(({ data }) => {
		const detail = data?.emblem_detail?.data;
		return [detail?.emblemid, detail];
	}));
	for (const { data } of answer.data.records) {
		if (!Array.isArray(data.build)) return null;
		for (const { battleskill, emblem } of data.build) {
			if (battleskill?.data?.battleskillid == null || emblem?.data?.emblemid == null) return null;
			const spell = project(battleskill?.data, spells.get(battleskill?.data?.battleskillid));
			const role = project(emblem?.data, details.get(emblem?.data?.emblemid));
			if (!spell || !role) return null;
			battleskill.data = spell;
			emblem.data = role;
		}
	}
	return { source, answer, translation: { names, translations, roles, emblems } };
}

// Reuse only the language-independent part of a hero snapshot. Text-heavy
// profiles and skill descriptions always require a record in the requested locale.
export async function heroSnapshot(env, plan, heroId) {
	const key = plan.key.slice(FULL.length);
	const params = new URLSearchParams(key.split("?")[1]);
	const lang = params.get("lang");
	const academy = plan.path.startsWith("/api/academy/");
	if (plan.path.endsWith("/wallpapers")) {
		const source = await readAnswer(env, FULL + "/api/heroes/wallpapers" + (params.size ? "?" + params : ""));
		if (source) {
			const answer = await source.json();
			if (!complete(answer.data)) return null;
			const records = answer.data.records.filter(row => row.data.heroid?.some(id => String(id) === heroId));
			answer.data = { ...answer.data, records, total: records.length };
			return { source, answer };
		}
		if (lang) return null;
	}
	if (lang && !academy && (plan.path.endsWith("/" + heroId) || plan.path.endsWith("/skill-combos"))) {
		const source = await readAnswer(env, "/localized/" + lang + "/" + Math.floor(Number(heroId) / 16));
		return source && { source, answer: (await source.json())[key] };
	}
	const source = await readAnswer(env, "/bundles/heroes/" + heroId);
	if (!source) return null;
	const answers = await source.json();
	if (answers[key]) return { source, answer: answers[key] };
	if (!lang) return null;
	params.delete("lang");
	const answer = answers[plan.path + (params.size ? "?" + params : "")];
	if (!answer || !complete(answer.data)) return null;
	const kind = plan.path.split("/").at(-1);
	if (academy && kind === "builds") return localizedBuilds(env, source, answer, lang);
	// Timeline rows use the same internal hero name and numeric metrics in every locale.
	if (academy && kind === "timeline") return { source, answer };
	if (["trends", "teammates"].includes(kind) || (academy && kind === "counters")) return { source, answer };
	if (!["relations", "lane", "stats", "counters", "compatibility"].includes(kind)) return null;
	const projection = kind === "lane" || kind === "relations";
	const names = await readAnswer(env, FULL + (projection ? POSITIONS : RANK) + "?lang=" + lang);
	if (!names) return null;
	const translations = await names.json();
	if (!complete(translations.data)) return null;
	const hero = translations.data.records.find(({ data }) => String(projection ? data.hero_id : data.main_heroid) === heroId)?.data;
	if (!hero) return null;
	for (const { data } of answer.data.records) {
		if (kind === "lane") data.hero.data.roadsort = hero.hero.data.roadsort;
		else if (kind === "relations") data.hero.data.name = hero.hero.data.name;
		else if (academy) data.main_hero.data.hero = hero.main_hero;
		else data.main_hero = hero.main_hero;
	}
	return { source, answer, translation: { names, translations } };
}

export async function renderPage(env, stored, plan, bundled = null, translation = null) {
	const answer = bundled ?? await stored.json();
	if (!complete(answer.data)) return null;
	let time = Date.parse(fetchedAt(stored));
	let variant = "";
	function include(source, payload) {
		if (source !== stored) variant += "-" + source.httpEtag.slice(1, -1);
		const collected = payload._roneFetchedAt;
		time = Math.min(time, Number.isSafeInteger(collected) && collected > 0 ? collected : Date.parse(fetchedAt(source)));
	}
	include(stored, answer);
	delete answer._roneFetchedAt;
	if (translation) include(translation.names, translation.translations);
	if (translation?.roles) include(translation.roles, translation.emblems);
	let rows = answer.data.records;
	if (plan.rankId) rows = rows.filter(({ data }) => data.rankid_start <= plan.rankId && data.rankid_end >= plan.rankId);
	const { path, field, roles, lanes, direction, size, index } = plan;
	if (roles?.size || lanes?.size) {
		if (path === ROSTER) {
			// Academy rows only contain names and icons. Join the position metadata by ID.
			const positions = await readAnswer(env, plan.positions);
			if (!positions) return null;
			const payload = await positions.json();
			include(positions, payload);
			const { data } = payload;
			if (!complete(data)) return null;
			const byId = new Map(data.records.map(row => [row.data.hero_id, row]));
			if (rows.some(row => !byId.has(row.data.hero_id))) return null;
			rows = rows.filter(row => matches(byId.get(row.data.hero_id), roles, lanes));
		} else rows = rows.filter(row => matches(row, roles, lanes));
	}
	if (field) {
		const sign = direction === "asc" ? 1 : -1;
		const value = row => field === "createdAt" ? row.createdAt : row.data[field];
		rows.sort((a, b) => sign * (value(a) - value(b)));
	}
	const start = (index - 1) * size;
	answer.data.total = rows.length;
	answer.data.records = rows.slice(start, start + size);
	return { body: JSON.stringify(answer), time, variant };
}
