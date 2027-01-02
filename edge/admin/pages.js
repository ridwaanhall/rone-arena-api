/** The admin's pages, as in the design the owner approved. */
import { APPS_STOP_AT, DAY, DAY_TOTAL, NO_KEY, NO_KEY_STOPS_AT, OTHER_SITES, PAGES, REFUSED, WEBSITE, baseLimit, dayAfter, hasEnded, limitOn, reserved, startOf } from "../src/apps.js";
import { GAME_APIS, gateName } from "../src/gates.js";
import { asked, chart } from "./analytics.js";
import { ago, clock, date, dayName, html, length, number, plural, starting, when } from "./html.js";

const LEAGUES = { id: "Indonesia", ph: "Philippines", my: "Malaysia", kh: "Cambodia" };
const NOTICES = {
	key: "The key has ended. It stops within a minute.",
	allowance: "Saved. It works within a minute.",
	planned: "Saved. It starts by itself at 00:00 UTC on that day.",
	cancelled: "The later change is cancelled.",
	paused: "Paused. Its calls stop within a minute.",
	resumed: "Resumed. Its keys work again within a minute.",
	edited: "Saved.",
	switched: "Saved. It works within a minute.",
	removed: "The app is removed. Its keys stop within a minute.",
};

const notice = ({ done, error }) => (error ? html`<p class="note bad" role="alert">${error}</p>` : NOTICES[done] ? html`<p class="note" role="status">${NOTICES[done]}</p>` : "");

/** When `used` of `limit` runs out if the day goes on like this, or `null` when it lasts. Too early in the day to say: `null`. */
function runsOut(used, limit, now, day) {
	const start = startOf(day);
	const passed = now - start;
	if (!used || passed < 30 * 60_000 || used < limit / 10) return null;
	const at = start + (passed * limit) / used;
	return at < start + DAY ? at : null;
}

const pace = (used, limit, now, day) => {
	if (used >= limit) return html`<span class="bad">Used up</span>`;
	const out = runsOut(used, limit, now, day);
	return out ? html`<span class="warn">Runs out near ${clock(out)}</span>` : "Lasts the day";
};

/** How an app is doing: a word, its colour, and a sentence. */
function look(app, now, day) {
	const limit = limitOn(app, day);
	if (app.paused_at) return { word: "Paused", kind: "bad", text: `Paused by you on ${when(app.paused_at)}` };
	if (hasEnded(app, day)) return { word: "Ended", kind: "bad", text: `Its last day was ${date(startOf(app.ends_on))}` };
	if (app.used >= limit) return { word: "Used up today", kind: "bad", text: `Open again at ${clock(startOf(day) + DAY)}` };
	const out = runsOut(app.used, limit, now, day);
	if (out) return { word: "Runs out soon", kind: "warn", text: `Runs out near ${clock(out)}, ${length(startOf(day) + DAY - out)} early` };
	return app.used ? { word: "Working", kind: "ok", text: "Lasts the day" } : { word: app.last_at ? "No calls today" : "Not used yet", kind: "idle", text: app.last_at ? "Quiet since 00:00 UTC" : "Waiting for its first call" };
}

