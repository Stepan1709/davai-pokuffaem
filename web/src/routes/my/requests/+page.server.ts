import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face } from '#lib/types.js';

type Data = { people: Face[] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/requests');

const handle = (form: FormData) => encodeURIComponent(String(form.get('handle') ?? ''));

export const actions: Actions = {
	accept: forward((_event, form) => `/my/requests/${handle(form)}/accept`),
	decline: forward((_event, form) => `/my/requests/${handle(form)}/decline`)
};
