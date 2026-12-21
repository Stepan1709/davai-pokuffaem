import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = { items: { title: string; slug: string; hidden: boolean }[] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/favorites');

export const actions: Actions = {
	remove: forward((_event, form) => `/favorites/${encodeURIComponent(String(form.get('slug') ?? ''))}/remove`)
};
