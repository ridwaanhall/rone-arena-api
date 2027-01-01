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

// The dark theme of arena.rone.dev: these are the same tokens as in public/static/css/arena.css (a test compares them).
const CSS = `
:root{color-scheme:dark;--paper:#121310;--paper-2:#1b1c18;--paper-3:#26271f;--ink:#ecece5;--ink-2:#bdbeb6;--ink-3:#8f9088;--rule:#2f302a;--mark:#d4f53c;--mark-ink:#121212;--win:#56c27a;--loss:#ff7a6b;--caution:#e0b050;--info:#7fb0ff;--page:1200px;--gutter:20px}
@media(min-width:768px){:root{--gutter:32px}}@media(min-width:1440px){:root{--page:1320px;--gutter:40px}}@media(min-width:1920px){html{font-size:106.25%}:root{--page:1480px;--gutter:48px}}
html{scroll-padding-top:76px}body{margin:0;background:var(--paper);color:var(--ink);font:1rem/1.55 Archivo,ui-sans-serif,system-ui,sans-serif;-webkit-font-smoothing:antialiased}
*{box-sizing:border-box}a{color:inherit;text-underline-offset:3px}p{margin:0}button,input{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px}::selection{background:var(--mark);color:var(--mark-ink)}.key::selection,.key ::selection,.mark::selection{background:var(--mark-ink);color:var(--mark)}
h1,h2,h3{margin:0;font-weight:800;font-variation-settings:"wdth" 72;line-height:1.02;letter-spacing:-.005em;text-wrap:balance;overflow-wrap:anywhere}
h1{font-size:2.75rem}h2{font-size:1.5rem}h3{font-size:1.1875rem}h2+.m{margin-top:6px}
header{position:sticky;top:0;z-index:40;border-bottom:1.5px solid var(--ink);background:var(--paper)}
.bar{max-width:var(--page);margin:0 auto;padding-inline:var(--gutter);display:flex;align-items:center;gap:12px;min-height:56px}
.wordmark{font-weight:900;font-variation-settings:"wdth" 62;font-size:1.5rem;line-height:1;text-transform:uppercase;text-decoration:none;white-space:nowrap}.wordmark span{font-weight:400}
header nav{display:flex;gap:20px;margin-left:14px}header nav a{flex:none;padding-block:4px;border-bottom:3px solid transparent;color:var(--ink-2);font-size:.9375rem;font-weight:600;text-decoration:none}header nav a:hover{color:var(--ink)}header nav a[aria-current]{color:var(--ink);border-color:var(--mark)}
.day{margin-left:auto;font-size:.8125rem;line-height:1.35;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.day span{color:var(--ink-3)}
.out{display:flex;gap:6px}.out a{display:inline-flex;align-items:center;min-height:34px;padding:0 10px;border:1px solid var(--rule);border-radius:3px;font-size:.875rem;font-weight:600;text-decoration:none;white-space:nowrap}.out a:hover{background:var(--paper-2);border-color:var(--ink-3)}
@media(max-width:1279px){html{scroll-padding-top:112px}.bar{flex-wrap:wrap;padding-top:10px;row-gap:4px}header nav{order:9;width:100%;margin:0;overflow-x:auto;scrollbar-width:none}header nav a{padding-block:9px 7px}}
@media(max-width:700px){html{scroll-padding-top:16px}header{position:static}.day{order:8;width:100%;margin:0;text-align:left;white-space:normal;font-size:.75rem}.day br{display:none}.out{margin-left:auto}}
@media(max-width:420px){.wordmark{font-size:1.25rem}.out a{padding-inline:8px;font-size:.8125rem}}
main{max-width:var(--page);margin:0 auto;padding:36px var(--gutter) 72px;display:flex;flex-direction:column;gap:34px}
.top{display:flex;flex-direction:column;gap:14px}.line{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px}
.lead{font-size:18px}.alone{max-width:520px;margin-top:12vh;display:flex;flex-direction:column;gap:16px}
table{border-collapse:separate;border-spacing:0;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;vertical-align:top;border-bottom:1px solid var(--rule);padding:11px 14px 11px 0;font-weight:400}
thead th{font-size:13px;font-weight:600;color:var(--ink-3);border-bottom:1.5px solid var(--ink);padding-block:6px}
th:last-child,td:last-child{padding-right:0}
.coverage{table-layout:fixed;overflow-wrap:anywhere}.coverage summary{cursor:pointer;font-size:14px;text-decoration:underline;text-underline-offset:3px}.coverage time{font-variant-numeric:tabular-nums}
@media(max-width:600px){.coverage{font-size:14px}.coverage .m,.coverage summary,.coverage .c{font-size:13px}}
.b{display:inline-flex;align-items:center;min-height:44px;padding:8px 14px;border:1.5px solid transparent;border-radius:3px;background:var(--paper-3);color:var(--ink);font-weight:600;font-size:15px;text-decoration:none;cursor:pointer}
.b:hover{background:var(--ink);color:var(--paper)}.b.mark{background:var(--mark);border-color:var(--mark);color:var(--mark-ink)}.b.mark:hover{background:var(--mark-ink);color:var(--mark)}
.b.clear{background:transparent}.b.clear:hover{background:var(--paper-2);color:var(--ink)}
.b.loss{background:color-mix(in srgb,var(--loss) 14%,transparent);color:var(--loss)}.b.loss:hover,.b.stop{background:var(--loss);color:var(--paper)}.b.stop:hover{background:var(--ink)}
label{display:block;font-weight:600}label+input{margin-top:6px}
input:not([type=radio]){width:100%;min-height:44px;padding:8px 10px;border:1.5px solid var(--ink-3);border-radius:3px;background:var(--paper);color:var(--ink);font-size:16px}
.pick{display:flex;flex-wrap:wrap;gap:6px;border:0;margin:0;padding:0}.pick label{position:relative}.pick input{position:absolute;opacity:0;inset:0;width:100%;height:100%;margin:0;cursor:pointer}
.when{border:0;margin:0;padding:0}.when legend{font-weight:600;padding:0}.when label{display:flex;gap:10px;font-weight:400;padding:8px 0;cursor:pointer}.when input{width:20px;height:20px;margin:2px 0 0;flex:none;accent-color:var(--mark)}.when .from{padding:0 0 10px 30px;max-width:230px}.when .from input{width:100%;height:44px;margin-top:6px}.when .from label{display:block;font-weight:600;padding:0}
.when small{display:block;font-size:14px;color:var(--ink-3)}
.pick .b{pointer-events:none}.pick input:checked+.b{background:var(--mark);color:var(--mark-ink)}.pick input:focus-visible+.b{outline:2px solid var(--ink);outline-offset:2px}
.sizes{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:8px}.sizes .b{display:block;padding:12px 14px;height:100%}.sizes big{display:block;font-size:20px}.sizes small{display:block;font-weight:400;font-size:14px}
.s{border-top:1.5px solid var(--ink);padding-top:16px;display:flex;flex-wrap:wrap;gap:14px 32px}.s>:first-child{flex:1 1 200px}.s>:last-child{flex:999 1 620px;min-width:0}
.row{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 20px;padding:9px 0;border-bottom:1px solid var(--rule)}.row>:first-child{flex:1 1 200px;min-width:0;overflow-wrap:anywhere}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:18px 24px}.facts{display:flex;flex-wrap:wrap;gap:12px 40px;font-variant-numeric:tabular-nums}.facts b{display:block;font-size:22px}
.m{color:var(--ink-3);font-size:14px;font-weight:400}.c{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:14px;overflow-wrap:anywhere}
.ok{color:var(--win);font-weight:600}.warn{color:var(--caution);font-weight:600}.bad{color:var(--loss);font-weight:600}.idle{color:var(--ink-2);font-weight:600}
.note{border-left:6px solid var(--win);background:var(--paper-2);padding:12px 14px}.note.bad{border-color:var(--loss)}
.pools{display:flex;gap:2px;align-items:end}.pools>div{min-width:0}.pools b{display:block;font-size:13px;line-height:1.2;margin-bottom:4px}.pools>:last-child b{text-align:right}.pools i{display:block;height:72px;background:#45463c}.pools>:last-child i{background:var(--paper-3)}.pools i i{background:var(--ink)!important}
.use{height:8px;background:var(--paper-3);margin:5px 0}.use i{display:block;height:8px;background:var(--ink)}.use .warn{background:var(--caution)}.use .bad{background:var(--loss)}
.chart{border-top:1px solid var(--rule);min-height:160px}.chart a{color:inherit;text-decoration:none}.chart a:hover .on{background:var(--info)}.bars .no,.dot.no{background:var(--loss)}.dot{display:inline-block;width:12px;height:12px;vertical-align:-1px;margin-left:8px}.dot.on{background:var(--ink);margin-left:0}.by{display:flex;flex-wrap:wrap;gap:6px}.by .b[aria-current]{background:var(--mark);color:var(--mark-ink)}
.bars{overflow-x:clip;display:grid;gap:3px;align-items:end;font-size:13px;color:var(--ink-2);font-variant-numeric:tabular-nums}.bars i{display:block;background:#5b5c51}.bars .on{background:var(--ink)}.bars .full{background:var(--loss)}.bars span{display:block;height:20px;white-space:nowrap}
.key{display:block;background:var(--mark);color:var(--mark-ink);padding:14px;border-radius:3px;font-size:16px}pre{margin:8px 0 0;background:var(--paper-2);padding:14px;white-space:pre-wrap}
.buttons{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px}dialog .buttons{justify-content:flex-end}
dialog{width:calc(100% - 40px);max-width:480px;border:1px solid var(--ink-3);border-radius:3px;background:var(--paper);color:var(--ink);padding:24px}dialog::backdrop{background:rgba(0,0,0,.7)}dialog form{display:flex;flex-direction:column;gap:14px}dialog h2{font-size:1.75rem}
summary{cursor:pointer;font-weight:600;text-decoration:underline;text-underline-offset:3px;min-height:44px;display:flex;align-items:center}
@media(max-width:600px){.pools b{font-size:11px;font-variation-settings:"wdth" 72}h1{font-size:2.25rem}.wide{overflow-x:auto}th,td{padding-right:10px}}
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
// The key is asked for on the click and goes straight to the clipboard: the page never holds it. Safari wants the promise itself.
for (const button of document.querySelectorAll('[data-key]')) button.addEventListener('click', async () => {
  const key = fetch(button.dataset.from, { method: 'POST', body: new URLSearchParams({ tail: button.dataset.key }) }).then(async (answer) => {
    if (!answer.ok || answer.redirected) throw new Error();
    return new Blob([await answer.text()], { type: 'text/plain' });
  });
  try { await navigator.clipboard.write([new ClipboardItem({ 'text/plain': key })]); button.textContent = 'Copied'; }
  catch { button.textContent = 'Not copied: reload and try again'; }
  setTimeout(() => { button.textContent = 'Copy key'; }, 4000);
});
for (const form of document.forms) form.addEventListener('submit', (event) => { if (form.dataset.sent) event.preventDefault(); form.dataset.sent = 1; });
// Choosing a first day means "from a later day".
document.getElementById('from')?.addEventListener('input', () => { document.querySelector('input[name=start][value=later]').checked = true; });
const start = document.body.dataset;
if (start.ask) open(start.ask);
// Not on a page opened normally: its own address holds the chart's view.
if (start.path && (location.pathname !== start.path || location.search.startsWith('?done='))) history.replaceState(null, '', start.path);
`;

