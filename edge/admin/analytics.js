/**
 * How much an app, or everyone, uses the API: by minute, hour, day, week or month. All times are UTC.
 *
 * Minutes and hours come from `calls` (kept 14 days), the rest from the daily totals in `usage` (kept 400 days).
 */
import { DAY, NO_KEY, PAGES, REFUSED, WEBSITE, dayOf, startOf } from "../src/apps.js";
import { clock, date, html, number, when } from "./html.js";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DETAILS_KEPT = 14 * DAY;
const OWN = { [WEBSITE]: "Our website", [NO_KEY]: "Callers without a key", [PAGES]: "Pages and pictures", [REFUSED]: "Refused, no app known" };

const monthStart = (time, add = 0) => Date.UTC(new Date(time).getUTCFullYear(), new Date(time).getUTCMonth() + add, 1);
const every = (step) => (time, add = 0) => (Math.floor(time / step) + add) * step;
// 1 January 1970 was a Thursday, and weeks start on Monday.
const weekStart = (time, add = 0) => (Math.floor((time / DAY + 3) / 7) + add) * 7 * DAY - 3 * DAY;

/** `start(time, add)`: the start of the bar that holds `time`, moved by `add` bars. `inside`: what opens when a bar is clicked. */
const VIEWS = {
	minute: { name: "Minute", bars: 60, start: every(MINUTE), span: "60 minutes", mark: (time) => (new Date(time).getUTCMinutes() % 10 ? "" : new Date(time).toISOString().slice(11, 16)), label: when },
	hour: { name: "Hour", bars: 24, start: every(HOUR), span: "24 hours", inside: "minute", mark: (time) => (new Date(time).getUTCHours() % 6 ? "" : new Date(time).toISOString().slice(11, 16)), label: when },
	day: { name: "Day", bars: 31, start: every(DAY), span: "31 days", inside: "hour", mark: (time) => ([1, 8, 15, 22].includes(new Date(time).getUTCDate()) ? `${new Date(time).getUTCDate()} ${MONTHS[new Date(time).getUTCMonth()]}` : ""), label: date },
	week: { name: "Week", bars: 12, start: weekStart, span: "12 weeks", inside: "day", mark: (time, i) => (i % 3 ? "" : `${new Date(time).getUTCDate()} ${MONTHS[new Date(time).getUTCMonth()]}`), label: (time) => `week from ${date(time)}` },
	month: { name: "Month", bars: 12, start: monthStart, span: "12 months", inside: "day", mark: (time, i) => (i % 2 ? "" : MONTHS[new Date(time).getUTCMonth()]), label: (time) => `${MONTHS[new Date(time).getUTCMonth()]} ${new Date(time).getUTCFullYear()}` },
};

const stamp = (time) => new Date(time).toISOString().slice(0, 16);

/** The bars to show for `?by=` and `?to=` (UTC, the end of the last bar). Anything unknown or in the future means now. */
export function windowOf(params, now) {
	const by = Object.hasOwn(VIEWS, params.get("by") ?? "") ? params.get("by") : "hour";
	const view = VIEWS[by];
	const asked = params.get("to") ?? "";
	const time = /^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(asked) ? Date.parse(`${asked}:00Z`) : NaN;
	const past = time > 0 && time <= now;
	// A bar that ends exactly at `to` is the last one.
	const last = view.start(past ? time - 1 : now);
	const starts = Array.from({ length: view.bars }, (_, i) => view.start(last, i - view.bars + 1));
	const end = view.start(last, 1);
	return { by, view, starts, from: starts[0], end, live: end > now };
}

