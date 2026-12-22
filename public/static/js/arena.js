/*
 * Rone Arena: site-wide behaviour shared by every page.
 *   - theme toggle (system / light / dark, remembered per browser)
 *   - the support bar that slides away on scroll down and back on scroll up
 *   - the contents bar and list that follow the section being read on long pages
 *   - mobile navigation drawer and the endpoint search box ("/" or Ctrl K)
 *   - home page code samples, release filters, footer service status
 *   - player session: JWT cache, navbar state, sign-in / sign-out modals
 *   - copy-to-clipboard buttons and the GitHub star count
 * Exposes window.ArenaWebAuth for page scripts (the playground).
 */
(() => {
	const AUTH_KEY = "arena_user_auth";
	const USER_INFO_KEY = "arena_user_info";
	const THEME_KEY = "arena_theme";
	const AUTH_TTL_MS = 24 * 60 * 60 * 1000;
	const FALLBACK_AVATAR =
		"data:image/svg+xml;utf8," +
		encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" fill="#8a8f9a"/><circle cx="20" cy="16" r="7" fill="#fff" opacity=".85"/><path d="M6 38a14 14 0 0 1 28 0" fill="#fff" opacity=".85"/></svg>');

	const $ = (id) => document.getElementById(id);

	const storage = {
		get(key) {
			try {
				return localStorage.getItem(key);
			} catch {
				return null;
			}
		},
		set(key, value) {
			try {
				localStorage.setItem(key, value);
			} catch {
				/* storage unavailable */
			}
		},
		remove(key) {
			try {
				localStorage.removeItem(key);
			} catch {
				/* storage unavailable */
			}
		},
	};

	// One-time migration from the pre-rebrand storage keys so signed-in
	// visitors are not logged out by the rename. Safe to delete later.
	for (const [legacyKey, currentKey] of [["mlbb_user_auth", AUTH_KEY], ["mlbb_user_info", USER_INFO_KEY]]) {
		const legacyValue = storage.get(legacyKey);
		if (legacyValue !== null && storage.get(currentKey) === null) {
			storage.set(currentKey, legacyValue);
		}
		if (legacyValue !== null) {
			storage.remove(legacyKey);
		}
	}

	function parseJson(value) {
		try {
			return JSON.parse(value);
		} catch {
			return null;
		}
	}

	async function copyText(value) {
		const text = String(value || "");
		if (!text) {
			return false;
		}
		try {
			if (navigator.clipboard && window.isSecureContext) {
				await navigator.clipboard.writeText(text);
				return true;
			}
		} catch {
			/* fall back below */
		}
		const temp = document.createElement("textarea");
		temp.value = text;
		temp.style.position = "fixed";
		temp.style.left = "-9999px";
		document.body.appendChild(temp);
		temp.select();
		const success = document.execCommand("copy");
		temp.remove();
		return success;
	}

	/** Swap a button's label briefly (e.g. "Copied"), then restore it. */
	function flashLabel(button, text, ms = 1400) {
		const label = button.querySelector("[data-label]") || button;
		if (!label.dataset.original) {
			label.dataset.original = label.textContent;
		}
		label.textContent = text;
		clearTimeout(label.__flashTimer);
		label.__flashTimer = setTimeout(() => {
			label.textContent = label.dataset.original;
		}, ms);
	}

	// ------------------------------------------------------------------ theme

	function currentTheme() {
		const explicit = document.documentElement.dataset.theme;
		if (explicit === "light" || explicit === "dark") {
			return explicit;
		}
		return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
	}

	// The masthead icon button (laptop and up) and the drawer entry (below that).
	function nameThemeButtons() {
		const label = currentTheme() === "dark" ? "Switch to light theme" : "Switch to dark theme";
		document.querySelectorAll(".theme-button").forEach((button) => {
			button.setAttribute("aria-label", label);
			button.title = label;
		});
	}
	document.querySelectorAll("[data-theme-toggle]").forEach((toggle) => {
		toggle.addEventListener("click", () => {
			const next = currentTheme() === "dark" ? "light" : "dark";
			document.documentElement.dataset.theme = next;
			storage.set(THEME_KEY, next);
			nameThemeButtons();
		});
	});
	nameThemeButtons();

	// ------------------------------------------------------------ nav drawer

	const navToggle = $("nav-toggle");
	const navDrawer = $("nav-drawer");
	navToggle?.addEventListener("click", () => {
		const open = navDrawer?.classList.toggle("hidden") === false;
		navToggle.setAttribute("aria-expanded", String(open));
		navToggle.textContent = open ? "Close" : "Menu";
	});

	// ------------------------------------------------------------ support bar

	// The support bar, top bar and section tabs are one sticky block. Scrolling down slides the bar out of view;
	// any scroll up, the top of the page, or keyboard focus inside the block brings it back.
	const chrome = document.querySelector("[data-chrome]");
	const supportBar = chrome?.querySelector(".support-bar");
	if (chrome && supportBar) {
		let lastY = 0;
		let travel = 0;
		const measure = () => document.documentElement.style.setProperty("--bar-h", `${supportBar.offsetHeight}px`);
		const root = document.documentElement;
		const setBarHidden = (hide) => {
			chrome.classList.toggle("is-bar-hidden", hide);
			// Side columns stick below the header; while the bar is on screen they stick below it too.
			root.style.setProperty("--bar-shown", hide ? "0px" : `${supportBar.offsetHeight}px`);
		};
		measure();
		setBarHidden(false);
		chrome.classList.add("is-live");
		window.addEventListener("resize", measure, { passive: true });
		window.addEventListener("scroll", () => {
			const y = Math.max(0, window.scrollY);
			const delta = y - lastY;
			lastY = y;
			if (delta === 0) return;
			if (delta > 0 !== travel > 0) travel = 0;
			travel += delta;
			if (y <= 4 || travel < -12) setBarHidden(false);
			else if (travel > 24 && y > supportBar.offsetHeight + 8) setBarHidden(true);
		}, { passive: true });
		chrome.addEventListener("focusin", () => setBarHidden(false));
	}

	// ----------------------------------------------------------------- search

	// The endpoint list is fetched the first time the box opens, never on page load.
	const searchDialog = $("search-dialog");
	const searchInput = $("search-input");
	const searchResults = $("search-results");
	let searchIndex = null;
	let searchShown = [];
	let searchActive = 0;

	function searchMessage(text) {
		const line = document.createElement("p");
		line.className = "palette-message";
		line.textContent = text;
		searchResults.replaceChildren(line);
	}

	function drawSearch() {
		if (!searchIndex) return;
		const words = searchInput.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
		searchShown = searchIndex.filter((item) => words.every((word) => `${item.name} ${item.path} ${item.group}`.toLowerCase().includes(word))).slice(0, 20);
		searchActive = Math.min(searchActive, Math.max(0, searchShown.length - 1));
		if (!searchShown.length) {
			searchInput.removeAttribute("aria-activedescendant");
			searchMessage("No endpoint matches. Try a word like counters, or a league like ph.");
			return;
		}
		const rows = searchShown.map((item, index) => {
			const link = document.createElement("a");
			link.href = item.url;
			link.id = `search-result-${index}`;
			link.setAttribute("role", "option");
			link.setAttribute("aria-selected", String(index === searchActive));
			const method = document.createElement("span");
			method.className = `method method--${item.method.toLowerCase()}`;
			method.textContent = item.method;
			const text = document.createElement("span");
			const name = document.createElement("strong");
			name.textContent = item.name;
			const path = document.createElement("code");
			path.textContent = item.path;
			text.append(name, path);
			const group = document.createElement("span");
			group.className = "palette-group";
			group.textContent = item.group;
			link.append(method, text, group);
			return link;
		});
		searchResults.replaceChildren(...rows);
		searchInput.setAttribute("aria-activedescendant", `search-result-${searchActive}`);
		rows[searchActive].scrollIntoView({ block: "nearest" });
	}

	async function openSearch() {
		if (!searchDialog || searchDialog.open) return;
		searchInput.value = "";
		searchActive = 0;
		searchDialog.showModal();
		searchInput.focus();
		if (!searchIndex) {
			searchMessage("Loading the endpoints...");
			try {
				const response = await fetch("/search-index.json");
				if (!response.ok) throw new Error(String(response.status));
				searchIndex = await response.json();
			} catch {
				searchMessage("Could not load the endpoint list. Close this and try again.");
				return;
			}
		}
		drawSearch();
	}

	document.querySelectorAll("[data-open-search]").forEach((button) => button.addEventListener("click", openSearch));
	searchInput?.addEventListener("input", () => {
		searchActive = 0;
		drawSearch();
	});
	searchInput?.addEventListener("keydown", (event) => {
		if (event.key === "ArrowDown" || event.key === "ArrowUp") {
			event.preventDefault();
			const step = event.key === "ArrowDown" ? 1 : -1;
			searchActive = Math.max(0, Math.min(searchShown.length - 1, searchActive + step));
			drawSearch();
		} else if (event.key === "Enter" && searchShown[searchActive]) {
			event.preventDefault();
			window.location.href = searchShown[searchActive].url;
		}
	});
	searchDialog?.addEventListener("click", (event) => {
		if (event.target === searchDialog) searchDialog.close();
	});
	document.addEventListener("keydown", (event) => {
		const key = event.key.toLowerCase();
		const target = event.target;
		const typing = target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
		const slash = key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey;
		const ctrlK = key === "k" && (event.ctrlKey || event.metaKey);
		if (slash || ctrlK) {
			event.preventDefault();
			openSearch();
		}
	});

	// ----------------------------------------------- code samples and filters

	document.querySelectorAll("[data-samples]").forEach((box) => {
		box.querySelectorAll("[data-sample]").forEach((tab) => {
			tab.addEventListener("click", () => {
				box.querySelectorAll("[data-sample]").forEach((other) => {
					other.classList.toggle("is-active", other === tab);
					other.setAttribute("aria-selected", String(other === tab));
				});
				box.querySelectorAll("[data-sample-panel]").forEach((panel) => {
					panel.classList.toggle("hidden", panel.dataset.samplePanel !== tab.dataset.sample);
				});
			});
		});
	});

	// /whats-new: show one type of change; releases and months with none of it fold away.
	const filterButtons = [...document.querySelectorAll("[data-filter]")];
	filterButtons.forEach((button) => {
		button.addEventListener("click", () => {
			const kind = button.dataset.filter;
			filterButtons.forEach((other) => other.setAttribute("aria-pressed", String(other === button)));
			let shown = 0;
			let month = null;
			let monthHasOne = false;
			const closeMonth = () => month?.classList.toggle("hidden", !monthHasOne);
			document.querySelectorAll("[data-releases] > *").forEach((node) => {
				if (node.hasAttribute("data-month")) {
					closeMonth();
					month = node;
					monthHasOne = false;
				} else if (node.hasAttribute("data-release")) {
					let any = false;
					node.querySelectorAll("[data-kind]").forEach((item) => {
						const match = kind === "all" || item.dataset.kind === kind;
						item.classList.toggle("hidden", !match);
						any ||= match;
					});
					const visible = kind === "all" || any;
					node.classList.toggle("hidden", !visible);
					monthHasOne ||= visible;
					shown += visible ? 1 : 0;
				}
			});
			closeMonth();
			document.querySelector("[data-release-empty]")?.classList.toggle("hidden", shown > 0);
		});
	});

	// Long pages: mark the section being read in the contents list and in the bar under the header. A section is "being read" once its
	// top has passed just under the header; the last one when the page ends. A list item that was clicked stays marked until the reader
	// scrolls on their own, because the last sections can never reach the top.
	const spyLinks = [...document.querySelectorAll("[data-step-link]")];
	const cbar = document.querySelector("[data-cbar]");
	const headerEdge = () => (document.querySelector("[data-chrome]") || document.querySelector(".masthead"))?.getBoundingClientRect().bottom ?? 0;
	// Tell the style sheet how tall the header is below the support bar (top bar, tabs and the contents bar), so a jump to a
	// section lands just under it.
	const measureBar = () => {
		const block = document.querySelector("[data-chrome]");
		const bar = block?.querySelector(".support-bar");
		if (block) document.documentElement.style.setProperty("--head-h", `${block.offsetHeight - (bar?.offsetHeight ?? 0)}px`);
	};
	measureBar();
	window.addEventListener("resize", measureBar, { passive: true });
	if (spyLinks.length) {
		const targets = [...new Set(spyLinks.map((link) => link.hash))].map((hash) => document.getElementById(hash.slice(1))).filter(Boolean);
		const word = cbar?.dataset.word || "Step";
		const barText = cbar?.querySelector("[data-cbar-n]");
		const barTitle = cbar?.querySelector("[data-cbar-t]");
		const barLine = cbar?.querySelector("[data-cbar-prog]");
		let clicked = null;
		let waiting = false;
		const markStep = () => {
			waiting = false;
			const visible = targets.filter((node) => node.offsetParent !== null);
			if (!visible.length) return;
			const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
			const line = headerEdge() + 24;
			let current = clicked && visible.includes(clicked) ? clicked : visible[0];
			if (!clicked || !visible.includes(clicked)) {
				visible.forEach((node) => {
					if (node.getBoundingClientRect().top <= line) current = node;
				});
				if (atEnd) current = visible[visible.length - 1];
			}
			spyLinks.forEach((link) => {
				if (link.hash === `#${current.id}`) link.setAttribute("aria-current", "true");
				else link.removeAttribute("aria-current");
			});
			if (cbar) {
				const link = spyLinks.find((node) => cbar.contains(node) && node.hash === `#${current.id}`);
				if (barText) barText.textContent = `${word} ${visible.indexOf(current) + 1} of ${visible.length}`;
				if (barTitle && link) barTitle.textContent = link.dataset.label || link.textContent.trim();
				const room = document.documentElement.scrollHeight - window.innerHeight;
				if (barLine) barLine.style.transform = `scaleX(${room > 0 ? Math.min(1, window.scrollY / room) : 0})`;
			}
		};
		const queue = () => {
			if (!waiting) {
				waiting = true;
				requestAnimationFrame(markStep);
			}
		};
		window.addEventListener("scroll", queue, { passive: true });
		window.addEventListener("resize", queue, { passive: true });
		["wheel", "touchstart", "keydown"].forEach((name) => window.addEventListener(name, () => {
			clicked = null;
		}, { passive: true }));
		spyLinks.forEach((link) => link.addEventListener("click", () => {
			clicked = document.getElementById(link.hash.slice(1));
			queue();
		}));
		markStep();

		// The bar: tap to open the list, pick a section to go there; Escape, a tap outside or a pick closes it.
		if (cbar) {
			const button = cbar.querySelector(".cbar-btn");
			const sheet = cbar.querySelector(".cbar-sheet");
			const toggle = (open) => {
				sheet.hidden = !open;
				button.setAttribute("aria-expanded", String(open));
			};
			button.addEventListener("click", () => toggle(sheet.hidden));
			sheet.addEventListener("click", (event) => {
				if (event.target.closest("a")) toggle(false);
			});
			document.addEventListener("click", (event) => {
				if (!sheet.hidden && !cbar.contains(event.target)) toggle(false);
			});
			document.addEventListener("keydown", (event) => {
				if (event.key === "Escape" && !sheet.hidden) {
					toggle(false);
					button.focus();
				}
			});
		}
	}

	// Tabs that scroll sideways fade at the edge that has more behind it.
	document.querySelectorAll(".subnav-tabs").forEach((strip) => {
		const update = () => strip.toggleAttribute("data-more", strip.scrollLeft + strip.clientWidth < strip.scrollWidth - 2);
		update();
		strip.addEventListener("scroll", update, { passive: true });
		window.addEventListener("resize", update, { passive: true });
	});

	// On narrow screens the section tabs scroll sideways; keep the current one in view.
	const currentTab = document.querySelector(".subnav-tabs [aria-current='page']");
	if (currentTab) {
		const strip = currentTab.parentElement;
		const left = currentTab.offsetLeft - strip.offsetLeft;
		if (left + currentTab.offsetWidth > strip.clientWidth) strip.scrollLeft = left - 24;
	}

	// --------------------------------------------------------- service status

	// The footer says what /api says; if the scripts had to switch hosts, it says that.
	window.addEventListener("arena:api-fallback", () => {
		document.querySelectorAll("[data-service-status]").forEach((node) => {
			node.dataset.state = "limited";
			node.textContent = "Answering from the other host";
		});
	});

	// ---------------------------------------------------------------- session

	function clearStoredSession() {
		storage.remove(AUTH_KEY);
		storage.remove(USER_INFO_KEY);
	}

	function readAuth() {
		const parsed = parseJson(storage.get(AUTH_KEY));
		if (!parsed) {
			if (storage.get(AUTH_KEY) !== null) {
				clearStoredSession();
			}
			return null;
		}
		if (typeof parsed.jwt !== "string" || typeof parsed.expiresAt !== "number" || Date.now() > parsed.expiresAt) {
			clearStoredSession();
			return null;
		}
		return parsed;
	}

	function readUserInfo(auth) {
		if (!auth) {
			return null;
		}
		const parsed = parseJson(storage.get(USER_INFO_KEY));
		if (!parsed || parsed.expiresAt !== auth.expiresAt || !parsed.data || typeof parsed.data !== "object") {
			storage.remove(USER_INFO_KEY);
			return null;
		}
		return parsed.data;
	}

	function renderNavbarState() {
		const status = $("jwt-status");
		const signInButton = $("user-signin-button");
		const trigger = $("user-menu-trigger");
		const panel = $("user-menu-panel");
		const avatar = $("user-avatar");
		const name = $("user-name");
		const country = $("user-country-inline");
		const roleZone = $("user-role-zone");
		if (!status) {
			return;
		}

		const auth = readAuth();
		if (!auth) {
			status.lastChild.textContent = "Not Signed In";
			signInButton?.classList.remove("hidden");
			trigger?.classList.add("hidden");
			panel?.classList.add("hidden");
			if (roleZone) roleZone.textContent = "-";
			return;
		}

		const remaining = auth.expiresAt - Date.now();
		const hours = Math.floor(remaining / (1000 * 60 * 60));
		const minutes = Math.floor((remaining / (1000 * 60)) % 60);
		status.lastChild.textContent = `Signed in, ${hours}h ${minutes}m left on this JWT`;
		signInButton?.classList.add("hidden");
		trigger?.classList.remove("hidden");

		const info = readUserInfo(auth);
		const displayName = typeof info?.name === "string" && info.name.trim() ? info.name.trim() : "Player";
		const regCountry = typeof info?.reg_country === "string" && info.reg_country.trim() ? info.reg_country.trim() : "";
		const roleId = info?.roleId ?? info?.roleid;
		const zoneId = info?.zoneId ?? info?.zoneid;

		if (avatar) {
			avatar.src = typeof info?.avatar === "string" && info.avatar ? info.avatar : FALLBACK_AVATAR;
			avatar.alt = `${displayName} avatar`;
		}
		if (name) name.textContent = displayName;
		if (country) country.textContent = regCountry ? ` (${regCountry})` : "";
		if (roleZone) {
			roleZone.textContent = roleId != null ? `${roleId} (${zoneId ?? "-"})` : "-";
		}
	}

	function writeAuth(jwt) {
		if (typeof jwt !== "string" || !jwt.trim()) {
			return;
		}
		storage.remove(USER_INFO_KEY);
		storage.set(AUTH_KEY, JSON.stringify({ jwt, expiresAt: Date.now() + AUTH_TTL_MS }));
		renderNavbarState();
	}

	function writeUserInfo(userInfo, expiresAt) {
		if (!userInfo || typeof userInfo !== "object" || typeof expiresAt !== "number") {
			return;
		}
		storage.set(USER_INFO_KEY, JSON.stringify({ data: userInfo, expiresAt }));
		renderNavbarState();
	}

	function clearAuth() {
		clearStoredSession();
		renderNavbarState();
	}

	async function apiFetch(url, init) {
		// Retries on the backup host when this one fails; plain fetch if api.js did not load.
		if (!window.ArenaApi) return fetch(url, init);
		return (await window.ArenaApi.request(url, init)).response;
	}

	async function fetchAndCacheUserInfo() {
		const auth = readAuth();
		if (!auth) {
			return;
		}
		try {
			const response = await apiFetch("/api/user/info", {
				headers: { accept: "application/json", Authorization: `Bearer ${auth.jwt}` },
			});
			if (!response.ok) {
				return;
			}
			const parsed = parseJson(await response.text());
			if (parsed?.data && typeof parsed.data === "object") {
				writeUserInfo(parsed.data, auth.expiresAt);
			}
		} catch {
			// Keep the session even if profile hydration fails.
		}
	}

	window.ArenaWebAuth = { readAuth, readUserInfo, writeAuth, writeUserInfo, clearAuth, renderNavbarState, copyText, flashLabel };

	// ----------------------------------------------------------------- modals

	const modals = {
		signin: $("signin-modal"),
		signout: $("signout-confirm-modal"),
	};

	function openModal(modal, focusTarget) {
		if (!modal) return;
		modal.classList.remove("hidden");
		(focusTarget || modal.querySelector("button, input"))?.focus();
	}

	function closeModal(modal) {
		modal?.classList.add("hidden");
	}

	Object.values(modals).forEach((modal) => {
		modal?.addEventListener("click", (event) => {
			if (event.target === modal) {
				if (modal === modals.signin) closeSignIn();
				else closeModal(modal);
			}
		});
	});


	// Sign in
	const roleInput = $("signin-role-id");
	const zoneInput = $("signin-zone-id");
	const vcInput = $("signin-vc");
	const sendVcButton = $("signin-send-vc");
	const loginButton = $("signin-login");
	const loginBlock = $("signin-login-block");
	const statusLine = $("signin-status");

	function setSignInStatus(text, variant = "default") {
		if (!statusLine) return;
		statusLine.dataset.variant = variant;
		statusLine.textContent = text;
	}

	function toPositiveInt(value) {
		const parsed = Number.parseInt(String(value || "").trim(), 10);
		return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
	}

	function signInPayload() {
		const roleId = toPositiveInt(roleInput?.value);
		const zoneId = toPositiveInt(zoneInput?.value);
		return roleId && zoneId ? { role_id: roleId, zone_id: zoneId } : null;
	}

	// Step 2 (enter the code) stays greyed out until a code has been sent.
	function setCodeStepReady(ready) {
		loginBlock?.classList.toggle("is-waiting", !ready);
		if (vcInput) vcInput.disabled = !ready;
		if (loginButton) loginButton.disabled = !ready;
	}

	function openSignIn() {
		if (!modals.signin) {
			window.location.href = "/docs/user/auth/send-vc";
			return;
		}
		setCodeStepReady(false);
		setSignInStatus("Fill Role ID and Zone ID, then click Send VC.");
		openModal(modals.signin, roleInput);
	}

	function closeSignIn() {
		closeModal(modals.signin);
		setCodeStepReady(false);
		if (vcInput) vcInput.value = "";
		setSignInStatus("");
	}

	async function postJson(url, body) {
		const response = await apiFetch(url, {
			method: "POST",
			headers: { accept: "application/json", "content-type": "application/json" },
			body: JSON.stringify(body),
		});
		const parsed = parseJson(await response.text());
		const code = typeof parsed?.code === "number" ? parsed.code : response.status;
		const message = parsed?.msg || parsed?.message || "No message";
		return { response, parsed, code, message };
	}

	$("user-signin-button")?.addEventListener("click", openSignIn);
	$("signin-cancel")?.addEventListener("click", closeSignIn);

	sendVcButton?.addEventListener("click", async () => {
		const payload = signInPayload();
		if (!payload) {
			setSignInStatus("Role ID and Zone ID must be valid numbers.", "warn");
			return;
		}
		sendVcButton.disabled = true;
		sendVcButton.textContent = "Sending...";
		try {
			const { response, code, message } = await postJson("/api/user/auth/send-vc", payload);
			if (!response.ok || code !== 0) {
				setSignInStatus(`Send VC failed (code: ${code}) - ${message}`, "error");
				return;
			}
			setCodeStepReady(true);
			setSignInStatus("Code sent. Check your in-game mail for the verification code.", "info");
			vcInput?.focus();
		} catch {
			setSignInStatus("Failed to send VC. Please try again.", "error");
		} finally {
			sendVcButton.disabled = false;
			sendVcButton.textContent = "Send VC";
		}
	});

	loginButton?.addEventListener("click", async () => {
		const payload = signInPayload();
		const vc = toPositiveInt(vcInput?.value);
		if (!payload || !vc) {
			setSignInStatus("Role ID, Zone ID, and VC are required for login.", "warn");
			return;
		}
		loginButton.disabled = true;
		loginButton.textContent = "Signing in...";
		try {
			const { response, parsed, code, message } = await postJson("/api/user/auth/login", { ...payload, vc });
			if (!response.ok || code !== 0 || typeof parsed?.data?.jwt !== "string") {
				setSignInStatus(`Sign in failed (code: ${code}) - ${message}`, "error");
				return;
			}
			writeAuth(parsed.data.jwt);
			await fetchAndCacheUserInfo();
			closeSignIn();
		} catch {
			setSignInStatus("Sign in request failed. Please try again.", "error");
		} finally {
			loginButton.disabled = false;
			loginButton.textContent = "Sign In";
		}
	});

	// Sign out
	const signOutConfirm = $("signout-confirm");
	$("signout-cancel")?.addEventListener("click", () => closeModal(modals.signout));
	signOutConfirm?.addEventListener("click", async () => {
		signOutConfirm.disabled = true;
		signOutConfirm.textContent = "Signing out...";
		const auth = readAuth();
		if (auth) {
			try {
				await apiFetch("/api/user/auth/logout", {
					method: "POST",
					headers: { accept: "application/json", Authorization: `Bearer ${auth.jwt}` },
				});
			} catch {
				// Clear the local session even if the upstream logout fails.
			}
		}
		clearAuth();
		closeModal(modals.signout);
		signOutConfirm.textContent = "Sign Out";
		signOutConfirm.disabled = false;
	});

	// ------------------------------------------------------------- user menu

	const menuTrigger = $("user-menu-trigger");
	const menuPanel = $("user-menu-panel");

	function setMenuOpen(open) {
		menuPanel?.classList.toggle("hidden", !open);
		menuTrigger?.setAttribute("aria-expanded", String(open));
	}

	menuTrigger?.addEventListener("click", (event) => {
		event.stopPropagation();
		setMenuOpen(menuPanel?.classList.contains("hidden"));
	});

	document.addEventListener("click", (event) => {
		if (!menuPanel || menuPanel.classList.contains("hidden")) return;
		if (menuPanel.contains(event.target) || menuTrigger?.contains(event.target)) return;
		setMenuOpen(false);
	});

	$("jwt-auth-action")?.addEventListener("click", () => {
		setMenuOpen(false);
		if (readAuth()) {
			openModal(modals.signout, signOutConfirm);
		} else {
			openSignIn();
		}
	});

	const copyJwt = $("jwt-copy-action");
	copyJwt?.addEventListener("click", async () => {
		const auth = readAuth();
		if (!auth) {
			flashLabel(copyJwt, "No JWT", 3000);
			return;
		}
		flashLabel(copyJwt, (await copyText(auth.jwt)) ? "Copied" : "Copy failed", 3000);
	});

	document.addEventListener("keydown", (event) => {
		if (event.key !== "Escape") return;
		setMenuOpen(false);
		if (modals.signin && !modals.signin.classList.contains("hidden")) closeSignIn();
		closeModal(modals.signout);
	});

	// ------------------------------------------------------------- copy buttons

	document.querySelectorAll("[data-copy-command]").forEach((button) => {
		button.addEventListener("click", async () => {
			const ok = await copyText(button.getAttribute("data-copy-command"));
			flashLabel(button, ok ? "Copied" : "Copy failed");
		});
	});

	// Copies the text of another element, for blocks too long to repeat in an attribute.
	document.querySelectorAll("[data-copy-from]").forEach((button) => {
		button.addEventListener("click", async () => {
			const source = $(button.getAttribute("data-copy-from"));
			const ok = source ? await copyText(source.textContent) : false;
			flashLabel(button, ok ? "Copied" : "Copy failed");
		});
	});

	// ------------------------------------------------------------ GitHub stars

	// The star count beside "GitHub", read from GitHub's public API at most once an hour per
	// browser. On any failure the link simply stays "GitHub".
	const starLinks = [...document.querySelectorAll("[data-repo-stars]")];
	if (starLinks.length) {
		const repo = starLinks[0].getAttribute("data-repo-stars");
		const key = `arena_stars:${repo}`;
		const show = (count) => {
			const text = Number(count).toLocaleString("en");
			starLinks.forEach((link) => {
				const node = link.querySelector("[data-stars-count]");
				if (!node) return;
				node.textContent = `★ ${text}`;
				node.hidden = false;
				link.setAttribute("aria-label", `Rone Arena API on GitHub, ${text} stars`);
			});
		};
		let cached = null;
		try {
			cached = JSON.parse(storage.get(key) || "null");
		} catch {
			cached = null;
		}
		if (cached && Date.now() - cached.at < 3600000) show(cached.stars);
		else {
			fetch(`https://api.github.com/repos/${repo}`, { headers: { Accept: "application/vnd.github+json" } })
				.then((response) => (response.ok ? response.json() : Promise.reject()))
				.then((data) => {
					if (typeof data.stargazers_count !== "number") return;
					storage.set(key, JSON.stringify({ stars: data.stargazers_count, at: Date.now() }));
					show(data.stargazers_count);
				})
				.catch(() => {
					if (cached) show(cached.stars);
				});
		}
	}

	// ------------------------------------------------------------ open sponsor places

	// Pointing at an open place (or reaching it with the keyboard) shows its tier's price and what it gives.
	// The text is in the footer once per tier. On a touch screen a tap simply follows the link to the tiers.
	const placeTips = document.querySelectorAll(".place-tip");

	if (placeTips.length) {
		const gap = 8;
		let shownTip = null;
		let shownPlace = null;
		let leaveTimer = 0;

		const hideTip = () => {
			clearTimeout(leaveTimer);
			if (shownTip) shownTip.hidden = true;
			shownTip = null;
		};
		const showTip = (place) => {
			hideTip();
			shownTip = document.getElementById(`place-tip-${place.dataset.placeTip}`);
			if (!shownTip) return;
			shownPlace = place;
			shownTip.hidden = false;
			const box = place.getBoundingClientRect();
			// Towards the middle of the window: below a heading's place, above the footer's.
			const below = box.top < window.innerHeight / 2;
			const right = document.documentElement.clientWidth - shownTip.offsetWidth - gap;
			shownTip.style.top = `${below ? box.bottom + gap : box.top - shownTip.offsetHeight - gap}px`;
			shownTip.style.left = `${Math.max(gap, Math.min(box.left, right))}px`;
		};

		document.addEventListener("pointerover", (event) => {
			if (event.pointerType === "touch") return;
			const place = event.target.closest("[data-place-tip]");
			clearTimeout(leaveTimer);
			if (place) showTip(place);
			// A short wait, so the pointer can move from the place onto its details.
			else if (shownTip && !shownTip.contains(event.target)) {
				leaveTimer = setTimeout(() => {
					// A pointer leaving never closes what the keyboard opened.
					if (shownPlace.matches(":focus-visible")) return;
					hideTip();
				}, 150);
			}
		});
		document.addEventListener("focusin", (event) => {
			const place = event.target.closest("[data-place-tip]");
			if (place && place.matches(":focus-visible")) showTip(place);
			else hideTip();
		});
		document.addEventListener("keydown", (event) => {
			if (event.key === "Escape") hideTip();
		});
		// Moving the focus to a place off the screen scrolls the page: its details then follow it.
		window.addEventListener("scroll", () => {
			if (shownTip && shownPlace.matches(":focus-visible")) showTip(shownPlace);
			else hideTip();
		}, { passive: true });
		window.addEventListener("resize", hideTip);
	}

	// ------------------------------------------------------------ base URL switch

	// Every switch on the page, the URLs it shows and its copy buttons follow one choice. api.js
	// sends the calls there; under DEBUG (no hosts in api.js) the switch only changes the text.
	const hostRadios = [...document.querySelectorAll("[data-api-host-switch] input[type=radio]")];

	function showHost(key) {
		const radio = hostRadios.find((input) => input.dataset.hostKey === key) || hostRadios[0];
		if (!radio) return;
		hostRadios.forEach((input) => {
			input.checked = input.dataset.hostKey === radio.dataset.hostKey;
		});
		document.querySelectorAll("[data-base-url-text]").forEach((node) => {
			node.textContent = radio.value;
		});
		document.querySelectorAll("[data-base-url-copy]").forEach((button) => {
			button.setAttribute("data-copy-command", radio.value);
		});
	}

	if (hostRadios.length) {
		showHost(window.ArenaApi?.hostKey || storage.get("arena_api_host"));
		hostRadios.forEach((input) => {
			input.addEventListener("change", () => {
				if (!input.checked) return;
				if (window.ArenaApi?.hosts.length) window.ArenaApi.setHost(input.dataset.hostKey);
				else storage.set("arena_api_host", input.dataset.hostKey);
				showHost(input.dataset.hostKey);
			});
		});
	}

	renderNavbarState();
})();
