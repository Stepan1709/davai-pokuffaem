import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	products: { id: number; name: string; status: string }[];
	tags: Record<string, string[]>;
	q: string;
	pending: boolean;
	limit: number;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/ingredients' + event.url.search);

export const actions: Actions = { verify: forward('/admin/ingredients/verify') };