/** What the window holds: answered and refused for each bar, for each app, and for each address where that is kept. */
export async function use(db, window, app, now) {
	const { by, starts, from, end, view } = window;
	const bars = new Map(starts.map((time) => [time, { time, n: 0, refused: 0 }]));
	const apps = new Map();
	const paths = new Map();
	const stops = new Map();
	const fine = by === "minute" || by === "hour";
	const add = (time, id, what, n, refused, same = 0) => {
		if (time < from || time >= end || n + refused === 0) return;
		const bar = bars.get(view.start(time));
		bar.n += n;
		bar.refused += refused;
		const total = apps.get(id) ?? { n: 0, refused: 0 };
		apps.set(id, { n: total.n + n, refused: total.refused + refused });
		if (!what) return;
		if (refused) return stops.set(what.slice(1), (stops.get(what.slice(1)) ?? 0) + refused);
		const path = paths.get(what) ?? { n: 0, same: 0 };
		paths.set(what, { n: path.n + n, same: path.same + same });
	};

	let early = false;
	const days = [dayOf(from), dayOf(end - 1)];
	const read = (columns, table) => {
		const text = `SELECT ${columns} FROM ${table} WHERE day BETWEEN ? AND ?${app ? " AND app_id = ?" : ""}`;
		return db.prepare(text).bind(...days, ...(app ? [app.id] : [])).all();
	};
	if (fine) {
		for (const row of (await read("day, hour, app_id, what, n, same, minutes", "calls")).results) {
			const hour = startOf(row.day) + row.hour * HOUR;
			const stop = row.what.startsWith("!");
			if (by === "hour") {
				add(hour, row.app_id, row.what, stop ? 0 : row.n, stop ? row.n : 0, row.same);
				continue;
			}
			const minutes = Object.entries(JSON.parse(row.minutes));
			if (!minutes.length && hour + HOUR > from && hour < end) early = true;
			for (const [minute, n] of minutes) add(hour + Number(minute) * MINUTE, row.app_id, row.what, stop ? 0 : n, stop ? n : 0);
		}
	} else {
		for (const row of (await read("day, app_id, requests, refused", "usage")).results) add(startOf(row.day), row.app_id, "", row.requests, row.refused);
	}
	return { ...window, bars: [...bars.values()], byApp: apps, paths: [...paths].sort((a, b) => b[1].n - a[1].n), stops: [...stops].sort((a, b) => b[1] - a[1]), fine, early, now };
}

/** The chart with its choices. `here`: the page's own address. */
export function chart(data, here) {
	const { by, view, bars, from, end, live, now, early, fine } = data;
	const answered = bars.reduce((sum, bar) => sum + bar.n, 0);
	const refused = bars.reduce((sum, bar) => sum + bar.refused, 0);
	const top = Math.max(1, ...bars.map((bar) => bar.n + bar.refused));
	const busiest = bars.reduce((best, bar) => (bar.n + bar.refused > best.n + best.refused ? bar : best));
	const link = (kind, to) => `${here}?by=${kind}${to && to <= now ? `&to=${stamp(to)}` : ""}#use`;
	const next = view.start(end, view.bars - 1);
	const height = (n) => (n ? Math.max(2, (n / top) * 140) : 0);
	const words = (bar) => `${view.label(bar.time)}: ${number(bar.n)} answered, ${number(bar.refused)} refused`;
	const ended = (bar) => view.start(bar.time, 1);
	// Older hours and minutes are deleted, so those bars lead nowhere.
	const opens = (bar) => view.inside && bar.time <= now && !(["hour", "minute"].includes(view.inside) && bar.time < startOf(dayOf(now - DETAILS_KEPT)));
	const bar = (item, i) => {
		const inside = html`<i class="no" style="height:${height(item.refused)}px"></i><i class="on" style="height:${height(item.n)}px"></i><span>${view.mark(item.time, i)}</span>`;
		return opens(item) ? html`<a href="${link(view.inside, ended(item))}" title="${words(item)}" aria-label="${words(item)}. Open it">${inside}</a>` : html`<div title="${words(item)}">${inside}</div>`;
	};
	const until = live ? "now" : fine ? when(end) : date(end - DAY);
	return html`<div class="top" id="use"><nav class="by" aria-label="Show by">${Object.entries(VIEWS).map(([kind, item]) => html`<a class="b" href="${link(kind, live ? 0 : end)}"${kind === by ? html` aria-current="true"` : ""}>${item.name}</a>`)}</nav>
<div class="line"><b>${fine ? when(from) : date(from)} to ${until}</b><div class="buttons"><a class="b" href="${link(by, from)}">Earlier</a>${!live && html`<a class="b" href="${link(by, next)}">Later</a><a class="b" href="${link(by)}">Now</a>`}</div></div>
<div class="facts"><div><b>${number(answered)}</b>Answered</div><div><b>${number(refused)}</b>Refused</div><div><b>${answered + refused ? number(busiest.n + busiest.refused) : "0"}</b>${answered + refused ? `Busiest: ${view.label(busiest.time)}` : "No calls"}</div></div>
<div><div class="m">${number(top)}</div><div class="bars chart" style="grid-template-columns:repeat(${bars.length},minmax(0,1fr));gap:${bars.length > 40 ? 1 : 3}px">${bars.map(bar)}</div></div>
<p class="m"><i class="dot on"></i> Answered <i class="dot no"></i> Refused. ${view.inside ? `Press a bar to see its ${view.inside === "day" ? "days" : `${view.inside}s`}. ` : ""}${early ? "Some calls here were made before minutes were counted, so they are missing. " : ""}${fine ? "Minutes and hours are kept for 14 days." : "Days are kept for 13 months."}</p>
<details><summary>Show the numbers, or go to a time</summary><form class="buttons" method="get" action="${here}#use" style="margin-bottom:14px"><input type="hidden" name="by" value="${by}"><div><label for="to">Up to (UTC)</label><input id="to" name="to" type="datetime-local" max="${stamp(now)}" value="${stamp(Math.min(end, now))}"></div><button class="b" style="align-self:end">Show</button></form>
<table><thead><tr><th scope="col">${view.name} (UTC)</th><th scope="col">Answered</th><th scope="col">Refused</th></tr></thead><tbody>${bars.filter((item) => item.n + item.refused).reverse().map((item) => html`<tr><th scope="row">${view.label(item.time)}</th><td>${number(item.n)}</td><td>${number(item.refused)}</td></tr>`)}</tbody></table></details></div>`;
}

