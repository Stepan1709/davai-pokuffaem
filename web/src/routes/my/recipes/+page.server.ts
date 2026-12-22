import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Row = {
	recipe_id: number;
	title: string;
	slug: string | null;
	open_state: string | null;
	note: string | null;
	published: boolean;
	hidden: boolean;
	visibility: string;
	views: number;
	likes: number;
	comments: number;
};
type Data = { rows: Row[]; unread: number; moderator: boolean; visibilities: Record<string, string> };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/recipes' + event.url.search);

export const actions: Actions = {
	create: forward('/my/recipes/new'),
	revise: forward((_event, form) => `/my/recipes/${encodeURIComponent(String(form.get('id') ?? ''))}/revise`),
	visibility: forward((_event, form) => `/my/recipes/${encodeURIComponent(String(form.get('id') ?? ''))}/visibility`)
};
