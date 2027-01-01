/**
 * What the calendar changes in the two open answers, which are files drawn at a deploy: the month's amount starts at 0
 * again on the 1st, and a sponsor leaves the day after `until`. Days are UTC. The pages do the same in `arena.js`.
 */
const monthIsOver = (since, period, today) => period === "month" && typeof since === "string" && since.slice(0, 7) < today.slice(0, 7);

export function dated(body, today) {
	const firstDay = `${today.slice(0, 7)}-01`;
	const goal = body?.data?.goal;
	if (goal && monthIsOver(goal.since, goal.period, today)) Object.assign(goal, { now: 0, since: firstDay });
	const support = body?.meta?.support;
	if (support && monthIsOver(support.donation_since, support.donation_period, today)) Object.assign(support, { donation_now: 0, donation_since: firstDay });
	const sponsors = body?.data?.sponsors;
	if (Array.isArray(sponsors)) {
		body.data.sponsors = sponsors.filter((sponsor) => sponsor.until >= today);
		for (const { tier: key } of sponsors.filter((sponsor) => !(sponsor.until >= today))) {
			const tier = body.data.tiers?.find((one) => one.key === key);
			if (typeof tier?.open === "number") tier.open += 1;
		}
	}
	return body;
}
