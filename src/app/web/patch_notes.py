"""Plain-language release notes, newest release first.

They are shown on /whats-new and become the body of each GitHub Release (`.github/scripts/release_notes.py`).

Write for people who do not code: short points, everyday words, what changed for them.
A section with no points is left out. The newest entry must match `PROJECT_VERSION`
(a test enforces it), so add an entry whenever the version is bumped.
"""
from __future__ import annotations

from typing import Any

# (key in an entry, heading shown on the page)
SECTIONS: tuple[tuple[str, str], ...] = (
    ("new", "New"),
    ("improved", "Improved"),
    ("fixed", "Fixed"),
    ("removed", "Removed"),
)

PATCH_NOTES: list[dict[str, Any]] = [
    {
        "version": "2.5.0",
        "date": "2027-01-02",
        "summary": "Hero and Academy data now comes from our own saved copies.",
        "improved": [
            "Hero and Academy answers no longer depend on the game's server being reachable.",
        ],
        "removed": [
            "New game data is not collected for now, so saved numbers stay as they are until we turn it on again.",
        ],
    },
    {
        "version": "2.4.1",
        "date": "2027-01-02",
        "summary": "More room each day for apps that do not have a key yet.",
        "improved": [
            "Apps without a key now share 60,000 requests a day, until keys are required on 1 February.",
        ],
    },
    {
        "version": "2.4.0",
        "date": "2027-01-01",
        "summary": "The admin pages show which game data is saved and how many requests remain.",
        "new": [
            "See which hero and Academy files are missing while updates are paused.",
        ],
        "fixed": [
            "Changing a daily allowance now replaces the temporary limit for that group.",
        ],
    },
    {
        "version": "2.3.2",
        "date": "2027-01-01",
        "summary": "More Academy builds and win rates are available in your language.",
        "fixed": [
            "Changing language keeps the win rate history for your chosen hero, lane and rank.",
            "Saved builds now use the spell and emblem names for your language when available.",
        ],
    },
    {
        "version": "2.3.1",
        "date": "2027-01-01",
        "summary": "Our first supporter, and a support page that keeps itself up to date.",
        "new": [
            "Thank you to @jxffb, our first supporter, now named on the support page.",
        ],
        "improved": [
            "The support bar now starts again at $0 by itself each month.",
        ],
    },
    {
        "version": "2.3.0",
        "date": "2027-01-01",
        "summary": "See when your data was collected and browse more heroes in your language.",
        "new": [
            "The playground shows when each saved answer was fetched, in UTC.",
            "The reference explains what can go wrong and when to try again.",
        ],
        "improved": [
            "Rankings use translated hero names across all 17 game languages.",
            "Hero profiles and skill combinations are available in more languages.",
        ],
    },
    {
        "version": "2.2.1",
        "date": "2027-01-01",
        "summary": "One more app has permission to use Rone Arena.",
        "new": [
            "Coach Legend, a draft helper for iPhone and Android, is now on the permissions page.",
        ],
    },
    {
        "version": "2.2.0",
        "date": "2026-12-31",
        "summary": "A safer Rone Arena, and clearer rules about keys for apps.",
        "new": [
            "Every page is now protected, so other sites cannot copy it into a hidden frame.",
            "One game account gets only a few sign-in tries a minute, to stop people guessing codes.",
        ],
        "improved": [
            "The rules now say it plainly: an app is known by its own free key, not by its name.",
            "From 1 February 2027 every app needs a key. The website itself stays open to everyone.",
            "One visitor can no longer use up the share that everyone has.",
        ],
        "fixed": [
            "The win rate calculator now explains when a number is too large, instead of failing.",
        ],
    },
    {
        "version": "2.1.0",
        "date": "2026-12-31",
        "summary": "Maintenance now ends by itself, and every time is shown in UTC.",
        "improved": [
            "When maintenance has an end time, everything opens again at that moment.",
            "The maintenance page shows its end time in UTC, the same clock the daily share follows.",
            "We can now see busy moments minute by minute, so we can react sooner.",
        ],
    },
    {
        "version": "2.0.1",
        "date": "2026-12-31",
        "summary": "Updates now reach the site by themselves.",
        "improved": [
            "New versions go online automatically, so fixes should reach you sooner.",
        ],
    },
    {
        "version": "2.0.0",
        "date": "2026-12-31",
        "summary": "Rone Arena API is back online, rebuilt. League data works now; hero data comes back later.",
        "new": [
            "Apps can get their own free key, with their own daily share.",
            "Without a key, apps share a small daily amount. From 1 February 2027 every app needs a key.",
        ],
        "improved": [
            "League tables, matches, teams and statistics come from our own copy, refreshed all day.",
            "There is now one address for everything: arena.rone.dev.",
        ],
        "removed": [
            "The second address is gone. Use arena.rone.dev.",
            "Hero data, news, stories and patch data are away until the game's server answers us again.",
            "Player sign-in and player stats are turned off for now.",
        ],
    },
    {
        "version": "1.16.6",
        "date": "2026-12-31",
        "summary": "A tidier Permissions page, and a fresh support goal for January.",
        "improved": [
            "The Permissions page now lists only projects we can recognise by their permission number.",
            "Draft Master is now shown as active on the Permissions page.",
            "The monthly support goal starts again for January 2027.",
        ],
    },
    {
        "version": "1.16.5",
        "date": "2026-12-31",
        "summary": "The Permissions page is up to date again.",
        "improved": [
            "The Permissions page now shows the speed limit in force: 25 for now, normally 50.",
            "VAYNEXO, a Telegram app from Uzbekistan, is now on the Permissions page.",
        ],
    },
    {
        "version": "1.16.4",
        "date": "2026-12-31",
        "summary": "A lower speed limit for now, after the game's server blocked us.",
        "improved": [
            "For now, arena.rone.dev allows 25 requests every 10 seconds from each address, down from 50.",
            "The limit goes back to 50 after 3 months without a block from the game's server.",
            "The rules now say this limit can drop at once after a block, without 30 days' notice.",
        ],
    },
    {
        "version": "1.16.3",
        "date": "2026-12-31",
        "summary": "A safety copy of hero data for when the game's server blocks us.",
        "improved": [
            "We now keep copies of hero data and news to show when the game's server blocks us.",
            "The copies start filling once the game's server answers us again.",
        ],
    },
    {
        "version": "1.16.2",
        "date": "2026-12-31",
        "summary": "Gentler on the game's server, so it should block us less often.",
        "improved": [
            "Your profile, stats and season open faster when you look again within a minute.",
            "When the game's server blocks us, we wait a minute before asking again.",
        ],
    },
    {
        "version": "1.16.1",
        "date": "2026-12-23",
        "summary": "Clearer ways to support the project in rupiah.",
        "improved": [
            "Saweria and Sociabuzz are now for simple support: any amount, whenever you like.",
            "Want a sponsor tier in rupiah? Email us first and we will arrange it.",
        ],
    },
    {
        "version": "1.16.0",
        "date": "2026-12-23",
        "summary": "An easier first visit, and one clear way to ask for permission.",
        "new": [
            "New here? The home page shows three good places to start.",
            "Pages in the docs have a \"Show me how\" button that walks you through your first request.",
            "One request form for every kind of permission. Copy it, answer each line and send it.",
            "Permission for a tournament or show covers its own dates and ends by itself.",
        ],
        "improved": [
            "Community projects have their own part of the Showcase, with clear rules for a listing.",
            "Every sponsor place is shown. Point at an open one to see its price and what it gives.",
        ],
    },
    {
        "version": "1.15.3",
        "date": "2026-12-22",
        "summary": "Clearer rules on who needs permission, with new limits from 1 February 2027.",
        "new": [
            "The Permissions page now shows what needs permission and what is not allowed.",
        ],
        "improved": [
            "The rules say what a permission covers. Permissions already given stay as they are.",
            "From 1 February 2027, a company's or shop's public page needs permission, even without sales.",
            "From 1 February 2027, account trading, boosting, gambling, cheats and crypto tokens are not allowed.",
            "From 1 February 2027, public copies of the service are not allowed, and player data has its own rules.",
            "From 1 February 2027, both addresses have the same speed limit.",
        ],
    },
    {
        "version": "1.15.2",
        "date": "2026-12-22",
        "summary": "Hero data opens faster and more reliably.",
        "improved": [
            "The first answer after a quiet moment comes back faster, for hero data and everything else.",
        ],
        "fixed": [
            "Hero pages, rankings, counters and builds no longer come back empty so often.",
        ],
    },
    {
        "version": "1.15.1",
        "date": "2026-12-22",
        "summary": "Indonesian league data opens more reliably.",
        "fixed": [
            "The Indonesian league schedule, standings, playoffs and statistics no longer come back empty so often.",
        ],
    },
    {
        "version": "1.15.0",
        "date": "2026-12-22",
        "summary": "Sponsor Rone Arena: seven tiers, one price for both Arena sites.",
        "new": [
            "Pick one of seven sponsor tiers on the support page, from $5 to $450 a month.",
            "Sponsors get a place on Rone Arena API and Arena Academy for one price.",
            "The home page shows the places for Title and Gold sponsors.",
            "Open the support page from the new button at the top of every page.",
            "Pay in rupiah through Saweria or Sociabuzz.",
        ],
        "improved": [
            "The monthly goal now has three steps, so you can see what your support pays for.",
        ],
        "removed": [
            "PayPal and crypto wallets are gone. Use Buy Me a Coffee, GitHub Sponsors, Saweria or Sociabuzz.",
        ],
    },
    {
        "version": "1.14.4",
        "date": "2026-12-22",
        "summary": "Draft Master joins the Permissions page.",
        "new": [
            "Draft Master, an Android app that helps with picks and bans, is now on the Permissions page.",
        ],
        "improved": [
            "The Permissions page now says when a project has no public address yet.",
        ],
    },
    {
        "version": "1.14.3",
        "date": "2026-12-20",
        "summary": "There will be no paid plans.",
        "improved": [
            "Permissions you already have stay valid until withdrawn, with at least 30 days' notice.",
        ],
        "removed": [
            "Paid plans are no longer planned for 2027. Free use stays as it is.",
        ],
    },
    {
        "version": "1.14.2",
        "date": "2026-12-20",
        "summary": "A new community project joins the showcase.",
        "new": [
            "Meet Dex on the showcase: a free hero stats and builds site in nine languages.",
        ],
    },
    {
        "version": "1.14.1",
        "date": "2026-12-19",
        "summary": "Older patch notes read correctly, and a hero's patch history loads faster.",
        "improved": [
            "A hero's patch history and each patch's changes load faster after the first visit.",
        ],
        "fixed": [
            "Older patches (such as 1.8.78) no longer put most hero changes under a wrong section.",
            "Skill changes in older patches now show as their own before and after tables.",
            "Revamped heroes in older patches keep their skill descriptions together.",
        ],
    },
    {
        "version": "1.14.0",
        "date": "2026-12-18",
        "summary": "Follow one hero through every patch, and read patch notes more accurately.",
        "new": [
            "See every change a hero got, patch after patch, in one list.",
            "Skin-specific changes, such as a Classic skin's, now show which skin they are for.",
        ],
        "improved": [
            "Patch changes are split into the same sections and sub-sections as the official notes.",
            "Each patch section says whether it is for everyone, Mythical Honor or a game mode.",
            "Hero changes written without brackets are no longer missed.",
            "Emblem search results now use the same numbers as the rest of the emblem data.",
            "Patch items in feeds now open the patch's own page on Arena Academy.",
        ],
    },
    {
        "version": "1.13.0",
        "date": "2026-12-18",
        "summary": "Read every patch change by change, search everything at once, and follow updates in a feed reader.",
        "new": [
            "Read any patch's changes hero by hero, each marked as a buff, nerf, adjustment, new hero or revamp.",
            "See the old and new numbers side by side for every change in a patch.",
            "Pick a hero and see only what changed for them in a patch.",
            "Search heroes, items, battle spells, emblems, news and videos from one search box.",
            "Follow news, videos, fan art, lore and patch notes in any feed reader or chat bot (RSS and Atom).",
            "Hear each hero's voice line, with its quote as text.",
        ],
        "removed": [
            "Breaking change for apps: answers no longer include the game source's internal ids and staff fields.",
            "Breaking change for apps: channels now come as a name and title instead of the source's numbers.",
            "Banner links no longer carry the source's channel number; use each banner's own link instead.",
        ],
    },
    {
        "version": "1.12.0",
        "date": "2026-12-18",
        "summary": "Official videos, fan art and the game's home page banners are now available.",
        "new": [
            "Browse the game's official videos: trailers, hero spotlights, patch previews and skin showcases.",
            "Find the videos about any hero, or search videos by title.",
            "Browse fan art shared on the game's official site: illustrations, hero designs, comics and fun posts.",
            "Open any fan art post with all its pictures at full size and the artist's credit.",
            "See the banners on the game's home page right now, each linked to its video or news post.",
        ],
    },
    {
        "version": "1.11.1",
        "date": "2026-12-18",
        "summary": "Hero stories and lore comics now read cleanly, with their pictures in place.",
        "fixed": [
            "Some hero stories showed bits of web page code in their text; it is gone now.",
            "Pictures placed inside a story now show as pictures, where the story puts them.",
            "Pictures with a broken address in some lore comics and side stories now load.",
        ],
    },
    {
        "version": "1.11.0",
        "date": "2026-12-17",
        "summary": "Game news and the full hero lore are now available, in several languages.",
        "new": [
            "Read the game's official news: patch notes, events, esports and notices, with search.",
            "Open any news post in full, with its pictures, tables, video and featured heroes.",
            "Read every hero's full story, quote, voice line, relations and home region.",
            "Explore the regions of the Land of Dawn and their history, chapter by chapter.",
            "Browse lore comics, side stories and teasers, plus the Sephirah Universe and past lore events.",
            "Lore comes in English, Indonesian, Malay, Portuguese and Spanish.",
            "Each hero now links to its full story on the game's lore site.",
        ],
        "fixed": [
            "Hero ratings now say clearly when the game's server is unavailable, instead of failing silently.",
        ],
    },
    {
        "version": "1.10.0",
        "date": "2026-12-17",
        "summary": "Apps that check for new hero, academy and esports data can now skip data they already have.",
        "new": [
            "Apps can ask whether data changed since their last visit, and get a tiny reply when it has not.",
        ],
        "improved": [
            "Sites and bots that refresh data often now use far less traffic, so updates feel quicker.",
        ],
    },
    {
        "version": "1.9.13",
        "date": "2026-12-16",
        "summary": "Hero, academy and esports answers now come back faster, wherever you are.",
        "improved": [
            "Hero, academy and esports data is now shared between visitors, so it loads faster for everyone.",
            "Busy times put less load on the game's servers, so fewer requests are turned away.",
        ],
    },
    {
        "version": "1.9.12",
        "date": "2026-12-13",
        "summary": "The owner's game account no longer appears anywhere on the site or in its code.",
        "fixed": [
            "The owner's game account was removed from the project's public code.",
            "The example profile in the docs now shows made-up player details instead of a real account.",
        ],
    },
    {
        "version": "1.9.11",
        "date": "2026-12-13",
        "summary": "The terms now recommend that sites earning money with the data support the project.",
        "improved": [
            "Anyone given permission for ads, subscriptions or other paid use is now asked to support the project.",
            "Support links in the terms and the README now go to the Support page at its new address.",
        ],
    },
    {
        "version": "1.9.10",
        "date": "2026-12-12",
        "summary": "MLBB Stats is now Active on the Permissions page.",
        "improved": [
            "MLBB Stats' permission is now Active, because its assigned User-Agent showed up in our traffic on December 12.",
        ],
    },
    {
        "version": "1.9.9",
        "date": "2026-12-11",
        "summary": "MLA's entry on the Permissions page shows the User-Agent it now sends.",
        "fixed": [
            "MLA's permission now shows its assigned User-Agent, which it has sent since December 2, instead of the old one.",
        ],
    },
    {
        "version": "1.9.8",
        "date": "2026-12-11",
        "summary": "MLBB Stats joins the Permissions page, and the support page has a new address.",
        "new": [
            "MLBB Stats, a free tier list and draft assistant in English and Russian, is now on the Permissions page.",
        ],
        "improved": [
            "The support page now lives at /buckme. Old /support links still take you there.",
        ],
    },
    {
        "version": "1.9.7",
        "date": "2026-12-03",
        "summary": "Cleaner example text in the docs.",
        "improved": [
            "The example answers in the API documentation no longer use long dashes.",
        ],
    },
    {
        "version": "1.9.6",
        "date": "2026-12-02",
        "summary": "Google Analytics only if you allow it.",
        "improved": [
            "The site now asks whether Google Analytics may count your visit. It does not load unless you choose Allow, browsers that send Global Privacy Control are never asked, and Analytics settings in the footer changes your answer.",
            "When allowed, Google Analytics keeps its cookies on arena.rone.dev only, and never for advertising.",
            "The footer links to the privacy notice.",
        ],
    },
    {
        "version": "1.9.5",
        "date": "2026-12-02",
        "summary": "A filled-in example of the permission request.",
        "improved": [
            "The Permissions page now shows a filled-in example request under the blank one, and an example of the User-Agent we assign.",
            "A permission still on its old User-Agent now reads \"switching to the assigned User-Agent now\" instead of a date.",
        ],
        "new": [
            "MLA, a Khmer and English companion site for Cambodian players, joins the showcase.",
        ],
    },
    {
        "version": "1.9.4",
        "date": "2026-12-02",
        "summary": "A public list of who may use the API commercially, and release news on WhatsApp.",
        "new": [
            "The new Permissions page lists every written permission to use the API commercially: the project, holder, country, use, User-Agent, dates, status and conditions. It never shows an email address or phone number, and shows a person's name only if they agree.",
            "Asking for permission is now five clear steps, with a ready-made email to copy. Each permission gets its own User-Agent with its permission number, and shows as Pending until we see it, then Active.",
            "Follow the RoneAI Updates channel on WhatsApp for release notes, API status and new endpoints. The link is in the footer and on What's new, and Arena Academy and rone.dev now take it from the API too.",
        ],
        "improved": [
            "The hosted API terms now explain the assigned User-Agent and warmly ask sites that earn money with the API to support it.",
        ],
    },
    {
        "version": "1.9.3",
        "date": "2026-12-02",
        "summary": "Faster answers for game reference data, and clearer rules for apps that call the API.",
        "improved": [
            "Items, emblems, spells, roles, ranks, the hero list and hero positions are now kept for 6 hours, because they only change with a game patch. They load faster and the API stays available for everyone.",
            "The hosted API terms now ask apps to send a name and contact in their User-Agent, and say that going over the rate limit blocks for 10 seconds.",
        ],
    },
    {
        "version": "1.9.2",
        "date": "2026-12-02",
        "summary": "Behind-the-scenes updates to keep the API secure and up to date.",
        "improved": [
            "Every library the API is built on is updated to its newest version, including security fixes.",
        ],
    },
    {
        "version": "1.9.1",
        "date": "2026-12-02",
        "summary": "Clear rules for using the API: free, and not for profit.",
        "new": [
            "The API is free for personal projects, community tools and your own streams and videos, even if the platform pays you. Selling, ads in apps or sites, paid tournaments, sponsored or company shows and trading need written permission from RoneAI until paid plans open in 2027.",
            "arena.rone.dev now allows 50 requests every 10 seconds from each address. Going over it returns error 429, so wait a few seconds before trying again.",
        ],
        "improved": [
            "The hosted API terms, the guides and the information for AI tools now explain the rate limit, the credit to show, and the plans for 2027.",
            "The hosted API terms are now also in Indonesian, and every API overview and the API schema link to them.",
        ],
    },
    {
        "version": "1.9.0",
        "date": "2026-12-01",
        "summary": "A new month for the donation goal, and one list of ways to support for both sites.",
        "new": [
            "The donation goal, the donation links and the crypto wallets are now one list that Arena Academy reads too, so both sites always show the same ones.",
        ],
        "improved": [
            "The donation goal starts again from $0 for December. The goal is still $500 a month.",
        ],
    },
    {
        "version": "1.8.7",
        "date": "2026-11-30",
        "summary": "Hero and academy data keeps working when the game's server is busy.",
        "improved": [
            "Hero and academy information comes back faster.",
        ],
        "fixed": [
            "When the game's server refuses us, you now see recently saved information instead of an error.",
            "Saved answers on arena.rone.dev can now be read by other websites.",
        ],
    },
    {
        "version": "1.8.6",
        "date": "2026-11-29",
        "summary": "Long pages keep their contents in view while you scroll.",
        "new": [
            "Guides, What's new and Showcase now have a bar under the menu that shows where you are and lets you jump.",
        ],
        "improved": [
            "On phones and tablets the endpoint menu on the docs pages stays in view while you scroll.",
            "Tabs that scroll sideways now fade at the edge, so you can tell there are more.",
            "The side lists no longer slide under the donation bar when it comes back.",
        ],
    },
    {
        "version": "1.8.5",
        "date": "2026-11-29",
        "summary": "The Support page is easier to use on a phone.",
        "improved": [
            "Crypto wallets now show one at a time, with a big QR code and an address you can read.",
            "Monthly and one-time donation links are now large buttons that never wrap.",
        ],
        "removed": [
            "The QR pop-up is gone. The QR code now sits right on the page.",
        ],
    },
    {
        "version": "1.8.4",
        "date": "2026-11-29",
        "summary": "The donation bar now comes back when you scroll up.",
        "improved": [
            "The donation bar slides away as you scroll down and returns as soon as you scroll up.",
            "The menu and section tabs stay in place while the bar moves.",
        ],
    },
    {
        "version": "1.8.3",
        "date": "2026-11-29",
        "summary": "The donation bar moved to the top of the page.",
        "improved": [
            "The monthly donation goal now shows at the very top of every page, above the menu.",
        ],
    },
    {
        "version": "1.8.2",
        "date": "2026-11-29",
        "summary": "Site updates are now safer.",
        "improved": [
            "Updating the site no longer brings in untested outside software by surprise.",
            "Moving between pages is better protected against links that lead somewhere else.",
        ],
    },
    {
        "version": "1.8.1",
        "date": "2026-11-29",
        "summary": "Hero and academy data loads again.",
        "fixed": [
            "Hero, academy and account data on arena.rone.dev no longer fails to load.",
        ],
    },
    {
        "version": "1.8.0",
        "date": "2026-11-28",
        "summary": "A new look for the website, step by step guides, and a What's new page.",
        "new": [
            "Search any endpoint from any page with the / key or Ctrl K.",
            "An Esports page with league tabs, standings and this week's matches.",
            "Guides with marked pictures that show how to use the docs pages and Swagger.",
            "What's new replaces Patch notes and stays in step with GitHub Releases.",
            "Each page now has its own picture when you share its link.",
        ],
        "improved": [
            "A simpler top bar and footer, with the service status at the bottom of every page.",
            "On wide screens the answer now sits beside the request form.",
            "The donation goal shows under the top bar: 500 US dollars a month.",
            "Plainer names for every endpoint.",
            "In a guide, the list of steps stays beside the text while you scroll.",
            "Search engines get clearer information about every page.",
        ],
        "removed": [
            "The old blog. Its links now open Guides or What's new.",
        ],
    },
    {
        "version": "1.7.6",
        "date": "2026-11-15",
        "summary": "Indonesian match details work reliably on arena.rone.dev.",
        "fixed": [
            "On arena.rone.dev, Indonesian match details failed about one time in three with a resource-limit error. They are now read the same lighter way as the schedules, with the same answers.",
        ],
        "improved": [
            "Every esports page is now read without a heavy page parser, so the API starts lighter on each new copy.",
        ],
    },
    {
        "version": "1.7.5",
        "date": "2026-11-15",
        "summary": "Philippine and Indonesian esports answers work reliably on arena.rone.dev.",
        "fixed": [
            "On arena.rone.dev, Philippine team pages failed every time and Indonesian schedules, standings and team pages failed about half the time with a resource-limit error. The schedule and standings pages are now read in a lighter way, with the same answers.",
        ],
    },
    {
        "version": "1.7.4",
        "date": "2026-11-15",
        "summary": "Indonesian player photos load reliably on arena.rone.dev.",
        "fixed": [
            "Indonesian player photos no longer fail now and then on arena.rone.dev: a photo is now served from the team's own page without reading the whole season first.",
        ],
    },
    {
        "version": "1.7.3",
        "date": "2026-11-15",
        "summary": "arena.rone.dev gets the latest fixes again.",
        "fixed": [
            "arena.rone.dev now has the Cambodian team names and fresher esports answers from 1.7.2; until now only the main address had them.",
        ],
    },
    {
        "version": "1.7.2",
        "date": "2026-11-15",
        "summary": "Cambodian player statistics name each player's team again, and esports answers stay fresh in your browser.",
        "fixed": [
            "Cambodian player tables, leaderboards and the MVP race now show each player's team.",
            "Esports answers from arena.rone.dev were kept by browsers for 4 hours; they are now refreshed after 5 minutes like everywhere else.",
        ],
    },
    {
        "version": "1.7.1",
        "date": "2026-11-15",
        "summary": "The backup address now has the new teams, players and statistics too.",
        "fixed": [
            "arena.rone.dev now serves everything added in 1.7.0; until now only the main address did.",
        ],
    },
    {
        "version": "1.7.0",
        "date": "2026-11-15",
        "summary": "Teams, players and season statistics for the Indonesian, Philippine, Malaysian and Cambodian leagues.",
        "new": [
            "See every team in the Indonesian, Philippine, Malaysian and Cambodian leagues, with its short name, full name and logo.",
            "Open a team to see its players and coaches, their roles and photos, its social media, its place in the table and all its matches with the result.",
            "Philippine teams also show the league's write-up and their trophies; Cambodian teams show their trophies with dates and prize money, their owner and home city, and their season and career totals.",
            "Malaysian teams also show their slogan, team photo, gallery and entrance music, and each player's birthday, age, home country and state, last team, play style, rating and season kills, deaths and assists.",
            "Open any Cambodian player to see their real name, home country, past teams and their own season numbers.",
            "Season statistics for all four leagues: every team's totals, every player's numbers (games, kills, deaths, assists, KDA and how often they join their team's kills) and every hero's picks, bans and wins, with the leagues' top-5 boards.",
            "Indonesia and Cambodia also show each player's hero pool, the players behind each hero, and the MVP race; Malaysia shows how many savages and maniacs each player has.",
        ],
        "fixed": [
            "The Cambodian schedule shows its matches again: the league changed how it shows finished weeks.",
            "Cambodian team logos show again after the league moved its pictures.",
        ],
    },
    {
        "version": "1.6.2",
        "date": "2026-10-25",
        "summary": "Malaysian team names read cleanly in match details.",
        "fixed": [
            "A Malaysian team whose name the league cuts short with dots (\"iG ........\") is named as in the schedule (\"iG\").",
        ],
    },
    {
        "version": "1.6.1",
        "date": "2026-10-25",
        "summary": "Malaysian match pages load every time and never show another team's numbers.",
        "fixed": [
            "Malaysian match pages no longer fail at random: the league site sometimes sends a faulty copy, which is now fetched again.",
            "Team 2's kills, deaths and assists in Malaysian matches are always their own, never a copy of team 1's.",
            "A Malaysian game the league published without heroes is left out instead of breaking the whole match.",
        ],
    },
    {
        "version": "1.6.0",
        "date": "2026-10-25",
        "summary": "Two more pro leagues: Malaysia and Cambodia, with their seasons, standings and playoffs.",
        "new": [
            "Follow the Malaysian league: every week's matches, the standings and the playoff bracket days.",
            "Open any Malaysian match to see each game's heroes, KDA, items, gold and damage.",
            "Follow the Cambodian league: every week's matches, the standings and the playoff seeds.",
            "The standings simulator now has Malaysia and Cambodia tabs, starting from their real seasons.",
        ],
        "improved": [
            "Every page now credits where its data comes from: the official league sites and the game's public services.",
        ],
    },
    {
        "version": "1.5.0",
        "date": "2026-10-25",
        "summary": "Answers come back faster on repeat visits, and spell and item texts read cleanly.",
        "improved": [
            "Hero, academy and esports answers are reused for 5 minutes, so repeat visits load faster.",
        ],
        "fixed": [
            "Retribution's description no longer shows broken placeholders like <Num9>.",
            "Boots no longer show the game's live counter text, such as \"Current: <#bv 25>\".",
        ],
    },
    {
        "version": "1.4.0",
        "date": "2026-10-24",
        "summary": "Playoffs for the Indonesian and Philippine pro leagues, and match pages that load again.",
        "new": [
            "See each league's playoffs: the bracket picture, the seeds and every playoff match.",
            "Indonesian playoff matches show their round, such as Upper Bracket Finals.",
            "Every match now says how many games it is played over and who won it.",
            "Philippine games show an estimated length, worked out from the gold earned.",
            "Philippine games will show highlight videos and screenshots once the league adds them.",
        ],
        "improved": [
            "Matches not decided yet show TBD without borrowing the league's logo.",
        ],
        "fixed": [
            "Philippine match details load on our own server again instead of failing.",
        ],
    },
    {
        "version": "1.3.0",
        "date": "2026-10-20",
        "summary": "Pick which of our two servers the site uses, plus a new site icon and share picture.",
        "new": [
            "A switch on the home page and playground picks the primary or the mirror server. Primary is the default.",
            "The site remembers your server choice on this device.",
            "AI assistants can now ask any page for a plain text version.",
        ],
        "improved": [
            "Links shared on chat apps and social media show a new preview picture.",
            "The site now has its own icon in browser tabs and on phone home screens.",
        ],
        "fixed": [
            "The site icon no longer fails to load.",
        ],
    },
    {
        "version": "1.2.3",
        "date": "2026-10-11",
        "summary": "Pro league data loads faster and the site keeps working when the main server struggles.",
        "improved": [
            "League schedules and standings now load faster, because recent answers are shared between servers.",
            "If the main server fails a request, you are sent to the backup server automatically.",
        ],
    },
    {
        "version": "1.2.2",
        "date": "2026-10-10",
        "summary": "The Indonesian league pages now load reliably.",
        "fixed": [
            "The Indonesian league schedule and standings no longer fail with an error some of the time.",
            "Some data that needs a private setting now says so clearly instead of failing to start.",
        ],
    },
    {
        "version": "1.2.1",
        "date": "2026-10-10",
        "summary": "A standings simulator for pro leagues, and the site keeps working when the main server is down.",
        "new": [
            "A new Standings page lets you change any match result and watch the table and playoff line move.",
            "It works for the Indonesian and Philippine seasons, or for your own league with any number of teams.",
            "Every team shows its chance of reaching the playoffs, and whether it is already through or out.",
            "Pages now come with a plain text version, and a new llms.txt file helps AI assistants read the site.",
        ],
        "improved": [
            "If the main server has a problem, the website switches to the backup server by itself.",
        ],
        "fixed": [
            "The Indonesian league schedule and standings load again instead of failing with an error.",
        ],
    },
    {
        "version": "1.2.0",
        "date": "2026-10-10",
        "summary": "Pro league match data arrives, and pictures load more reliably.",
        "new": [
            "Pro league data for Indonesia and the Philippines: the season schedule, the standings and full match results.",
            "Every match shows each player's hero, kills, deaths, assists, items and damage.",
            "Philippine matches also show the order in which items were bought.",
            "Indonesian league schedules can be shown in English or in Indonesian.",
            "A new Esports section in the playground lets you try it all in your browser.",
        ],
        "improved": [
            "Pictures now come through an image helper, so they load faster and more reliably on the website and in the API.",
            "Repeat requests for league data come back quickly, because results are kept for 5 minutes.",
            "The version number in the header now opens these patch notes.",
            "Links to the site look better when shared, with a new preview image and clearer titles in search results.",
        ],
    },
    {
        "version": "1.1.0",
        "date": "2026-09-25",
        "summary": "Hero wallpapers, faster hero lookups and a new website.",
        "new": [
            "Hero wallpapers for phones and desktops.",
            "A new look for the whole website, with a light and a dark theme.",
            "A Showcase page with sites built on the API.",
            "The playground shows results as tables, plain data or ready-to-copy code.",
        ],
        "improved": [
            "Looking up a hero by name is much faster.",
            "Signing in now guides you through two simple steps.",
        ],
        "fixed": [
            "The IP lookup no longer slows down other requests.",
        ],
        "removed": [
            "The old hero ratings feature stopped working because the game turned it off. Please stop using it.",
        ],
    },
]
