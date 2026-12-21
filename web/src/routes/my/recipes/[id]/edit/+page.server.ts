import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { EditorData } from '#lib/editor.js';

export const load: PageServerLoad = (event) =>
	loadPage<EditorData>(event, `/my/recipes/${encodeURIComponent(event.params.id)}/edit${event.url.search}`);

export const actions: Actions = {
	save: forward((event) => `/my/recipes/${encodeURIComponent(event.params.id ?? '')}/edit`)
};
