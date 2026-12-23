import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Shopping } from '#lib/types.js';

export const load: PageServerLoad = (event) =>
	loadPage<{ shopping: Shopping; confirmed: boolean }>(event, '/my/shopping');

export const actions: Actions = {
	own: forward('/my/shopping/own'),
	drop: forward('/my/shopping/drop'),
	clear: forward('/my/shopping/clear'),
	remove: forward((_event, form) => `/my/shopping/recipe/${encodeURIComponent(String(form.get('slug') ?? ''))}/remove`)
};
