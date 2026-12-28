import type { Handle } from '@sveltejs/kit/hooks';
import { homeAddress } from '#lib/server/home.js';
import { mode } from '#lib/metrika.js';
import { letMetrika, secure } from '#lib/server/headers.js';
import { METRIKA_ID } from '#lib/server/metrika.js';
import { parseTheme, THEME_COOKIE } from '#lib/theme.js';

export const handle: Handle = async ({ event, resolve }) => {
	const home = homeAddress(event.url, event.request.headers.get('host'));
	if (home && event.request.method === 'GET' && !event.isDataRequest) {
		return new Response(null, { status: 307, headers: { location: home } });
	}
	event.locals.theme = parseTheme(event.cookies.get(THEME_COOKIE));
	const response = await resolve(event, {
		// The theme is in the first bytes of the page: no flash of the wrong one.
		transformPageChunk: ({ html }) => html.replace('%theme%', event.locals.theme)
	});
	secure(response.headers);
	if (METRIKA_ID) letMetrika(response.headers, mode(event.route.id, event.url) === 'full');
	return response;
};
