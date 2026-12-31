/** The admin's pages, as in the design the owner approved. */
import { APPS_STOP_AT, DAY, DAY_TOTAL, NO_KEY, NO_KEY_STOPS_AT, PAGES, REFUSED, WEBSITE, baseLimit, dayAfter, hasEnded, limitOn, reserved, startOf } from "../src/apps.js";
import { ago, clock, date, html, length, number, plural, starting, when } from "./html.js";

const LEAGUES = { id: "Indonesia", ph: "Philippines", my: "Malaysia", kh: "Cambodia" };
const NOTICES = {
	key: "The key has ended. It stops within a minute.",
	allowance: "Saved. It works within a minute.",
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
	return app.used ? { word: "Working", kind: "ok", text: "Lasts the day" } : { word: app.last_at ? "No calls today" : "Not used yet", kind: "idle", text: app.last_at ? "Quiet since 07:00" : "Waiting for its first call" };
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
		on.has("maintenance") && { title: "Maintenance is on", text: on.get("maintenance") && on.get("maintenance") <= now ? "The time you gave has passed. Switch it off or give a new time." : "Every API call is refused, and the home page says so.", link: "/switches" },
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
		["1. Too fast?", "25 calls in 10 seconds from one address, then a 10 second block", "429", "Sent by Cloudflare, uses none of the 100,000", "Not counted here"],
		["2. Is there room today?", `At ${number(NO_KEY_STOPS_AT)} callers without a key stop. At ${number(APPS_STOP_AT)} apps stop. The website stays open`, "503 SERVICE_BUSY", `Open again at ${opens} WIB`, stops.SERVICE_BUSY],
		["3. Is the key real?", "Wrong or ended keys, and calls without one once a key is required", "401 INVALID_API_KEY", "Until the app sends a good key", (stops.INVALID_API_KEY ?? 0) + (stops.API_KEY_REQUIRED ?? 0)],
		["4. Is the app on?", "Apps you paused", "403 APP_PAUSED", "Until you resume it, with your reason", stops.APP_PAUSED],
		["5. Any allowance left?", "Each app has its own, so one app cannot use up another's", "429 DAILY_LIMIT_REACHED", `Open again at ${opens} WIB`, stops.DAILY_LIMIT_REACHED],
		["Nothing to send", "Player and hero data that is turned off, and wrong addresses. Stopped before the checks", "503 or 404", "", other],
	];

	return html`<section class="top"><h1>${number(Math.max(0, DAY_TOTAL - used))} requests left until ${opens}</h1>
<p class="lead">${number(used)} of ${number(DAY_TOTAL)} are used.${end ? ` At this pace the day ends near ${number(end)}${end > DAY_TOTAL ? ", over the limit" : ""}.` : ""}</p>
<div class="pools" role="img" aria-label="The ${number(DAY_TOTAL)} daily requests, split by who they are kept for, with the used part filled in">${parts.filter((part) => part.limit).map((part) => html`<div style="width:${part.limit / 1000}%">${part.limit >= 5000 && html`<b>${part.short}</b>`}<i><i style="width:${Math.min(100, (part.used / part.limit) * 100)}%"></i></i></div>`)}</div>
<div class="wide"><table><thead><tr><th scope="col" style="width:40%">Kept for</th><th scope="col">Allowance</th><th scope="col">Used</th><th scope="col">At this pace</th></tr></thead><tbody>
${parts.map((part) => html`<tr><th scope="row"><b>${part.name}</b>${part.text && html`<div class="m">${part.text}</div>`}</th><td>${number(part.limit)}</td><td>${number(part.used)}</td><td>${part.pace ?? pace(part.used, part.limit, now, day)}</td></tr>`)}
</tbody></table></div><p class="m">Counts can be a few percent off, and calls to our other sites are not in them. The day follows Cloudflare's own limit, which starts again at 00:00 UTC.</p></section>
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

const bars = (items, label, gap) => {
	const top = Math.max(1, ...items.map((item) => item.n));
	return html`<div class="bars" role="img" aria-label="${label}: ${items.map((item) => `${item.name} ${number(item.n)}`).join("; ")}" style="grid-template-columns:repeat(${items.length},minmax(0,1fr));text-align:${gap}">${items.map((item) => html`<div title="${item.name}: ${number(item.n)}"><i class="${item.kind}" style="height:${Math.max(2, (item.n / top) * 100)}px"></i><span>${item.mark}</span></div>`)}</div>`;
};

/** An "are you sure" box. Its safe button is first and has the focus. */
const box = (id, title, lines, action, yes, no, inside = "") => html`<dialog id="${id}" aria-labelledby="${id}-title"><form method="post" action="${action}"><h2 id="${id}-title">${title}</h2>${lines.map((line) => html`<p>${line}</p>`)}${inside}<div class="buttons"><button class="b" type="button" data-stay>${no}</button><button class="b stop">${yes}</button></div></form></dialog>`;

export function app({ app: item, keys, hours, paths, days, full, free, now, day, fresh, question, ask, error, form = {}, done }) {
	const state = look(item, now, day);
	const limit = limitOn(item, day);
	const left = Math.max(0, limit - item.used);
	const here = `/apps/${item.uid}`;
	const next = startOf(day) + DAY;
	const byHour = new Map(hours.map((row) => [row.hour, row.n]));
	const byDay = new Map(days.map((row) => [row.day, row.requests]));
	const hourNow = new Date(now).getUTCHours();
	const same = paths.reduce((sum, row) => sum + row.same, 0);
	const start = form.start ?? "now";
	const plans = [
		item.today_day === day && `${number(item.today_limit)} for today only, then ${number(baseLimit(item, dayAfter(day)))} a day again.`,
		item.next_day > day && item.next_limit !== baseLimit(item, day) && `${number(item.next_limit)} a day from ${when(startOf(item.next_day))}.`,
	].filter(Boolean);
	const mail = fresh && `Hello, this is the API key for ${item.name}:\n\n${fresh}\n\nSend it in the X-API-Key header. You have ${number(limit)} requests a day, and the day starts again at 00:00 UTC. Use one key per app and keep it out of public code.${item.ends_on ? ` The key works until ${item.ends_on}.` : ""}`;
	const keyText = (key) => [key.ends_at ? `Old key. Stops on ${when(key.ends_at)}` : `Made ${date(key.created_at)}`, key.used_at ? `last used ${ago(key.used_at, now)}` : "not used yet"].join(", ");

	const body = html`${notice({ done, error: ask ? "" : error })}
