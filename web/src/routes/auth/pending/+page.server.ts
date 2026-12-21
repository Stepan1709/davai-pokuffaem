import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = (event) =>
	loadPage<{ confirmed: boolean; sent: boolean }>(event, '/auth/pending' + event.url.search);

export const actions: Actions = {
	resend: forward('/auth/resend'),
	delete: forward('/profile/delete')
};
