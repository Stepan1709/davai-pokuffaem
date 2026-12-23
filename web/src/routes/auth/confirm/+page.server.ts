import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import { TOKEN_PAGE } from '#lib/server/headers.js';

export const load: PageServerLoad = async (event) => {
	// A link from a letter must not travel on to other sites.
	event.setHeaders(TOKEN_PAGE);
	return loadPage<{ token: string; done: boolean; error: string | null }>(
		event,
		'/auth/confirm' + event.url.search
	);
};

export const actions: Actions = { default: forward('/auth/confirm') };