export function today({ own, apps, free, stops, sources, on, now, day }) {
	const everyone = [...Object.values(own), ...apps];
	const refused = everyone.reduce((sum, app) => sum + app.refused, 0);
	const answered = everyone.reduce((sum, app) => sum + app.used, 0);
	const used = answered + refused;
	const appsUsed = apps.reduce((sum, app) => sum + app.used, 0);
	const appsLimit = apps.reduce((sum, app) => sum + reserved(app, day), 0);
	const passed = now - startOf(day);
	const end = passed > 30 * 60_000 ? Math.round((used * DAY) / passed / 1000) * 1000 : null;
	const looks = apps.map((app) => [app, look(app, now, day)]);
	const soon = looks.filter(([, state]) => state.kind === "warn").length;
	const noKey = own[NO_KEY];
	const noKeyLimit = reserved(noKey, day);

	const parts = [
		{ short: "Website", name: "Our website's data", limit: own[WEBSITE].daily_limit, used: own[WEBSITE].used },
		{ short: "Pages", name: "Pages and pictures", text: "No key needed, never refused", limit: own[PAGES].daily_limit, used: own[PAGES].used },
		noKeyLimit && { short: "No key", name: "Callers without a key", text: noKey.ends_on ? `Shared by all. A key is required from ${date(startOf(dayAfter(noKey.ends_on)))}` : "Shared by all", limit: noKeyLimit, used: noKey.used },
		{ short: "Apps", name: "Apps with a key", text: plural(apps.length, "app"), limit: appsLimit, used: appsUsed, pace: soon ? html`<span class="warn">${plural(soon, "app")} ${soon === 1 ? "runs" : "run"} out soon</span>` : "Lasts the day" },
		{ short: "Spare", name: "Spare", text: "20,000 for our other sites, the rest for refused calls. Cloudflare counts both", limit: own[REFUSED].daily_limit, used: refused },
		{ short: "Free", name: "Free to give to apps", limit: free, used: 0, pace: " " },
	].filter(Boolean);

	const alerts = [
		on.has("maintenance") && { title: "Maintenance is on", text: `Every API call is refused, and the home page says so. ${on.get("maintenance") ? `It opens again by itself on ${when(on.get("maintenance"))}.` : "It has no end time, so it stays until you switch it off."}`, link: "/switches" },
		on.has("high-traffic") && { title: "High traffic is on", text: "Callers without a key are refused.", link: "/switches" },
		...looks.flatMap(([app, state]) => {
			const link = `/apps/${app.uid}`;
			if (state.kind === "warn") return [{ title: `${app.name} ${state.text[0].toLowerCase()}${state.text.slice(1)}`, text: `It used ${number(app.used)} of ${number(limitOn(app, day))}.`, link, action: "Give more today" }];
			if (app.paused_at && app.refused) return [{ title: `${app.name} is paused but keeps calling`, text: `${plural(app.refused, "refused call")} today, and each one uses the spare part.`, link }];
			if (state.word === "Used up today") return [{ title: `${app.name} used up its ${number(limitOn(app, day))}`, text: `${plural(app.refused, "call")} refused today.`, link, action: "Give more today" }];
			if (state.word === "Ended") return [{ title: `${app.name} has ended`, text: state.text + ". Remove it, or give it a new last day.", link }];
			if (app.ends_on && startOf(app.ends_on) - now < 3 * DAY) return [{ title: `${app.name} ends soon`, text: `Its last day is ${date(startOf(app.ends_on))}.`, link }];
			return [];
		}),
		...sources.filter((source) => source.paused_until > now).map((source) => ({ title: `The site of ${LEAGUES[source.name] ?? source.name} refused us`, text: `Visitors get the last good copy. It tries again on ${when(source.paused_until)}.`, link: "/data" })),
		refused > own[REFUSED].daily_limit && { title: "Refused calls use more than the spare part", text: "A firewall rule on Cloudflare can stop them before they count.", link: "/apps" },
		end > DAY_TOTAL && { title: "The day may end early for everyone", text: `At this pace it reaches ${number(end)} of ${number(DAY_TOTAL)}.`, link: "/apps" },
	].filter(Boolean);

	const known = ["SERVICE_BUSY", "INVALID_API_KEY", "API_KEY_REQUIRED", "APP_PAUSED", "DAILY_LIMIT_REACHED"];
	const other = Object.entries(stops).reduce((sum, [code, n]) => sum + (known.includes(code) ? 0 : n), 0);
	const opens = clock(startOf(day) + DAY);
	const gate = [
		["1. Too fast?", "25 calls in 10 seconds from one address, then a 10 second block", "429", `Sent by Cloudflare, uses none of the ${number(DAY_TOTAL)}`, "Not counted here"],
		["2. Is there room today?", `At ${number(NO_KEY_STOPS_AT)} callers without a key stop. At ${number(APPS_STOP_AT)} apps stop. The website stays open`, "503 SERVICE_BUSY", `Open again at ${opens}`, stops.SERVICE_BUSY],
		["3. Is the key real?", "Wrong or ended keys, and calls without one once a key is required", "401 INVALID_API_KEY", "Until the app sends a good key", (stops.INVALID_API_KEY ?? 0) + (stops.API_KEY_REQUIRED ?? 0)],
		["4. Is the app on?", "Apps you paused", "403 APP_PAUSED", "Until you resume it, with your reason", stops.APP_PAUSED],
		["5. Any allowance left?", "Each app has its own, so one app cannot use up another's", "429 DAILY_LIMIT_REACHED", `Open again at ${opens}`, stops.DAILY_LIMIT_REACHED],
		["Nothing to send", "Player and hero data that is turned off, and wrong addresses. Stopped before the checks", "503 or 404", "", other],
	];

	return html`<section class="top"><h1>${number(Math.max(0, DAY_TOTAL - used))} requests left until ${opens}</h1>
<p class="lead">${number(used)} of ${number(DAY_TOTAL)} are used.${end ? ` At this pace the day ends near ${number(end)}${end > DAY_TOTAL ? ", over the limit" : ""}.` : ""}</p>
<div class="pools" role="img" aria-label="The ${number(DAY_TOTAL)} daily requests, split by who they are kept for, with the used part filled in">${parts.filter((part) => part.limit).map((part) => html`<div style="width:${part.limit / 1000}%">${part.limit >= 5000 && html`<b>${part.short}</b>`}<i><i style="width:${Math.min(100, (part.used / part.limit) * 100)}%"></i></i></div>`)}</div>
<div class="wide"><table><thead><tr><th scope="col" style="width:40%">Kept for</th><th scope="col">Allowance</th><th scope="col">Used</th><th scope="col">At this pace</th></tr></thead><tbody>
${parts.map((part) => html`<tr><th scope="row"><b>${part.name}</b>${part.text && html`<div class="m">${part.text}</div>`}</th><td>${number(part.limit)}</td><td>${number(part.used)}</td><td>${part.pace ?? pace(part.used, part.limit, now, day)}</td></tr>`)}
</tbody></table></div><p class="m">Counts can be a few percent off, and calls to our other sites are not in them. The day follows Cloudflare's own limit, which starts again at 00:00 UTC.</p><div class="buttons"><a class="b" href="/analytics">See analytics</a><a class="b" href="/limits">Change these parts</a></div></section>
<section class="s"><h2>Needs you</h2><div>${alerts.length ? alerts.map((item) => html`<div class="row"><div><b>${item.title}</b><div>${item.text}</div></div><a class="b" href="${item.link}">${item.action ?? "Open"}</a></div>`) : "Nothing right now."}</div></section>
<section class="s"><div><h2>The gate today</h2><p class="m">Every call passes these checks in this order. The first one that fails gives the answer.</p></div><div class="wide"><table>
<thead><tr><th scope="col" style="width:46%">Check</th><th scope="col">The app gets</th><th scope="col">Calls</th></tr></thead><tbody>
${gate.map(([name, text, code, then, n]) => html`<tr><th scope="row"><b>${name}</b><div class="m">${text}</div></th><td><span class="c">${code}</span><div class="m">${then}</div></td><td>${typeof n === "string" ? n : `${number(n ?? 0)} stopped`}</td></tr>`)}
<tr><th scope="row"><b>Answered</b><div class="m">Pages and pictures too</div></th><td><span class="c">200</span> or <span class="c">304</span></td><td><b>${number(answered)}</b></td></tr></tbody></table></div></section>`;
}

