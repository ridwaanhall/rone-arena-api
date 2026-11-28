/*
 * Esports page: one league's standings and the matches of its current week, both from the API.
 */
(() => {
	const root = document.getElementById("league");
	if (!root) return;

	const league = root.dataset.league;
	const base = (root.dataset.apiBase || `${window.location.origin}/api`).replace(/\/+$/, "");
	const eliminated = Number(root.dataset.eliminated) || 0;
	const table = root.querySelector("[data-league-table]");
	const fixtures = root.querySelector("[data-league-fixtures]");
	const weekTitle = root.querySelector("[data-league-week]");

	const get = async (path) => {
		const url = `${base}${path}`;
		const init = { headers: { accept: "application/json" } };
		const response = window.ArenaApi ? (await window.ArenaApi.request(url, init)).response : await fetch(url, init);
		if (!response.ok) throw new Error(String(response.status));
		return response.json();
	};

	function el(tag, className, text) {
		const node = document.createElement(tag);
		if (className) node.className = className;
		if (text !== undefined) node.textContent = text;
		return node;
	}

	function teamCell(team, className = "team-cell") {
		const wrap = el("span", className);
		if (team.logo) {
			const img = el("img");
			img.src = team.logo;
			img.alt = "";
			img.loading = "lazy";
			wrap.appendChild(img);
		}
		wrap.appendChild(el("span", "", team.name));
		return wrap;
	}

	function tableMessage(text) {
		const row = el("tr");
		const cell = el("td", "faint", text);
		cell.colSpan = 5;
		row.appendChild(cell);
		table.replaceChildren(row);
	}

	function drawStandings(standings) {
		if (!standings.length) return tableMessage("This league has no standings yet.");
		const rows = standings.map((entry, index) => {
			const row = el("tr", eliminated && index === standings.length - eliminated - 1 ? "cut" : "");
			row.appendChild(el("td", "num", String(entry.rank)));
			const name = el("td");
			name.appendChild(teamCell(entry.team));
			row.appendChild(name);
			row.appendChild(el("td", "num", `${entry.match_wl.win}-${entry.match_wl.lose}`));
			const net = entry.net_game_win;
			row.appendChild(el("td", `num${net > 0 ? " win" : net < 0 ? " loss" : ""}`, net > 0 ? `+${net}` : String(net)));
			row.appendChild(el("td", "num", String(entry.match_point)));
			return row;
		});
		table.replaceChildren(...rows);
	}

	const dayFormat = new Intl.DateTimeFormat("en", { weekday: "short", day: "numeric", month: "short" });
	const timeFormat = new Intl.DateTimeFormat("en", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

	function drawSchedule(weeks) {
		const matchesOf = (week) => week.days.flatMap((day) => day.matches);
		// The first week with a match still to finish; once the season is over, the last week.
		const week = weeks.find((item) => matchesOf(item).some((match) => match.status !== "finished")) || weeks[weeks.length - 1];
		if (!week) {
			fixtures.replaceChildren(el("li", "fixtures-message", "No matches are published yet."));
			return;
		}
		weekTitle.textContent = `Week ${week.week}`;
		const items = matchesOf(week).map((match) => {
			const item = el("li");
			const start = match.start_at ? new Date(match.start_at) : null;
			const when = el("span", "when");
			when.append(el("span", "", start ? dayFormat.format(start) : "Soon"), el("span", "", start ? timeFormat.format(start) : ""));
			item.appendChild(when);
			item.appendChild(teamCell(match.team1, "side side--right"));
			const played = match.score1 !== null && match.score2 !== null;
			item.appendChild(el("span", "score", played ? `${match.score1}-${match.score2}` : "vs"));
			item.appendChild(teamCell(match.team2, "side"));
			return item;
		});
		fixtures.replaceChildren(...items);
	}

	// One call after the other: the league site is read once per cache window, not twice at once.
	get(`/esports/${league}/standings`)
		.then((data) => drawStandings(data.standings || []))
		.catch(() => tableMessage("Could not load the table just now. Try again in a minute."))
		.then(() => get(`/esports/${league}/schedule`))
		.then((data) => drawSchedule(data.weeks || []))
		.catch(() => fixtures.replaceChildren(el("li", "fixtures-message", "Could not load the matches just now.")));
})();
