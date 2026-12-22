import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import { talkActions } from '#lib/server/talk.js';
import type { Post, Talk } from '#lib/types.js';

type Data = {
	post: Post;
	hidden: boolean;
	can_report: boolean;
	report_reasons: Record<string, string>;
	reported: boolean;
	talk: Talk | null;
	comment_reasons: Record<string, string>;
};

const id = (event: { params: { id?: string } }) => (/^[0-9]{1,12}$/.test(event.params.id ?? '') ? event.params.id : '0');

export const load: PageServerLoad = (event) => loadPage<Data>(event, `/p/${id(event)}${event.url.search}`);

export const actions: Actions = {
	...talkActions((event) => `/p/${id(event)}`),
	report: forward((event) => `/p/${id(event)}/report`),
	delete: forward((event) => `/p/${id(event)}/delete`)
};
