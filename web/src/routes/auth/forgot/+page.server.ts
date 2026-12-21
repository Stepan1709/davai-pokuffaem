import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = (event) =>
	loadPage<{ sent: boolean }>(event, '/auth/forgot' + event.url.search);

export const actions: Actions = { default: forward('/auth/forgot') };
