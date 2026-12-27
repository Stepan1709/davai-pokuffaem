import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import { TOKEN_PAGE } from '#lib/server/headers.js';
import { takeNext } from '#lib/server/next.js';

export const load: PageServerLoad = async (event) => {
	// A link from a letter must not travel on to other sites.
	event.setHeaders(TOKEN_PAGE);
	const page = await loadPage<{ token: string; done: boolean; error: string | null }>(
		event,
		'/auth/confirm' + event.url.search
	);
	return { ...page, next: page.done ? takeNext(event.cookies) : '/' };
};

export const actions: Actions = { default: forward('/auth/confirm') };
