/** Error answers in the same shape as the app's own, and the CORS headers every API answer carries. */

export const CORS = {
	"access-control-allow-origin": "*",
	"access-control-expose-headers": "ETag, Retry-After, X-Rone-Fetched-At, X-RateLimit-Limit, X-RateLimit-Remaining",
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
