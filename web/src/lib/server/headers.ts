/** What every page tells the browser; the policy for scripts is in vite.config.ts. */
export const SAFE_HEADERS: Record<string, string> = {
	'x-content-type-options': 'nosniff',
	// Nobody may show the site inside theirs and catch clicks.
	'x-frame-options': 'DENY',
	'referrer-policy': 'strict-origin-when-cross-origin',
	'permissions-policy': 'camera=(), microphone=(), geolocation=()'
};

/**
 * For a page opened by a link with a token: its address goes nowhere, only the name of the site.
 * Not "no-referrer": the rule stays until the page is loaded anew, and with it the browser signs
 * every form as coming from nowhere, so that they are refused, signing out among them.
 */
export const TOKEN_PAGE = { 'referrer-policy': 'strict-origin' };

/** Adds them, leaving alone what the page has set itself (a page with a token sends no address). */
export function secure(headers: Headers): void {
	for (const [name, value] of Object.entries(SAFE_HEADERS)) {
		if (!headers.has(name)) headers.set(name, value);
	}
}