export function apps({ apps: list, free, now, day, ...extra }) {
	return html`${notice(extra)}<div class="top"><div class="line"><h1>${plural(list.length, "app")} with a key</h1><a class="b mark" href="/apps/new">Add an app</a></div><p>${number(free)} requests a day are still free to give.</p>
${list.length ? html`<table><thead><tr><th scope="col" style="width:38%">App</th><th scope="col">Today</th><th scope="col"><br></th></tr></thead><tbody>${list.map((app) => {
	const state = look(app, now, day);
	const limit = limitOn(app, day);
	return html`<tr><th scope="row"><b>${app.name}</b><div class="${state.kind}">${state.word}</div><div class="m">Last call ${ago(app.last_at, now)}</div></th>
<td><b>${number(app.used)}</b> of ${number(limit)}<div class="use"><i class="${state.kind}" style="width:${Math.min(100, (app.used / limit) * 100)}%"></i></div><div class="m">${state.text}${app.refused ? `, ${number(app.refused)} refused` : ""}</div></td>
<td style="text-align:right"><a class="b" href="/apps/${app.uid}" aria-label="Open ${app.name}">Open</a></td></tr>`;
})}</tbody></table>` : html`<p>No app has a key yet. Add the first one.</p>`}</div>`;
}

const field = (id, label, value, { type = "text", help = "" } = {}) => html`<div><label for="${id}">${label}</label><input id="${id}" name="${id}" type="${type}" value="${value}" autocomplete="off">${help && html`<p class="m">${help}</p>`}</div>`;

export function newApp({ free, form = {}, error }) {
	const sizes = [[1000, "Start here. Enough for most apps"], [5000, "A busy app that caches"], [10000, "Only when it really needs it"]];
	return html`<form class="top" style="max-width:760px;gap:24px" method="post" action="/apps"><h1>Add an app</h1>${notice({ error })}
<div class="fields">${field("name", "App name", form.name)}${field("contact", "Contact email", form.contact, { type: "email", help: "To warn them before a limit or key ends" })}${field("about", "What it does, or its link", form.about)}${field("ends", "Last day (optional)", form.ends, { type: "date", help: "For an event or a trial" })}</div>
<fieldset class="pick sizes" aria-label="Allowance">${sizes.map(([n, text]) => html`<label><input type="radio" name="limit" value="${n}"${String(n) === (form.limit ?? "1000") ? html` checked` : ""}><span class="b"><big>${number(n)} a day</big><small>${text}</small></span></label>`)}</fieldset>
<p>${number(free)} a day are free to give.</p><div class="buttons"><button class="b mark">Create app and key</button><a class="b" href="/apps">Cancel</a></div></form>`;
}

