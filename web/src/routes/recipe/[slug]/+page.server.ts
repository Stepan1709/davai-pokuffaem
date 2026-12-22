import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face, RecipePage, Verdict } from '#lib/types.js';

type Data = {
	recipe: RecipePage;
	verdict: Verdict | null;
	slug: string;
	author: Face | null;
	can_report?: boolean;
	report_reasons?: Record<string, string>;
	kept?: boolean;
	confirmed?: boolean;
};

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/recipe/${encodeURIComponent(event.params.slug)}/${event.url.search}`);

export const actions: Actions = {
	report: forward((event) => `/recipe/${encodeURIComponent(event.params.slug ?? '')}/report`),
	keep: forward((event) => `/favorites/${encodeURIComponent(event.params.slug ?? '')}/add`),
	drop: forward((event) => `/favorites/${encodeURIComponent(event.params.slug ?? '')}/remove`)
};
