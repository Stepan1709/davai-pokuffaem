import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	draft: { kind: string; day: string; title: string; breakfast: string; lunch: string; dinner: string; snack: string; recipes: string; id: number | null };
	error: string;
	kinds: Record<string, string>;
	slots: Record<string, string>;
	collections: { id: number; kind: string; day: string | null; title: string; manual: boolean }[];
	recipes: [string, string][];
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/collections' + event.url.search);

export const actions: Actions = {
	save: forward('/admin/collections'),
	remove: forward((_event, form) => `/admin/collections/${encodeURIComponent(String(form.get('id') ?? ''))}/delete`)
};
