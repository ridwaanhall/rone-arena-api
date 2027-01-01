/** A collection is the complete result for one set of source filters, before ordering and pagination.
 * Only the collector chooses an upstream page size. A caller's size is used to slice existing rows.
 */
import { readAnswer } from "./answers.js";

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

export async function renderPage(env, stored, plan, bundled = null) {
	const answer = bundled ?? await stored.json();
	if (!complete(answer.data)) return null;
	let rows = answer.data.records;
	const { path, field, roles, lanes, direction, size, index } = plan;
	if (roles?.size || lanes?.size) {
		if (path === ROSTER) {
			// Academy rows only contain names and icons. Join the position metadata by ID.
			const positions = await readAnswer(env, plan.positions);
			if (!positions) return null;
			const { data } = await positions.json();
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
	return JSON.stringify(answer);
}
