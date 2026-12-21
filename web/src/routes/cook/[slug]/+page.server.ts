import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { RecipePage, Verdict } from '#lib/types.js';

type Data = { recipe: RecipePage & { revision_id?: number }; verdict: Verdict | null; slug: string };

export const load: PageServerLoad = (event) => {
	event.setHeaders({ 'x-robots-tag': 'noindex' });
	return loadPage<Data>(event, `/cook/${encodeURIComponent(event.params.slug)}${event.url.search}`);
};
