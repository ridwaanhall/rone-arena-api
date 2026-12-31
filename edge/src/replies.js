/** Error answers in the same shape as the app's own, and the CORS headers every API answer carries. */

export const CORS = {
	"access-control-allow-origin": "*",
	"access-control-expose-headers": "ETag, Retry-After, X-Rone-Fetched-At, X-RateLimit-Limit, X-RateLimit-Remaining, X-RateLimit-Reset",
};

const SUPPORT = { livechat: "https://ridwaanhall.com/guestbook/", contact: "https://ridwaanhall.com/contact/" };

export function problem(status, code, message, details = null, headers = {}) {
	const body = { status: "error", code, message, timestamp: new Date().toISOString(), support: SUPPORT, details };
	return Response.json(body, { status, headers: { ...CORS, "cache-control": "private, no-store", ...headers } });
}

export function preflight(request) {
	return new Response(null, {
		status: 204,
		headers: {
			...CORS,
			"access-control-allow-methods": "GET, HEAD, POST, OPTIONS",
			"access-control-allow-headers": request.headers.get("access-control-request-headers") || "X-API-Key, Content-Type",
			// A preflight counts as a request of the Worker, so browsers keep it as long as they allow.
			"access-control-max-age": "86400",
			vary: "Access-Control-Request-Headers",
		},
	});
}

/** When maintenance is expected to be over. Without a time, or once it has passed, only "soon". */
export function backAt(until, now) {
	if (!until || until <= now) return { text: "It will be back soon.", at: null, wait: "600" };
	const show = (hours) => new Date(until + hours * 3_600_000).toUTCString().slice(5, 22);
	return { text: `Expected back: ${show(7)} WIB (${show(0)} UTC).`, at: new Date(until).toISOString().replace(".000", ""), wait: String(Math.ceil((until - now) / 1000)) };
}

export const maintenancePage = (until, now) => new Response(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Under maintenance · Rone Arena</title>
<style>body{margin:0;background:#f7f7f4;color:#121212;font:18px/1.5 ui-sans-serif,system-ui,sans-serif}main{max-width:560px;margin:16vh auto 0;padding:0 20px}h1{font-size:38px;line-height:1.1;margin:0 0 14px}span{background:#d4f53c}@media(prefers-color-scheme:dark){body{background:#121212;color:#f7f7f4}span{color:#121212}a{color:inherit}}</style>
<main><h1><span>Under maintenance</span></h1><p>Rone Arena is being worked on.</p><p><b>${backAt(until, now).text}</b></p><p>The <a href="/docs">docs</a> are still open.</p></main></html>`, {
	status: 503,
	headers: { "content-type": "text/html; charset=utf-8", "cache-control": "private, no-store", "retry-after": backAt(until, now).wait },
});
