import type { Actions, PageServerLoad } from './$types';
import { peekNext, rememberNext } from '#lib/server/next.js';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = async (event) => {
	const asked = rememberNext(event.cookies, event.url);
	return {
		...(await loadPage<{ confirmed: boolean; sent: boolean }>(event, '/auth/pending' + event.url.search)),
		asked: asked !== '',
		next: peekNext(event.cookies)
	};
};

export const actions: Actions = {
	resend: forward('/auth/resend'),
	delete: forward('/profile/delete')
};
