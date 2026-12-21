import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { RecipePage } from '#lib/types.js';

type Data = {
	recipe: RecipePage;
	revision_id: number;
	verdict: string;
	typos: { word: string; suggestion: string }[];
	error: string | null;
};

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/admin/moderation/${encodeURIComponent(event.params.id)}`);

export const actions: Actions = {
	publish: forward((event) => `/admin/moderation/${encodeURIComponent(event.params.id ?? '')}/publish`),
	return: forward((event) => `/admin/moderation/${encodeURIComponent(event.params.id ?? '')}/return`)
};