<section class="top"><div class="line"><h1>${item.name}</h1><a class="b" href="/apps">All apps</a></div><p class="lead"><b class="${state.kind}">${state.word}.</b> ${state.text}.</p>
<div class="facts">${[["Used today", number(item.used)], ["Left today", number(left)], ["Today's allowance", number(limit)], ["Refused today", number(item.refused)], ["Last call", ago(item.last_at, now)]].map(([name, value]) => html`<div><b>${value}</b>${name}</div>`)}</div></section>
<section class="s"><div><h2>Today by hour</h2><p class="m">WIB, from 07:00 to 07:00</p></div>${bars(Array.from({ length: 24 }, (_, i) => ({ n: byHour.get(i) ?? 0, name: `${String((i + 7) % 24).padStart(2, "0")}:00`, mark: i % 6 ? "" : String((i + 7) % 24).padStart(2, "0"), kind: i <= hourNow ? "on" : "" })), "Requests by hour", "left")}</section>
<section class="s"><div><h2>Last 14 days</h2><p class="m">${full.size ? `Red: used everything, ${plural(full.size, "day")}` : "Never used everything"}</p></div>${bars(Array.from({ length: 14 }, (_, i) => dayAfter(day, i - 13)).map((name) => ({ n: name === day ? item.used : (byDay.get(name) ?? 0), name: date(startOf(name)), mark: Number(name.slice(8)), kind: full.has(name) ? "full" : name === day ? "on" : "" })), "Requests by day", "center")}</section>
<section class="s"><h2>What it asks for</h2><div>${paths.slice(0, 12).map((row) => html`<div class="row"><span class="c">${row.what}</span><b>${number(row.n)}</b></div>`)}<p class="m" style="margin-top:10px">${same ? `${number(same)} of these answers were "nothing changed" (304): the app caches.` : paths.length ? "None of these was a \"nothing changed\" (304) answer." : "No answered calls today."}</p></div></section>
<section class="s"><div><h2>Daily allowance</h2><p class="m">How many requests this app may make each day. After that it is refused until ${clock(next)}.</p></div><form method="post" action="${here}/allowance" class="top"><p>${plans.length ? plans.join(" ") : html`Now <b>${number(limit)}</b> every day.`}</p>
<div style="max-width:180px"><label for="limit">New number</label><input id="limit" name="limit" inputmode="numeric" autocomplete="off" value="${form.limit ?? number(limit)}"></div><p class="m">You can add up to ${number(free)}.</p>
<fieldset class="when"><legend>Use it</legend>${[["now", "Every day, starting now", "The usual choice"], ["tomorrow", "Every day, starting tomorrow", `Today stays the same. The new day starts at ${clock(next)}`], ["today", "Today only", `For a busy day. Goes back by itself at ${clock(next)}`]].map(([value, text, help]) => html`<label><input type="radio" name="start" value="${value}"${value === start ? html` checked` : ""}><span>${text}<small>${help}</small></span></label>`)}</fieldset><div><button class="b mark">Save</button></div></form></section>
<section class="s"><div><h2>Keys</h2><p class="m">Two at most, so the app can change keys without going offline</p></div><div>
${keys.map((key) => html`<div class="row"><div><div class="c"><b>rone_…${key.tail}</b></div><div class="m">${keyText(key)}</div></div><button class="b loss" type="button" data-open="end-${key.tail}">End key</button></div>`)}${!keys.length && html`<p>It has no key, so it cannot call.</p>`}
${fresh && html`<div style="margin-top:14px"><code class="c key" id="fresh">${fresh}</code><p hidden id="mail">${mail}</p><div class="buttons" style="margin-top:10px"><button class="b mark" type="button" data-copy="fresh">Copy key</button><button class="b" type="button" data-copy="mail">Copy message for the owner</button><span>Shown once. Copy it now.</span></div></div>`}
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
${question && box("lower", `Stop ${item.name} for today?`, [`It already used ${number(item.used)} today, at or over the new allowance of ${number(question.limit)}.`, `Its calls are refused from now until ${clock(next)} WIB. To avoid that, choose "From tomorrow".`], `${here}/allowance`, "Lower and stop", "Go back", html`<input type="hidden" name="limit" value="${question.limit}"><input type="hidden" name="start" value="${question.start}"><input type="hidden" name="sure" value="1">`)}
${box("remove", `Remove ${item.name}?`, ["Its keys stop within a minute, and its history is deleted. This cannot be undone.", `${number(reserved(item, day))} requests a day become free to give. "Changes" keeps a line that it was removed.`], `${here}/remove`, "Remove for good", "Keep app", html`<div><label for="typed">Type ${item.name} to confirm</label><input id="typed" name="typed" autocomplete="off"${ask === "remove" ? html` aria-invalid="true" aria-describedby="typed-error"` : ""}>${ask === "remove" && html`<p class="bad" role="alert" id="typed-error">${error}</p>`}</div>`)}`;
	return starting(body, { ask: ask ?? (question && "lower"), path: here });
}

export function data({ sources, now }) {
	return html`<div class="top"><h1>Stored data</h1><p>Visitors only read what is stored here. A paused source keeps serving its last good copy.</p>
