/** Which forms go to the server without reloading the page, and where the answer leads. */

/** A post to an action of this page: "?/like" or the default one. Endpoints and other pages are left alone. */
export function inPlace(method: string, action: string | null): boolean {
	return method.toLowerCase() === 'post' && (!action || action.startsWith('?'));
}

/** The answer leads back to the page the reader is on, perhaps to another place on it. */
export function samePage(target: URL, here: URL): boolean {
	const path = (url: URL) => url.pathname.replace(/\/+$/, '') || '/';
	return target.origin === here.origin && path(target) === path(here);
}
