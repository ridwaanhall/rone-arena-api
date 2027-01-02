/**
 * Who may make us call the game's server, by kind of data. Each kind has two switches, both off until the admin turns them on:
 * `visitors` (a request whose saved copy is missing or old) and `schedule` (our own timer, one path a minute). Closed, an answer
 * comes only from the saved copies. Player data has the switch `game-server`, for visitors only: it is never stored.
 */
import { switches } from "./switches.js";

export const GAME_APIS = [
	{ id: "heroes", name: "Heroes", about: "/api/heroes: lists, ranking, stats, skills, counters, wallpapers" },
	{ id: "academy", name: "Academy", about: "/api/academy: builds, equipment, spells, emblems, ranks, guides" },
	{ id: "patches", name: "Patch history of a hero", about: "/api/heroes/{hero}/patches" },
	{ id: "lore", name: "Lore and voice", about: "/api/heroes/{hero}/lore and /voice" },
	{ id: "ratings", name: "Hero ratings", about: "/api/academy/heroes/ratings" },
];
export const GATES = { visitors: "visitors", schedule: "our schedule" };
export const gateName = (who, api) => `${who}-${api}`;

/** The kind of data a stored path belongs to. */
export function apiOf(key) {
	const path = key.replace(/^\/full/, "").split("?")[0];
	if (/\/(lore|voice)$/.test(path)) return "lore";
	if (path.endsWith("/patches")) return "patches";
	if (path.startsWith("/api/academy/heroes/ratings")) return "ratings";
	return path.startsWith("/api/academy/") ? "academy" : "heroes";
}

/** A test for paths: may `who` cause a call for this one now? */
export async function openFor(env, who, now) {
	const on = await switches(env, now);
	return (key) => on.has(gateName(who, apiOf(key)));
}