<table><thead><tr><th scope="col" style="width:32%">Source</th><th scope="col">Stored</th><th scope="col">Now</th></tr></thead><tbody>
${sources.map((source) => html`<tr><th scope="row"><b>${LEAGUES[source.name] ?? source.name}</b></th><td>${number(source.stored)} of ${number(source.paths)}<div class="m">Newest: ${ago(source.stored_at, now)}</div></td><td>${source.paused_until > now
	? html`<span class="warn">Refused us</span><div class="m">Tries again on ${when(source.paused_until)}</div>`
	: source.failing ? html`<span class="warn">${number(source.failing)} could not be read</span><div class="m">Tries again by itself</div>`
	: source.stored < source.paths ? html`<span class="ok">Filling</span><div class="m">${number(source.paths - source.stored)} to go</div>` : html`<span class="ok">Working</span>`}</td></tr>`)}
<tr><th scope="row"><b>Heroes, news, lore, patches</b></th><td>None yet</td><td class="idle">Waiting for the game's server</td></tr></tbody></table></div>`;
}

export const changes = ({ changes: list }) => html`<div class="top"><h1>Changes</h1><div>${list.length ? list.map((item) => html`<div class="row" style="justify-content:flex-start"><span class="m" style="flex:0 0 150px">${when(item.at)}</span><span style="flex:1 1 300px">${item.text}</span></div>`) : "Nothing has been changed yet."}</div></div>`;