const TABS = [["/", "Today"], ["/apps", "Apps"], ["/analytics", "Analytics"], ["/limits", "Limits"], ["/data", "Data"], ["/switches", "Switches"], ["/changes", "Changes"]];

/** `ask`: the box to open at once. `path`: the address to show, when a form's answer is not at its own. */
export function page({ title, tab, now, body }) {
	const next = now && startOf(dayOf(now)) + DAY;
	const header = now && html`<header><div class="bar"><a class="wordmark" href="/">Rone Arena <span>admin</span></a>
<nav aria-label="Admin">${TABS.map(([path, name]) => html`<a href="${path}"${path === tab ? html` aria-current="page"` : ""}>${name}</a>`)}</nav>
<div class="day"><b>Now ${when(now)}</b><br> <span>New day in ${length(next - now)}, at 00:00 UTC</span></div>
<div class="out"><a href="https://arena.rone.dev/" target="_blank" rel="noopener noreferrer">Open site</a><a href="/cdn-cgi/access/logout">Sign out</a></div></div></header>`;
	const { ask = "", path = "" } = body.start ?? {};
	return html`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex, nofollow, noarchive"><meta name="theme-color" content="#121310"><title>${title} · Rone Arena admin</title>
<link rel="icon" href="data:,"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&family=IBM+Plex+Mono:wght@400;600&display=swap"><style>${new Html(CSS)}</style></head>
<body data-ask="${ask}" data-path="${path}">${header}<main>${body}</main><script nonce="NONCE">${new Html(SCRIPT)}</script></body></html>`;
}

/** Page content that opens a box at once or shows another address. */
export const starting = (body, start) => Object.assign(body, { start });
