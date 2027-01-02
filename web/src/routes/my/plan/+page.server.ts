import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Plan } from '#lib/types.js';

type Data = Plan & { today: string; this_week: string; first_week: string; last_week: string };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/plan' + event.url.search);

const dish = (what: string) => forward((_event, form) => `/my/plan/dishes/${Number(form.get('id'))}/${what}`);

export const actions: Actions = {
	edit: dish('edit'),
	remove: dish('remove'),
	copy: forward('/my/plan/copy'),
	fill: forward('/my/plan/fill'),
	collect: forward('/my/plan/collect')
};