/** What the app may use, day by day as it is set now: dates, not "today" alone, so it reads the same tomorrow. */
function schedule(item, day, now, here) {
	const base = baseLimit(item, day);
	const only = item.today_day === day;
	const change = item.next_day > day;
	const tomorrow = dayAfter(day);
	const steps = [{ from: day, limit: limitOn(item, day), text: only ? `Today only. Ends at 00:00 UTC, in ${length(startOf(tomorrow) - now)}` : "" }];
	if (only && !(change && item.next_day === tomorrow)) steps.push({ from: tomorrow, limit: base, text: "Back to the usual number" });
	if (change) steps.push({ from: item.next_day, limit: item.next_limit, text: "The later change", cancel: true });
	const name = (step, i) => {
		if (i === 0) return only || steps[1]?.from === tomorrow ? `Today, ${dayName(startOf(day))}` : steps[1] ? `Today to ${dayName(startOf(dayAfter(steps[1].from, -1)))}` : `Every day, today (${dayName(startOf(day))}) included`;
		const start = `${step.from === tomorrow ? "Tomorrow, " : ""}${dayName(startOf(step.from))}`;
		return steps[i + 1] ? `${start} to ${dayName(startOf(dayAfter(steps[i + 1].from, -1)))}` : `From ${step.from === tomorrow ? "tomorrow, " : ""}${dayName(startOf(step.from))}`;
	};
	return html`<div>${steps.map((step, i) => html`<div class="row"><div><b>${name(step, i)}</b>${step.text && html`<div class="m">${step.text}</div>`}</div><b>${number(step.limit)} a day</b>${step.cancel && html`<form method="post" action="${here}/allowance"><input type="hidden" name="start" value="cancel"><button class="b">Cancel this change</button></form>`}</div>`)}
${item.ends_on && html`<div class="row"><div><b>${hasEnded(item, day) ? "Ended" : "Last day"}: ${dayName(startOf(item.ends_on))}</b><div class="m">After it, the app is refused</div></div></div>`}</div>`;
}

/** An "are you sure" box. Its safe button is first and has the focus. */
const box = (id, title, lines, action, yes, no, inside = "") => html`<dialog id="${id}" aria-labelledby="${id}-title"><form method="post" action="${action}"><h2 id="${id}-title">${title}</h2>${lines.map((line) => html`<p>${line}</p>`)}${inside}<div class="buttons"><button class="b" type="button" data-stay>${no}</button><button class="b stop">${yes}</button></div></form></dialog>`;

