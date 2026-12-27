import type { Actions, PageServerLoad } from './$types';
import { peekNext } from '#lib/server/next.js';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = async (event) => ({
	...(await loadPage<{ confirmed: boolean; sent: boolean }>(event, '/auth/pending' + event.url.search)),
	next: peekNext(event.cookies)
});

export const actions: Actions = {
	resend: forward('/auth/resend'),
	delete: forward('/profile/delete')
};
