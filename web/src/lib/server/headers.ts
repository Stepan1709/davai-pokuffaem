/** What every page tells the browser; the policy for scripts is in vite.config.ts. */
export const SAFE_HEADERS: Record<string, string> = {
	'x-content-type-options': 'nosniff',
	// Nobody may show the site inside theirs and catch clicks.
	'x-frame-options': 'DENY',
	'referrer-policy': 'strict-origin-when-cross-origin',
	'permissions-policy': 'camera=(), microphone=(), geolocation=()'
};

/** Adds them, leaving alone what the page has set itself (a page with a token sends no address). */
export function secure(headers: Headers): void {
	for (const [name, value] of Object.entries(SAFE_HEADERS)) {
		if (!headers.has(name)) headers.set(name, value);
	}
}
