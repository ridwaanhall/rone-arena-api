/**
 * Keys that can be copied again. The secret KEY_LOCK of the admin is an RSA key pair (JWK, RSA-OAEP with SHA-256):
 * its public half locks a key before it goes to the database, its private half opens it when the owner copies it.
 * The database, the public Worker and this repository hold nothing that opens one.
 */
const RSA = { name: "RSA-OAEP", hash: "SHA-256" };

const half = (env, use) => {
	const { kty, n, e, d, p, q, dp, dq, qi } = JSON.parse(env.KEY_LOCK);
	return crypto.subtle.importKey("jwk", use === "encrypt" ? { kty, n, e } : { kty, n, e, d, p, q, dp, dq, qi }, RSA, false, [use]);
};

export async function lock(env, key) {
	const bytes = new Uint8Array(await crypto.subtle.encrypt(RSA, await half(env, "encrypt"), new TextEncoder().encode(key)));
	return btoa(String.fromCharCode(...bytes));
}

export async function unlock(env, locked) {
	const bytes = Uint8Array.from(atob(locked), (char) => char.charCodeAt(0));
	return new TextDecoder().decode(await crypto.subtle.decrypt(RSA, await half(env, "decrypt"), bytes));
}
