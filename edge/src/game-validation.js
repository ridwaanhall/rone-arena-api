// Validate before consulting R2 or the collector. A source pause must not hide a caller error.
export const LANG = ["en", "id", "ru", "es", "pt", "tr", "ar", "de", "fr", "it", "ja", "ko", "th", "vi", "zh-CN", "zh-TW", "km"];
const TREND = ["7", "15", "30"];
const ORDER = ["asc", "desc"];
const LANE = ["exp", "mid", "roam", "jungle", "gold"];
const ENUMS = {
	lang: LANG, order: ORDER, sort_order: ORDER, device: ["desktop", "mobile"],
	days: ["1", "3", ...TREND], "past-days": TREND,
	rank: ["all", "epic", "legend", "mythic", "honor", "glory"],
	sort_field: ["pick_rate", "ban_rate", "win_rate"],
};

export function validationErrors(key) {
	const [path, search] = key.split("?");
	const params = new URLSearchParams(search);
	const errors = [];
	const subject = /^\/api\/academy\/heroes\/ratings\/([^/]+)$/.exec(path)?.[1];
	if (subject && [...subject].length !== 7) {
		const short = [...subject].length < 7;
		errors.push({
			type: short ? "string_too_short" : "string_too_long", loc: ["path", "subject"],
			msg: "String should have at " + (short ? "least" : "most") + " 7 characters", input: subject,
			ctx: short ? { min_length: 7 } : { max_length: 7 },
		});
	}
	const detail = /^\/api\/academy\/(ranks|recommended)\/([^/]+)$/.exec(path);
	if (detail && (!/^\d+$/.test(detail[2]) || Number(detail[2]) < 1 || (detail[1] === "ranks" && Number(detail[2]) > 9999))) {
		errors.push({ loc: ["path", detail[1] === "ranks" ? "rank_id" : "recommended_id"], msg: "Invalid ID." });
	}
	const laneRequired = /\/api\/academy\/heroes\/[^/]+\/(builds|win-rate\/timeline)$/.test(path);
	if (laneRequired && !params.has("lane")) errors.push({ type: "missing", loc: ["query", "lane"], msg: "Field required", input: null });
	for (const [name, input] of params) {
		const loc = ["query", name];
		if ((name === "size" || name === "index") && (!/^\d+$/.test(input) || Number(input) < 1)) {
			errors.push({ loc, msg: "Expected a positive integer.", input });
		}
		let choices = ENUMS[name];
		if (name === "lang" && /\/(lore|voice)$/.test(path)) choices = ["en", "id", "ms", "pt", "es"];
		if (name === "days" && path.endsWith("/trends")) choices = TREND;
		if (name === "lane" && laneRequired) choices = LANE;
		if (choices && !choices.includes(input)) {
			const expected = choices.slice(0, -1).map(v => "'" + v + "'").join(", ") + " or '" + choices.at(-1) + "'";
			errors.push({ type: "enum", loc, msg: "Input should be " + expected, input, ctx: { expected } });
		}
	}
	return errors;
}
