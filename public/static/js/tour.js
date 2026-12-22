/*
 * "Show me how" on an endpoint's own page: points at the real form, one step at a time.
 * It starts only when asked for, from its button or from a link ending in #show-me-how ("Send your first
 * request" on the home page). It stores nothing and leaves the page usable while it is open: sending the
 * request moves it on to the answer.
 */
(() => {
	const start = document.querySelector("[data-tour-start]");
	const form = document.querySelector(".api-operation-form");
	if (!start || !form) return;

	const GAP = 14;
	const EDGE = 16;
	const answer = form.querySelector("[data-response-wrapper]");
	const answered = () => Boolean(answer && !answer.classList.contains("hidden"));
	const send = () => form.querySelector(".run");

	const needed = form.querySelector(".param:has(.req)");
	const field = needed || form.querySelector(".param");
	const showTab = (name) => form.querySelector(`[data-response-tab="${name}"]`)?.click();

	// Each step points at one thing. `enter` runs when the step opens; a function as `text` is read then too.
	const steps = [
		{
			title: "Fill in the form",
			text: needed
				? "Start with this one: fields marked * are needed. The others already hold a default or can stay empty."
				: "Nothing here is required. Change this field to see different data, or leave them all as they are.",
			target: () => field,
		},
		{
			title: "Send the request",
			text: "Press Send request. It calls the live API, so you get real data back.",
			target: send,
			untilAnswer: true,
		},
		{
			title: "Read the answer",
			text: () => `${answered() ? "Here it is." : "It shows up on this page after you send."} Table is the easy view, JSON is the raw data.`,
			target: () => (answered() ? answer : send()),
			enter: () => showTab("readable"),
		},
		{
			title: "Copy the code",
			text: () => `${answered() ? "This is" : "After you send, the Code tab shows"} the same request in curl, Python, JavaScript and five more languages, ready to paste.`,
			target: () => (answered() ? form.querySelector('[data-response-pane="code"]') : send()),
			enter: () => showTab("code"),
		},
	].filter((step) => step.target());

	let card = null;
	let index = 0;
	let marked = null;
	let frame = 0;

	function build() {
		const node = document.createElement("section");
		node.className = "tour";
		node.tabIndex = -1;
		node.setAttribute("role", "dialog");
		node.setAttribute("aria-labelledby", "tour-title");
		node.innerHTML = `
			<div aria-live="polite">
				<p class="tour-count" data-tour-count></p>
				<h2 class="tour-title" id="tour-title"></h2>
				<p class="tour-text" data-tour-text></p>
			</div>
			<div class="tour-actions">
				<button type="button" class="button button--bare button--small" data-tour-close>Close</button>
				<span>
					<button type="button" class="button button--small" data-tour-back>Back</button>
					<button type="button" class="button button--mark button--small" data-tour-next>Next</button>
				</span>
			</div>`;
		node.querySelector("[data-tour-close]").addEventListener("click", close);
		node.querySelector("[data-tour-back]").addEventListener("click", () => show(index - 1));
		node.querySelector("[data-tour-next]").addEventListener("click", () => (index === steps.length - 1 ? close() : show(index + 1)));
		return node;
	}

	function mark(target) {
		if (marked === target) return;
		marked?.classList.remove("is-tour-target");
		marked = target;
		marked?.classList.add("is-tour-target");
	}

	/** Under its target when both fit on the screen; otherwise pinned to the corner (the bottom edge on a phone). */
	function place() {
		frame = 0;
		if (!card) return;
		const target = steps[index].target();
		mark(target);
		const box = target.getBoundingClientRect();
		const head = document.querySelector(".chrome")?.offsetHeight || 0;
		const fits = window.innerWidth >= 760 && head + box.height + card.offsetHeight + GAP * 4 < window.innerHeight;
		card.classList.toggle("is-pinned", !fits);
		// Pinned on the side its target is not on.
		card.classList.toggle("is-left", !fits && box.left > window.innerWidth / 2);
		// Clear of the analytics question while it is asked; on a phone the tour covers it until it is closed.
		const question = window.innerWidth >= 760 ? document.querySelector(".consent:not([hidden])")?.offsetHeight || 0 : 0;
		card.style.bottom = !fits && question ? `${question + EDGE}px` : "";
		if (!fits) {
			card.style.left = card.style.top = "";
			return;
		}
		const left = Math.min(Math.max(box.left, EDGE), document.documentElement.clientWidth - card.offsetWidth - EDGE);
		card.style.left = `${left + window.scrollX}px`;
		card.style.top = `${box.bottom + GAP + window.scrollY}px`;
	}

	function schedule() {
		if (!frame) frame = requestAnimationFrame(place);
	}

	function show(next) {
		index = next;
		const step = steps[index];
		if (answered()) step.enter?.();
		card.querySelector("[data-tour-count]").textContent = `Step ${index + 1} of ${steps.length}`;
		card.querySelector("#tour-title").textContent = step.title;
		card.querySelector("[data-tour-text]").textContent = typeof step.text === "function" ? step.text() : step.text;
		card.querySelector("[data-tour-next]").textContent = index === steps.length - 1 ? "Done" : "Next";
		const back = card.querySelector("[data-tour-back]");
		if (index === 0 && document.activeElement === back) card.focus({ preventScroll: true });
		back.classList.toggle("hidden", index === 0);
		place();
		const head = document.querySelector(".chrome")?.offsetHeight || 0;
		const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
		const top = marked.getBoundingClientRect().top + window.scrollY - head - GAP * 2;
		window.scrollTo({ top, behavior: calm ? "auto" : "smooth" });
	}

	function onKey(event) {
		if (event.key === "Escape") close();
	}

	const answerWatch = new MutationObserver(() => {
		if (!card) return;
		if (steps[index].untilAnswer && answered()) show(index + 1);
		else schedule();
	});
	const sizeWatch = new ResizeObserver(schedule);

	function open() {
		if (card) return;
		card = build();
		document.body.append(card);
		show(0);
		card.focus({ preventScroll: true });
		document.addEventListener("keydown", onKey);
		window.addEventListener("scroll", schedule, { passive: true });
		window.addEventListener("resize", schedule);
		sizeWatch.observe(document.body);
		if (answer) answerWatch.observe(answer, { attributes: true, attributeFilter: ["class"] });
	}

	function close() {
		if (!card) return;
		const hadFocus = card.contains(document.activeElement);
		card.remove();
		card = null;
		mark(null);
		document.removeEventListener("keydown", onKey);
		window.removeEventListener("scroll", schedule);
		window.removeEventListener("resize", schedule);
		sizeWatch.disconnect();
		answerWatch.disconnect();
		if (hadFocus) start.focus({ preventScroll: true });
	}

	start.addEventListener("click", open);
	start.classList.remove("hidden");
	if (window.location.hash === "#show-me-how") {
		// Dropped from the address, so a reload or a copied link does not start the tour again.
		history.replaceState(null, "", window.location.pathname + window.location.search);
		open();
	}
})();
