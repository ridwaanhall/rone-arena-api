/**
 * Make, list and switch off API keys. Uses your own Wrangler sign-in; add --local to try it on the local database.
 *
 *   npm run keys -- create "App name" 1000
 *   npm run keys -- limit "App name" 5000
 *   npm run keys -- off "App name"        (or on)
 *   npm run keys -- list
 *   npm run keys -- require-key           (apps without a key stop working)
 */
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { createKey } from "../src/keys.js";

// Started through Node itself: on Windows `npx` cannot be started this way.
const WRANGLER = fileURLToPath(new URL("../node_modules/wrangler/bin/wrangler.js", import.meta.url));

const args = process.argv.slice(2).filter((item) => item !== "--local");
const where = process.argv.includes("--local") ? "--local" : "--remote";
const [command, name, number] = args;

const quote = (text) => `'${String(text).replaceAll("'", "''")}'`;

function run(sql) {
	const output = execFileSync(process.execPath, [WRANGLER, "d1", "execute", "rone-arena", where, "--json", "--command", sql], { encoding: "utf8" });
	return JSON.parse(output)[0].results;
}

function fail(message) {
	console.error(message);
	process.exit(1);
}

function limitOf(text, fallback) {
	const value = Number(text ?? fallback);
	if (!Number.isInteger(value) || value < 1) fail("The daily limit must be a whole number from 1.");
	return value;
}

function change(set) {
	if (!name) fail("Give the app's name.");
	const changed = run(`UPDATE api_keys SET ${set} WHERE name = ${quote(name)} RETURNING name, daily_limit, active`);
	if (!changed.length) fail(`There is no app named ${name}.`);
	console.table(changed);
}

if (command === "create") {
	if (!name) fail("Give the app's name.");
	const limit = limitOf(number, 1000);
	const { key, hash } = await createKey();
	run(`INSERT INTO api_keys (name, key_hash, daily_limit) VALUES (${quote(name)}, ${quote(hash)}, ${limit})`);
	console.log(`${name}: ${limit} requests a day\n\n  ${key}\n\nIt is shown only now. Send it to the app's owner, and keep it out of public places.`);
} else if (command === "limit") change(`daily_limit = ${limitOf(number)}`);
else if (command === "off" || command === "on") change(`active = ${command === "on" ? 1 : 0}`);
else if (command === "require-key") {
	run("UPDATE api_keys SET active = 0 WHERE name = 'no-key'");
	console.log("Apps without a key are now refused.");
} else if (command === "list") {
	console.table(run("SELECT k.name, k.daily_limit, k.active, COALESCE(u.requests, 0) AS today FROM api_keys k LEFT JOIN usage u ON u.key_id = k.id AND u.day = date('now') ORDER BY today DESC, k.name"));
} else fail("Use: create, limit, off, on, list or require-key.");
