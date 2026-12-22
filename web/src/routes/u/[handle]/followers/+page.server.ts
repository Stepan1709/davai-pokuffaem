import type { Actions, PageServerLoad } from './$types';
import { loadFollows } from '#lib/server/follows.js';
import { forward } from '#lib/server/page.js';

export const load: PageServerLoad = (event) => loadFollows(event, 'followers');

export const actions: Actions = {
	remove: forward((_event, form) => `/my/followers/${encodeURIComponent(String(form.get('handle') ?? ''))}/remove`)
};