export function app({ app: item, keys, data, free, now, day, fresh, question, ask, error, form = {}, done }) {
	const state = look(item, now, day);
	const limit = limitOn(item, day);
	const left = Math.max(0, limit - item.used);
	const here = `/apps/${item.uid}`;
	const next = startOf(day) + DAY;
	const start = form.start ?? "now";
	const later = item.next_day > day;
	const base = baseLimit(item, day);
	const tomorrow = dayAfter(day);
	const usual = number(baseLimit(item, tomorrow));
	const mail = fresh && `Hello, this is the API key for ${item.name}:\n\n${fresh}\n\nSend it in the X-API-Key header. You have ${number(limit)} requests a day, and the day starts again at 00:00 UTC. Use one key per app and keep it out of public code.${item.ends_on ? ` The key works until ${item.ends_on}.` : ""}`;
	const keyText = (key) => [key.ends_at ? `Old key. Stops on ${when(key.ends_at)}` : `Made ${date(key.created_at)}`, key.used_at ? `last used ${ago(key.used_at, now)}` : "not used yet"].join(", ");

	const body = html`${notice({ done, error: ask ? "" : error })}
<section class="top"><div class="line"><h1>${item.name}</h1><a class="b" href="/apps">All apps</a></div><p class="lead"><b class="${state.kind}">${state.word}.</b> ${state.text}.</p>
<div class="facts">${[["Used today", number(item.used)], ["Left today", number(left)], ["Today's allowance", number(limit)], ["Refused today", number(item.refused)], ["Last call", ago(item.last_at, now)]].map(([name, value]) => html`<div><b>${value}</b>${name}</div>`)}</div></section>
<section class="s"><div><h2>Use</h2><p class="m">All times are UTC</p></div>${chart(data, here)}</section>
<section class="s"><h2>What it asks for</h2>${asked(data)}</section>
<section class="s" id="limit"><div><h2>Daily allowance</h2><p class="m">How many requests this app may make in one day. A day is 00:00 to 24:00 UTC.</p></div><div class="top">${schedule(item, day, now, here)}
<form method="post" action="${here}/allowance" class="top"><input type="hidden" name="day" value="${day}"><h3>Change it</h3><div style="max-width:180px"><label for="limit-n">New number</label><input id="limit-n" name="limit" inputmode="numeric" autocomplete="off" value="${form.limit ?? number(base)}"></div><p class="m">You can add up to ${number(free)}.</p>
<fieldset class="when"><legend>When</legend>${[
	["now", "Every day, from today", `Starts within a minute, ${dayName(startOf(day))}, and stays until you change it.${later || item.today_day === day ? " It replaces everything planned above." : ""}`],
	["later", "Every day, from a later day", `Starts at 00:00 UTC on the day you choose. Until then nothing changes.${later ? " It replaces the later change above." : ""}`],
	["today", "Today only", `Only ${dayName(startOf(day))}. At 00:00 UTC on ${dayName(startOf(tomorrow))} it goes back to ${usual} by itself.`],
].map(([value, text, help]) => html`<label><input type="radio" name="start" value="${value}"${value === start ? html` checked` : ""}><span>${text}<small>${help}</small></span></label>${value === "later" && html`<div class="from"><label for="from">First day (UTC)</label><input id="from" name="from" type="date" min="${tomorrow}" value="${form.from || tomorrow}"></div>`}`)}</fieldset><div><button class="b mark">Save</button></div></form></div></section>
<section class="s"><div><h2>Keys</h2><p class="m">Two at most, so the app can change keys without going offline</p></div><div>
${keys.map((key) => html`<div class="row"><div><div class="c"><b>rone_…${key.tail}</b></div><div class="m">${keyText(key)}</div></div><div class="buttons">${key.copies ? html`<button class="b" type="button" data-key="${key.tail}" data-from="${here}/copy-key" aria-live="polite">Copy key</button>` : html`<span class="m">Made before keys were kept, so it cannot be copied</span>`}<button class="b loss" type="button" data-open="end-${key.tail}">End key</button></div></div>`)}${!keys.length && html`<p>It has no key, so it cannot call.</p>`}
${fresh && html`<div style="margin-top:14px"><code class="c key" id="fresh">${fresh}</code><p hidden id="mail">${mail}</p><div class="buttons" style="margin-top:10px"><button class="b mark" type="button" data-copy="fresh">Copy key</button><button class="b" type="button" data-copy="mail">Copy message for the owner</button><span>You can copy the key again later, above.</span></div></div>`}
${keys.length < 2 && !fresh && html`<form method="post" action="${here}/key" style="margin-top:12px"><button class="b">Make a new key</button>${keys.length ? html` <span class="m">The old one keeps working for 7 days.</span>` : ""}</form>`}</div></section>
<section class="s"><h2>What the app sees</h2><div><p>Every answer tells the app how much is left and when the day starts again.</p><pre class="c">X-RateLimit-Limit: ${limit}
X-RateLimit-Remaining: ${left}
X-RateLimit-Reset: ${dayAfter(day)}T00:00:00Z</pre></div></section>
<section class="s"><h2>About the app</h2><div><div class="fields">${[["What it is", item.about || "Not filled in"], ["Contact", item.contact], ["Added", date(item.created_at)], ["Last day", item.ends_on ? date(startOf(item.ends_on)) : "No end date"]].map(([name, value]) => html`<div style="overflow-wrap:anywhere"><div class="m">${name}</div>${value}</div>`)}</div>
<details style="margin-top:12px"${form.contact !== undefined ? html` open` : ""}><summary>Change these</summary><form method="post" action="${here}/edit" class="top"><div class="fields">${field("contact", "Contact email", form.contact ?? item.contact, { type: "email" })}${field("about", "What it does, or its link", form.about ?? item.about)}${field("ends", "Last day (optional)", form.ends ?? item.ends_on, { type: "date" })}</div><div><button class="b mark">Save</button></div></form></details></div></section>
<section class="s"><h2>${item.paused_at ? "Resume" : "Pause"} the app</h2>${item.paused_at
	? html`<form class="line" method="post" action="${here}/resume"><p>${item.pause_reason && html`The app is told: "${item.pause_reason}". `}Its keys work again within a minute. The allowance stays the same.</p><button class="b mark">Resume</button></form>`
	: html`<div class="line"><p>Its calls stop within a minute. Keys and history stay, and other apps are not affected.</p><button class="b loss" type="button" data-open="pause">Pause</button></div>`}</section>
<section class="s"><h2>Remove the app</h2><div class="line"><p>Ends its keys for good and deletes its history. To stop it for a while, pause it instead.</p><button class="b loss" type="button" data-open="remove">Remove app</button></div></section>
${keys.map((key) => {
	const [other] = keys.filter((one) => one !== key);
	return box(`end-${key.tail}`, "End this key?", [`The key ending in ${key.tail} stops within a minute, for good. Calls with it get 401 INVALID_API_KEY.`, other ? `${item.name} still has its other key, ending in ${other.tail} (${keyText(other)}).${other.ends_at ? " That key then stays, without an end." : ""}` : `This is the only key of ${item.name}, so the app goes offline until you make a new one.`], `${here}/end-key`, "End key", "Keep key", html`<input type="hidden" name="tail" value="${key.tail}">`);
})}
${!item.paused_at && box("pause", `Pause ${item.name}?`, ["Its calls stop within a minute and get 403 APP_PAUSED.", "You can resume it at any time. Keys, allowance and history stay."], `${here}/pause`, "Pause app", "Keep it on", html`<div><label for="reason">Reason, shown to the app (optional)</label><input id="reason" name="reason" autocomplete="off" maxlength="200"></div>`)}
${question && box("lower", `Stop ${item.name} for today?`, [`It already used ${number(item.used)} today, at or over the new allowance of ${number(question.limit)}.`, `Its calls are refused from now until ${clock(next)}. To avoid that, choose "Every day, from a later day".`], `${here}/allowance`, "Lower and stop", "Go back", html`<input type="hidden" name="limit" value="${question.limit}"><input type="hidden" name="start" value="${question.start}"><input type="hidden" name="day" value="${day}"><input type="hidden" name="sure" value="1">`)}
${box("remove", `Remove ${item.name}?`, ["Its keys stop within a minute, and its history is deleted. This cannot be undone.", `${number(reserved(item, day))} requests a day become free to give. "Changes" keeps a line that it was removed.`], `${here}/remove`, "Remove for good", "Keep app", html`<div><label for="typed">Type ${item.name} to confirm</label><input id="typed" name="typed" autocomplete="off"${ask === "remove" ? html` aria-invalid="true" aria-describedby="typed-error"` : ""}>${ask === "remove" && html`<p class="bad" role="alert" id="typed-error">${error}</p>`}</div>`)}`;
	return starting(body, { ask: ask ?? (question && "lower"), path: here });
}

