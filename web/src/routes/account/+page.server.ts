import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	account_email: string | null;
	linked: [string, string][];
	free: [string, string][];
	can_unlink: boolean;
	done: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/account' + event.url.search);

export const actions: Actions = {
	external: forward('/auth/external/start'),
	unlink: forward((_event, form) => `/account/unlink/${encodeURIComponent(String(form.get('provider') ?? ''))}`)
};
