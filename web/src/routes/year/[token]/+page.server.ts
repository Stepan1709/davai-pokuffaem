import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Face, YearSummary } from '#lib/types.js';

type Data = { year: number; person: Face; summary: YearSummary };

export const load: PageServerLoad = (event) => {
	// For those who were given the link, not for search engines.
	event.setHeaders({ 'x-robots-tag': 'noindex' });
	return loadPage<Data>(event, '/year/' + encodeURIComponent(event.params.token));
};
