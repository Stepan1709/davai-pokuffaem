import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = async (event) => {
	event.setHeaders({ 'referrer-policy': 'no-referrer' });
	return loadPage<{ token: string; error: string | null }>(event, '/auth/reset' + event.url.search);
};

export const actions: Actions = { default: forward('/auth/reset') };