export function switches({ on, own, day, now, ...extra }) {
	const until = on.get("maintenance");
	const back = html`<div><label for="until">Expected back, WIB (optional)</label><input id="until" name="until" type="datetime-local" value="${until > now ? new Date(until + 7 * 3_600_000).toISOString().slice(0, 16) : ""}"><p class="m">Shown to visitors and apps. Maintenance stays on until you switch it off.</p></div>`;
	const noKey = own[NO_KEY];
	const open = !hasEnded(noKey, day);
	const list = [
		{ id: "maintenance", name: "Maintenance", on: on.has("maintenance"), off: "Everything is open.", inside: back,
			now: `Every API call is refused, and the home page says so. ${until ? `Expected back: ${when(until)}${until <= now ? ". That time has passed, so visitors only read \"soon\"" : ""}.` : "No time is given."}`,
			ask: ["Every API call gets 503 SERVICE_UNAVAILABLE, with or without a key, until you switch it off.", "The home page shows a maintenance page. The docs stay open, and league data is still collected."], back: ["The API and the home page open again."] },
		{ id: "high-traffic", name: "High traffic", on: on.has("high-traffic"), off: "Callers without a key are answered while their share lasts.", now: "Only apps with a key and our website are answered.",
			ask: ["Callers without a key get 503 SERVICE_BUSY. Apps with a key and our website go on.", "Refused calls still use the 100,000 a day."], back: ["Callers without a key are answered again while their share lasts."] },
		{ id: "game-server", name: "The game's server", on: on.has("game-server"), off: "Player endpoints (/api/user) answer 503 and call nobody.", now: "Player endpoints call the game's server for each request.",
			ask: ["Each player call goes to the game's server. It has blocked us before, and too many calls can get us blocked again."], back: ["Player endpoints answer 503 and call nobody. Players who are signed in through an app are cut off."] },
		{ id: "no-key", name: "Callers without a key", on: open, off: "Every app needs a key.", now: noKey.ends_on ? `They share ${number(noKey.daily_limit)} a day until ${date(startOf(noKey.ends_on))}. Then every app needs a key.` : `They share ${number(noKey.daily_limit)} a day, without an end date.`,
			ask: ["They share their part of the day again."], back: ["Every app without a key stops within a minute and gets 401 API_KEY_REQUIRED.", "The terms promise 30 days' notice before this. Only do it earlier in an emergency."] },
	];
	return html`<div class="top"><h1>Switches</h1><p>Each works within a minute. Secrets and technical settings are not here: they stay in Cloudflare.</p>${notice(extra)}
<div>${list.map((item) => html`<div class="row"><div><b>${item.name}</b> <span class="${item.on ? (item.id === "no-key" ? "ok" : "warn") : "idle"}">${item.on ? "On" : "Off"}</span><div>${item.on ? item.now : item.off}</div></div><div class="buttons">${item.on && item.inside && html`<button class="b" type="button" data-open="time">${until ? "Change" : "Add"} the time</button>`}<button class="b" type="button" data-open="flip-${item.id}" aria-label="Switch ${item.name} ${item.on ? "off" : "on"}">Switch ${item.on ? "off" : "on"}</button></div></div>`)}</div>
${on.has("maintenance") && box("time", "When will it be back?", [], "/switches", "Save time", "Cancel", html`${back}<input type="hidden" name="name" value="maintenance"><input type="hidden" name="active" value="1">`)}
${list.map((item) => box(`flip-${item.id}`, `Switch ${item.name[0].toLowerCase()}${item.name.slice(1)} ${item.on ? "off" : "on"}?`, item.on ? item.back : item.ask, "/switches", `Switch ${item.on ? "off" : "on"}`, item.on ? "Leave it on" : "Leave it off", html`${!item.on && item.inside}<input type="hidden" name="name" value="${item.id}"><input type="hidden" name="active" value="${item.on ? 0 : 1}">`))}</div>`;
}
