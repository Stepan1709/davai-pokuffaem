import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	nutrients: [string, string, number][];
	values: Record<string, string>;
	errors: Record<string, string>;
	sent: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/ingredients/propose' + event.url.search);

export const actions: Actions = { default: forward('/ingredients/propose') };
