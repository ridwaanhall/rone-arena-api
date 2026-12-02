/*
 * The one question this site asks: may Google Analytics count your visit?
 * Nothing from Google loads until the answer is "Allow"; "Don't allow" is the
 * same size and weight, and "Analytics settings" in the footer asks again.
 * A browser sending Global Privacy Control is never asked and never measured.
 * Loaded only on the production host (data-ga-id on this script tag).
 */
(function () {
	"use strict";
	var script = document.currentScript;
	var GA_ID = script && script.getAttribute("data-ga-id");
	if (!GA_ID) return;
	var KEY = "arena-analytics";
	var loaded = false;

	function read() {
		try {
			var v = localStorage.getItem(KEY);
			return v === "granted" || v === "denied" ? v : null;
		} catch (e) {
			return null;
		}
	}
	function write(v) {
		try {
			localStorage.setItem(KEY, v);
		} catch (e) {
			/* Storage blocked: the answer lasts for this page only. */
		}
	}
	function saysNo() {
		return navigator.globalPrivacyControl === true;
	}

	function load() {
		if (loaded) return;
		loaded = true;
		window.dataLayer = window.dataLayer || [];
		window.gtag = function () {
			window.dataLayer.push(arguments);
		};
		/* Consent mode: measurement only, never advertising, whatever the tag is later set to do. */
		window.gtag("consent", "default", {
			analytics_storage: "granted",
			ad_storage: "denied",
			ad_user_data: "denied",
			ad_personalization: "denied",
		});
		window.gtag("js", new Date());
		/* cookie_domain "none": the cookies stay on this host, not on rone.dev or its other subdomains. */
		window.gtag("config", GA_ID, { cookie_domain: "none", allow_google_signals: false });
		var s = document.createElement("script");
		s.async = true;
		s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(GA_ID);
		document.head.appendChild(s);
	}

	function clearCookies() {
		document.cookie.split(";").forEach(function (part) {
			var name = part.split("=")[0].trim();
			if (name === "_ga" || name.indexOf("_ga_") === 0) {
				document.cookie = name + "=; Max-Age=0; path=/";
				document.cookie = name + "=; Max-Age=0; path=/; domain=." + location.hostname.split(".").slice(-2).join(".");
			}
		});
	}

	var bar = null;
	function close() {
		if (bar) bar.hidden = true;
	}
	function answer(choice) {
		var before = read();
		write(choice);
		close();
		if (choice === "granted") load();
		else {
			clearCookies();
			if (before === "granted" || loaded) location.reload();
		}
	}
	/* focus: only when the visitor opened it from the footer, never on arrival (no answer pre-selected). */
	function ask(focus) {
		bar = bar || document.querySelector("[data-consent]");
		if (!bar) return;
		bar.hidden = false;
		if (focus === true) bar.querySelector("button").focus({ preventScroll: true });
	}

	function start() {
		bar = document.querySelector("[data-consent]");
		if (bar) {
			bar.querySelector("[data-consent-deny]").addEventListener("click", function () { answer("denied"); });
			bar.querySelector("[data-consent-allow]").addEventListener("click", function () { answer("granted"); });
			bar.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
		}
		document.querySelectorAll("[data-consent-open]").forEach(function (b) {
			b.hidden = false;
			b.addEventListener("click", function () { ask(true); });
		});
		var choice = read();
		if (choice === "granted" && !saysNo()) load();
		else if (choice === null && !saysNo()) ask(false);
	}

	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
	else start();
})();
