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

/** Where the script of Metrica comes from. */
const METRIKA_SCRIPTS = 'https://mc.yandex.ru https://mc.yandex.com https://yastatic.net';
/** Where Metrica shows the site inside its own pages: the maps of clicks and links are drawn so. */
const METRIKA_FRAMES = ['metrika', 'metrica'].flatMap((name) => ['yandex.ru', 'yandex.com', 'ya.ru', 'yandex'].map((home) => `https://${name}.${home}`)).join(' ');

/**
 * Lets Metrica work when its number is set. Its script is allowed on every page, as moving inside
 * the site does not bring new headers; to be shown in its frames only on public pages.
 */
export function letMetrika(headers: Headers, framed: boolean): void {
	const policy = headers.get('content-security-policy');
	if (!policy) return;
	let next = policy.replace(/(script-src[^;]*)/, `$1 ${METRIKA_SCRIPTS}`);
	if (framed) {
		next = next.replace(/frame-ancestors[^;]*/, `frame-ancestors ${METRIKA_FRAMES}`);
		// The older header knows no exceptions; browsers with the policy do not need it.
		headers.delete('x-frame-options');
	}
	headers.set('content-security-policy', next);
}
