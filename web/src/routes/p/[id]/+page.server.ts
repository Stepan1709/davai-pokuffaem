import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Post } from '#lib/types.js';

type Data = {
	post: Post;
	hidden: boolean;
	can_report: boolean;
	report_reasons: Record<string, string>;
	reported: boolean;
};

const id = (event: { params: { id?: string } }) => (/^[0-9]{1,12}$/.test(event.params.id ?? '') ? event.params.id : '0');

export const load: PageServerLoad = (event) => loadPage<Data>(event, `/p/${id(event)}${event.url.search}`);

export const actions: Actions = {
	report: forward((event) => `/p/${id(event)}/report`),
	delete: forward((event) => `/p/${id(event)}/delete`)
};
