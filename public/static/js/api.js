/*
 * Every API call the site's scripts make goes through ArenaApi.request(url, init), and is sent to the base in
 * data-api-base: the public address, or the local server under DEBUG. Pages are plain files, so nothing else knows it.
 */
(() => {
	const base = String(document.currentScript?.dataset.apiBase || `${window.location.origin}/api`).replace(/\/+$/, "");

	/** Same as fetch(url, init), for a full address or a path on this site; resolves to { response, host }. */
	async function request(url, init = {}) {
		const target = new URL(String(url), base);
		return { response: await fetch(target, init), host: target.host };
	}

	window.ArenaApi = { request, primary: base };
})();