function gameRow({ name, count, total, unit, newest, missing, offline }) {
	const status = count === null ? "Unknown" : offline ? "Unavailable" : !count ? "No copy" : !total ? "Saved" : count === total ? "Complete" : "Partial";
	const heroIds = missing?.map(key => /^(?:api|bundles)\/heroes\/(\d+)/.exec(key)?.[1]);
	const gaps = heroIds?.every(Boolean) ? "Hero IDs · " + heroIds.join(", ") :
		missing?.map(key => key.replace(/^(full\/)?api\//, "").replace(/^localized\//, "").replace(/\?lang=/, " · ")).join(", ");
	return html`<tr><th scope="row"><b>${name}</b><div class="m">${unit}</div></th>
<td><span class="${count === null ? "idle" : missing?.length || !count ? "warn" : "ok"}">${status}</span>
${count !== null && html`<div>${number(count)}${total ? " of " + number(total) : ""}</div>`}
${missing?.length ? html`<details><summary>${number(missing.length)} missing</summary><div class="c">${gaps}</div></details>` : ""}</td>
<td>${newest ? html`<time datetime="${new Date(newest).toISOString()}">${when(newest)}</time>` : "—"}
${count === null ? html`<div class="m">Could not verify storage or roster</div>` : offline ? html`<div class="m">Publisher offline · 503</div>` : ""}
</td></tr>`;
}

export function data({ sources, game, now }) {
	const needsWork = row => !row.count || row.missing?.length;
	const incomplete = game.rows.filter(needsWork);
	const saved = game.rows.filter(row => !needsWork(row));
	const labels = { game: "Hero and Academy lists, stats and guides", patches: "Patch history", lore: "Lore and voice", ratings: "Hero ratings" };
	return html`<div class="top"><h1>Stored data</h1><p>Saved copies stay available while refreshes are paused. Whether anything may call the game's server is set under Switches.</p>
<h2>Heroes and Academy</h2>
<p>${game.heroes ? number(game.heroes) + " heroes" : "Roster unavailable"} · ${plural(game.languages, "language")} · ${number(incomplete.length)} incomplete or unverified</p>
${Object.entries(game.pauses).filter(([, until]) => until > now).map(([key, until]) => html`<div class="warn">${labels[key]} · Refresh paused until ${when(until)}</div>`)}
<p class="m">Complete means every file in that group is stored. A file can answer many queries. The newest save is when a file was written to storage. Check X-Rone-Fetched-At on a response for its collection time.</p>
<table class="coverage"><thead><tr><th scope="col">Data</th><th scope="col">Coverage</th><th scope="col">Newest save</th></tr></thead><tbody>
${[...incomplete, ...saved].map(gameRow)}</tbody></table>
<p class="m">News is not collected by this Worker. Live player lookups are never stored here.</p></div>
<section class="top"><h2>League data</h2>
<table><thead><tr><th scope="col" style="width:32%">Source</th><th scope="col">Stored</th><th scope="col">Now</th></tr></thead><tbody>
${sources.map((source) => html`<tr><th scope="row"><b>${LEAGUES[source.name] ?? source.name}</b></th><td>${number(source.stored)} of ${number(source.paths)}<div class="m">Newest: ${ago(source.stored_at, now)}</div></td><td>${source.paused_until > now
	? html`<span class="warn">Refused us</span><div class="m">Tries again on ${when(source.paused_until)}</div>`
	: source.failing ? html`<span class="warn">${number(source.failing)} could not be read</span><div class="m">Tries again by itself</div>`
	: source.stored < source.paths ? html`<span class="ok">Filling</span><div class="m">${number(source.paths - source.stored)} to go</div>` : html`<span class="ok">Working</span>`}</td></tr>`)}
</tbody></table></section>`;
}

export const changes = ({ changes: list }) => html`<div class="top"><h1>Changes</h1><div>${list.length ? list.map((item) => html`<div class="row" style="justify-content:flex-start"><span class="m" style="flex:0 0 150px">${when(item.at)}</span><span style="flex:1 1 300px">${item.text}</span></div>`) : "Nothing has been changed yet."}</div></div>`;

export function switches({ on, own, day, now, ...extra }) {
	const until = on.get("maintenance");
	const back = html`<div><label for="until">Open again at, UTC (optional)</label><input id="until" name="until" type="datetime-local" value="${until > now ? new Date(until).toISOString().slice(0, 16) : ""}"><p class="m">It is now ${when(now)}. At the time you set, everything opens by itself. Without a time, it stays closed until you switch it off. Visitors and apps see this time.</p></div>`;
	const noKey = own[NO_KEY];
	const open = !hasEnded(noKey, day);
	const list = [
		{ id: "maintenance", name: "Maintenance", on: on.has("maintenance"), off: "Everything is open.", inside: back,
			now: `Every API call is refused, and the home page says so. ${until ? `It opens again by itself on ${when(until)}, in ${length(until - now)}.` : "No end time: it stays until you switch it off."}`,
			ask: ["Every API call gets 503 SERVICE_UNAVAILABLE, with or without a key.", "The home page shows a maintenance page. The docs stay open, and league data is still collected."], back: ["The API and the home page open again."] },
		{ id: "high-traffic", name: "High traffic", on: on.has("high-traffic"), off: "Callers without a key are answered while their share lasts.", now: "Only apps with a key and our website are answered.",
			ask: ["Callers without a key get 503 SERVICE_BUSY. Apps with a key and our website go on.", `Refused calls still use the ${number(DAY_TOTAL)} a day.`], back: ["Callers without a key are answered again while their share lasts."] },
		{ id: "no-key", name: "Callers without a key", on: open, off: "Every app needs a key.", now: noKey.ends_on ? `They share ${number(noKey.daily_limit)} a day until ${date(startOf(noKey.ends_on))}. Then every app needs a key.` : `They share ${number(noKey.daily_limit)} a day, without an end date.`,
			ask: ["They share their part of the day again."], back: ["Every app without a key stops within a minute and gets 401 API_KEY_REQUIRED.", "The terms promise 30 days' notice before this. Only do it earlier in an emergency."] },
	];
	// Who may make us call the game's server. Player data is never stored, so it has no schedule.
	const risk = "The game's server has blocked us before, and too many calls can get us blocked again.";
	const cell = (id, name, ask, back) => ({ id, name, on: on.has(id), ask: [ask, risk], back: [back] });
	const game = [
		...GAME_APIS.map(({ id, name, about }) => ({ name, about, cells: [
			cell(gateName("visitors", id), `Visitor calls for ${name.toLowerCase()}`, "A request whose saved copy is missing or older than 2 hours calls the game's server.", "Visitors get saved copies only. What was never saved answers 503."),
			cell(gateName("schedule", id), `Scheduled calls for ${name.toLowerCase()}`, "Our timer renews the saved copies, one path a minute for all kinds together.", "The saved copies stay as they are and get older."),
		] })),
		{ name: "Player data", about: "/api/user: sign-in, profile, matches, friends. Never saved", cells: [
			cell("game-server", "Player calls", "Every player call goes to the game's server.", "Player endpoints answer 503. Players who are signed in through an app are cut off."), null] },
	];
	const cells = game.flatMap((row) => row.cells).filter(Boolean);
	const ways = cells.filter((item) => item.on).length;
	return html`<div class="top"><h1>Switches</h1><p>Each works within a minute. Secrets and technical settings are not here: they stay in Cloudflare.</p>${notice(extra)}
<div>${list.map((item) => html`<div class="row"><div><b>${item.name}</b> <span class="${item.on ? (item.id === "no-key" ? "ok" : "warn") : "idle"}">${item.on ? "On" : "Off"}</span><div>${item.on ? item.now : item.off}</div></div><div class="buttons">${item.on && item.inside && html`<button class="b" type="button" data-open="time">${until ? "Change" : "Add"} the time</button>`}<button class="b" type="button" data-open="flip-${item.id}" aria-label="Switch ${item.name} ${item.on ? "off" : "on"}">Switch ${item.on ? "off" : "on"}</button></div></div>`)}</div>
<section class="s"><h2>Calls to the game's server</h2><p>${ways ? html`<span class="warn">${plural(ways, "way")} open.</span> Everything else is answered from saved copies.` : "All closed. Nobody calls it: answers come from saved copies, and player data is refused."}</p>
<table><thead><tr><th scope="col">Data</th><th scope="col">Visitors may call it</th><th scope="col">Our schedule may call it</th></tr></thead><tbody>
${game.map((row) => html`<tr><th scope="row"><b>${row.name}</b><div class="m">${row.about}</div></th>${row.cells.map((item) => html`<td>${item ? html`<span class="${item.on ? "warn" : "idle"}">${item.on ? "On" : "Off"}</span> <button class="b" type="button" data-open="flip-${item.id}" aria-label="Switch ${item.name} ${item.on ? "off" : "on"}">Switch ${item.on ? "off" : "on"}</button>` : html`<span class="m">Never saved</span>`}</td>`)}</tr>`)}
</tbody></table>${ways > 0 && html`<div class="buttons" style="margin-top:18px"><button class="b" type="button" data-open="game-all">Switch all of them off</button></div>${box("game-all", "Switch off every call to the game's server?", ["Answers come from saved copies only, and player data is refused."], "/switches", "Switch all off", "Leave them", html`<input type="hidden" name="name" value="game-all">`)}`}</section>
${on.has("maintenance") && box("time", "When does it open again?", [], "/switches", "Save time", "Cancel", html`${back}<input type="hidden" name="name" value="maintenance"><input type="hidden" name="active" value="1">`)}
${[...list, ...cells].map((item) => box(`flip-${item.id}`, `Switch ${item.name[0].toLowerCase()}${item.name.slice(1)} ${item.on ? "off" : "on"}?`, item.on ? item.back : item.ask, "/switches", `Switch ${item.on ? "off" : "on"}`, item.on ? "Leave it on" : "Leave it off", html`${!item.on && item.inside}<input type="hidden" name="name" value="${item.id}"><input type="hidden" name="active" value="${item.on ? 0 : 1}">`))}</div>`;
}

export function limits({ own, apps, free, day, form = {}, ...extra }) {
	const given = apps.reduce((sum, app) => sum + reserved(app, day), 0);
	const noKey = own[NO_KEY];
	const all = [...Object.values(own), ...apps];
	const refused = all.reduce((sum, app) => sum + app.refused, 0);
	const counted = all.reduce((sum, app) => sum + app.used, refused);
	function usage(id) {
		const app = own[id];
		if (id === REFUSED) return html`<div>Refused today · ${number(refused)}</div>`;
		if (id === PAGES || hasEnded(app, day)) return html`<div>Used today · ${number(app.used)}</div>`;
		const limit = limitOn(app, day);
		return html`<div>Used today · ${number(app.used)} of ${number(limit)} · <b>${number(Math.max(0, limit - app.used))} left</b></div>
		${app.today_day === day && html`<div class="warn">Temporary limit until 00:00 UTC. Changing this daily amount replaces it.</div>`}`;
	}
	const parts = [
		[NO_KEY, "Callers without a key", `They share this number, so one busy caller can use it all. ${hasEnded(noKey, day) ? "Now switched off, so it takes nothing." : noKey.ends_on ? `Their last day is ${date(startOf(noKey.ends_on))}.` : "No end date."}`],
		[WEBSITE, "Our website's data", "Requests from the API playground and Academy website."],
		[PAGES, "Pages and pictures", "The home page, the API's own pages and league pictures. Never refused. Other pages are free and not counted."],
		[REFUSED, "Spare", `For refused calls and our other sites, which use the same ${number(DAY_TOTAL)}. At least ${number(OTHER_SITES)}.`],
	];
	return html`<div class="top"><h1>Limits</h1><p class="lead">${number(counted)} requests counted by Arena today, including ${number(refused)} refused.</p>
<p>The account shares ${number(DAY_TOTAL)} requests per day. Other sites are counted separately. Usage resets at 00:00 UTC.</p>${notice(extra)}</div>
<form method="post" action="/limits">${parts.map(([id, name, text]) => html`<div class="row"><div><label for="share-${id}">${name}</label><div class="m">${text}</div>${usage(id)}</div><input style="flex:0 0 150px;width:150px;margin:0" id="share-${id}" name="share-${id}" inputmode="numeric" autocomplete="off" value="${form[`share-${id}`] ?? number(own[id].daily_limit)}"></div>`)}
<div class="row"><div><b>Apps with a key</b><div class="m">The sum of ${plural(apps.length, "app")}. Each has its own number on its page</div></div><b>${number(given)}</b><a class="b" href="/apps">Open apps</a></div>
<div class="row"><div><b>Unallocated</b><div class="m">Available to assign to new apps. Existing apps can still use their own allowances.</div></div><b>${number(free)}</b></div>
<div class="buttons" style="margin-top:18px"><button class="b mark">Save limits</button><span class="m">Works within a minute, today and every day after.</span></div></form>
<section class="s"><h2>When the whole day runs out</h2><p>Automatic. At ${number(NO_KEY_STOPS_AT)} callers without a key stop, at ${number(APPS_STOP_AT)} the apps stop, and the website goes on. Everyone starts again at 00:00 UTC.</p></section>`;
}