/** What was asked for in the window, or why that is not known. */
export function asked(data) {
	if (!data.fine) return html`<p>Choose Minute or Hour to see the addresses. They are kept for 14 days.</p>`;
	const same = data.paths.reduce((sum, [, row]) => sum + row.same, 0);
	return html`<div>${data.paths.slice(0, 12).map(([what, row]) => html`<div class="row"><span class="c">${what}</span><b>${number(row.n)}</b></div>`)}${data.stops.map(([code, n]) => html`<div class="row"><span class="c bad">${code}</span><b>${number(n)} refused</b></div>`)}
<p class="m" style="margin-top:10px">${same ? `${number(same)} of these answers were "nothing changed" (304): the app caches.` : data.paths.length || data.stops.length ? "" : "No calls in this time."}</p></div>`;
}

export function analytics({ data, own, apps }) {
	const names = new Map([...Object.keys(own).map((id) => [Number(id), { name: OWN[id] }]), ...apps.map((app) => [app.id, app])]);
	const list = [...data.byApp].sort((a, b) => b[1].n + b[1].refused - a[1].n - a[1].refused);
	const most = Math.max(1, ...list.map(([, row]) => row.n + row.refused));
	return html`<div class="top"><h1>Analytics</h1><p>Everyone together. Open an app to see it alone. All times are UTC.</p></div>${chart(data, "/analytics")}
<section class="s"><h2>Who called</h2><div>${list.length ? list.map(([id, row]) => {
	const who = names.get(id) ?? { name: "A removed app" };
	return html`<div class="row"><div><b>${who.name}</b><div class="use"><i style="width:${((row.n + row.refused) / most) * 100}%"></i></div></div><div style="flex:0 0 190px"><b>${number(row.n)}</b> answered<div class="m">${number(row.refused)} refused</div></div>${who.uid ? html`<a class="b" href="/apps/${who.uid}?by=${data.by}${data.live ? "" : `&to=${stamp(data.end)}`}#use" aria-label="Open ${who.name}">Open</a>` : html`<span style="width:66px"></span>`}</div>`;
}) : "Nobody in this time."}</div></section>
<section class="s"><h2>What they asked for</h2>${asked(data)}</section>`;
}
