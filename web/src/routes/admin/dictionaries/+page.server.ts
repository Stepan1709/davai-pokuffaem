import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = { lists: Record<string, { id: number; code: string; name: string }[]>; titles: Record<string, string>; error: string | null };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/dictionaries');

const kind = (form: FormData) => encodeURIComponent(String(form.get('kind') ?? ''));
export const actions: Actions = {
	add: forward((_event, form) => `/admin/dictionaries/${kind(form)}`),
	rename: forward((_event, form) => `/admin/dictionaries/${kind(form)}/${encodeURIComponent(String(form.get('id') ?? ''))}`)
};
