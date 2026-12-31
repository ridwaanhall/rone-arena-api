/** The admin's page frame, and the small helpers its pages are written with. Times are shown in UTC, as the day is counted. */
import { DAY, dayOf, startOf } from "../src/apps.js";

class Html {
	constructor(text) { this.text = text; }
	toString() { return this.text; }
}

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const show = (value) => {
	if (value instanceof Html) return value.text;
	if (Array.isArray(value)) return value.map(show).join("");
	if (value === null || value === undefined || value === false) return "";
	return String(value).replace(/[&<>"']/g, (character) => ESCAPES[character]);
};

/** A template whose values are always escaped, except other templates. */
export const html = (parts, ...values) => new Html(parts.reduce((text, part, i) => text + show(values[i - 1]) + part));

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const utc = (time) => new Date(time);

export const number = (value) => String(Math.round(value)).replace(/\B(?=(\d{3})+$)/g, ",");
export const clock = (time) => `${utc(time).toISOString().slice(11, 16)} UTC`;
export const date = (time) => `${utc(time).getUTCDate()} ${MONTHS[utc(time).getUTCMonth()]} ${utc(time).getUTCFullYear()}`;
export const when = (time) => `${utc(time).getUTCDate()} ${MONTHS[utc(time).getUTCMonth()]} ${clock(time)}`;
/** With the weekday, for a day that something starts or ends. */
export const dayName = (time) => `${DAYS[utc(time).getUTCDay()]} ${date(time)}`;
export const plural = (count, word) => `${number(count)} ${word}${count === 1 ? "" : "s"}`;
export function length(ms) {
	const minutes = Math.max(1, Math.round(ms / 60_000));
	return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}
export function ago(time, now) {
	if (!time) return "never";
	const ms = now - time;
	if (ms < 120_000) return "just now";
	return ms < DAY ? `${length(ms)} ago` : `on ${date(time)}`;
}

const CSS = `
body{margin:0;background:#f7f7f4;color:#121212;font:16px/1.5 Archivo,ui-sans-serif,system-ui,sans-serif}
*{box-sizing:border-box}a{color:#121212}a:hover{color:#3f4044}p{margin:0}button,input{font:inherit}
:focus-visible{outline:2px solid #0b57d0;outline-offset:2px}
h1{margin:0;font-size:42px;line-height:1.05;font-weight:750;font-stretch:80%;text-wrap:balance;overflow-wrap:anywhere}
h2{margin:0;font-size:22px;line-height:1.15;font-weight:700;font-stretch:85%}h2+.m{margin-top:6px}
header{border-bottom:1px solid #d6d6ce}
.bar{max-width:1200px;margin:0 auto;padding:8px 20px;display:flex;flex-wrap:wrap;align-items:center;gap:4px 24px}
.logo{display:grid;place-items:center;width:32px;height:32px;border-radius:3px;background:#d4f53c;font-weight:800;font-size:20px}
.brand{display:flex;align-items:center;gap:10px;font-weight:700}nav{display:flex;flex-wrap:wrap;gap:4px}
.day{margin-left:auto;font-size:14px;text-align:right}.day span{color:#5c5d62}
main{max-width:1200px;margin:0 auto;padding:32px 20px 64px;display:flex;flex-direction:column;gap:34px}
.top{display:flex;flex-direction:column;gap:14px}.line{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px}
.lead{font-size:18px}.alone{max-width:520px;margin-top:12vh;display:flex;flex-direction:column;gap:16px}
table{border-collapse:separate;border-spacing:0;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;vertical-align:top;border-bottom:1px solid #d6d6ce;padding:11px 14px 11px 0;font-weight:400}
thead th{font-size:13px;font-weight:600;color:#5c5d62;border-bottom:1.5px solid #121212;padding-block:6px}
th:last-child,td:last-child{padding-right:0}
.b{display:inline-flex;align-items:center;min-height:44px;padding:8px 14px;border:1.5px solid transparent;border-radius:3px;background:#e4e4dd;color:#121212;font-weight:600;font-size:15px;text-decoration:none;cursor:pointer}
.b:hover{background:#121212;color:#f7f7f4}.b.mark,nav .b[aria-current]{background:#d4f53c}.b.mark:hover,nav .b[aria-current]:hover{background:#121212;color:#d4f53c}
.b.clear{background:transparent}.b.clear:hover{background:#121212}
.b.loss{background:#f3dcd8;color:#8f1c13}.b.loss:hover,.b.stop{background:#b8261a;color:#fff}.b.stop:hover{background:#8f1c13}
label{display:block;font-weight:600}label+input{margin-top:6px}
input:not([type=radio]){width:100%;min-height:44px;padding:8px 10px;border:1.5px solid #66676c;border-radius:3px;background:#f7f7f4;color:#121212;font-size:16px}
.pick{display:flex;flex-wrap:wrap;gap:6px;border:0;margin:0;padding:0}.pick label{position:relative}.pick input{position:absolute;opacity:0;inset:0;width:100%;height:100%;margin:0;cursor:pointer}
.when{border:0;margin:0;padding:0}.when legend{font-weight:600;padding:0}.when label{display:flex;gap:10px;font-weight:400;padding:8px 0;cursor:pointer}.when input{width:20px;height:20px;margin:2px 0 0;flex:none;accent-color:#121212}.when .from{padding:0 0 10px 30px;max-width:230px}.when .from input{width:100%;height:44px;margin-top:6px}.when .from label{display:block;font-weight:600;padding:0}h3{margin:0;font-size:17px}
.when small{display:block;font-size:14px;color:#5c5d62}
.pick .b{pointer-events:none}.pick input:checked+.b{background:#d4f53c}.pick input:focus-visible+.b{outline:2px solid #0b57d0;outline-offset:2px}
.sizes{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:8px}.sizes .b{display:block;padding:12px 14px;height:100%}.sizes big{display:block;font-size:20px}.sizes small{display:block;font-weight:400;font-size:14px}
.s{border-top:1.5px solid #121212;padding-top:16px;display:flex;flex-wrap:wrap;gap:14px 32px}.s>:first-child{flex:1 1 200px}.s>:last-child{flex:999 1 620px;min-width:0}
.row{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 20px;padding:9px 0;border-bottom:1px solid #d6d6ce}.row>:first-child{flex:1 1 200px;min-width:0;overflow-wrap:anywhere}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:18px 24px}.facts{display:flex;flex-wrap:wrap;gap:12px 40px;font-variant-numeric:tabular-nums}.facts b{display:block;font-size:22px}
.m{color:#5c5d62;font-size:14px;font-weight:400}.c{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:14px;overflow-wrap:anywhere}
.ok{color:#17773a;font-weight:600}.warn{color:#8a5a00;font-weight:600}.bad{color:#8f1c13;font-weight:600}.idle{color:#3f4044;font-weight:600}
.note{border-left:6px solid #17773a;background:#efefea;padding:12px 14px}.note.bad{border-color:#b8261a}
.pools{display:flex;gap:2px;align-items:end}.pools>div{min-width:0}.pools b{display:block;font-size:13px;line-height:1.2;margin-bottom:4px}.pools>:last-child b{text-align:right}.pools i{display:block;height:72px;background:#c6c7bd}.pools>:last-child i{background:#e4e4dd}.pools i i{background:#121212!important}
.use{height:8px;background:#e4e4dd;margin:5px 0}.use i{display:block;height:8px;background:#121212}.use .warn{background:#8a5a00}.use .bad{background:#b8261a}
.chart{border-top:1px solid #d6d6ce;min-height:160px}.chart a{color:inherit;text-decoration:none}.chart a:hover .on{background:#0b57d0}.bars .no,.dot.no{background:#b8261a}.dot{display:inline-block;width:12px;height:12px;vertical-align:-1px;margin-left:8px}.dot.on{background:#121212;margin-left:0}.by{gap:6px}.by .b[aria-current]{background:#d4f53c}
.bars{display:grid;gap:3px;align-items:end;font-size:13px;color:#3f4044;font-variant-numeric:tabular-nums}.bars i{display:block;background:#a9aaa0}.bars .on{background:#121212}.bars .full{background:#b8261a}.bars span{display:block;height:20px;white-space:nowrap}
.key{display:block;background:#d4f53c;padding:14px;border-radius:3px;font-size:16px}pre{margin:8px 0 0;background:#efefea;padding:14px;white-space:pre-wrap}
.buttons{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px}dialog .buttons{justify-content:flex-end}
dialog{width:calc(100% - 40px);max-width:480px;border:0;border-radius:3px;background:#f7f7f4;color:#121212;padding:24px}dialog::backdrop{background:rgba(18,18,18,.55)}dialog form{display:flex;flex-direction:column;gap:14px}dialog h2{font-size:26px}
summary{cursor:pointer;font-weight:600;text-decoration:underline;text-underline-offset:3px;min-height:44px;display:flex;align-items:center}
@media(max-width:600px){nav{gap:0}nav .b{padding-inline:9px}h1{font-size:36px}.wide{overflow-x:auto}th,td{padding-right:10px}}
`;

// Opens the "are you sure" boxes, copies, and drops a sent form from the history so a reload cannot send it again.
const SCRIPT = `
const open = (id) => { const box = document.getElementById(id); box?.showModal(); (box?.querySelector('[aria-invalid]') ?? box?.querySelector('[data-stay]'))?.focus(); };
for (const button of document.querySelectorAll('[data-open]')) button.addEventListener('click', () => open(button.dataset.open));
for (const button of document.querySelectorAll('[data-stay]')) button.addEventListener('click', () => button.closest('dialog').close());
for (const button of document.querySelectorAll('[data-copy]')) button.addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).textContent); button.textContent = 'Copied'; }
  catch { button.textContent = 'Not copied: select it yourself'; }
});
for (const form of document.forms) form.addEventListener('submit', (event) => { if (form.dataset.sent) event.preventDefault(); form.dataset.sent = 1; });
// Choosing a first day means "from a later day".
document.getElementById('from')?.addEventListener('input', () => { document.querySelector('input[name=start][value=later]').checked = true; });
const start = document.body.dataset;
if (start.ask) open(start.ask);
if (start.path) history.replaceState(null, '', start.path);
`;

const TABS = [["/", "Today"], ["/apps", "Apps"], ["/analytics", "Analytics"], ["/limits", "Limits"], ["/data", "Data"], ["/switches", "Switches"], ["/changes", "Changes"]];

/** `ask`: the box to open at once. `path`: the address to show, when a form's answer is not at its own. */
export function page({ title, tab, now, body }) {
	const next = now && startOf(dayOf(now)) + DAY;
	const header = now && html`<header><div class="bar"><div class="brand"><span class="logo" aria-hidden="true">R</span>Rone Arena admin</div>
<nav aria-label="Admin">${TABS.map(([path, name]) => html`<a class="b clear" href="${path}"${path === tab ? html` aria-current="page"` : ""}>${name}</a>`)}</nav>
<div class="day"><b>Now ${when(now)}</b><br><span>New day in ${length(next - now)}, at 00:00 UTC</span></div>
<a class="b clear" href="/cdn-cgi/access/logout">Sign out</a></div></header>`;
	const { ask = "", path = "" } = body.start ?? {};
	return html`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${title} · Rone Arena admin</title>
<link rel="icon" href="data:,"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&family=IBM+Plex+Mono:wght@400;600&display=swap"><style>${new Html(CSS)}</style></head>
<body data-ask="${ask}" data-path="${path}">${header}<main>${body}</main><script nonce="NONCE">${new Html(SCRIPT)}</script></body></html>`;
}

/** Page content that opens a box at once or shows another address. */
export const starting = (body, start) => Object.assign(body, { start });
