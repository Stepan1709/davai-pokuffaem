import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face, YearSummary } from '#lib/types.js';

type Data = {
	year: number;
	years: number[];
	person: Face;
	summary: YearSummary;
	/** The end of the link, when there is one. */
	goal_year: number;
	shared: string | null;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/year' + event.url.search);

export const actions: Actions = {
	share: forward('/my/year/share'),
	unshare: forward('/my/year/unshare')
};
