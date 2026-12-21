import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { ProductPage } from '#lib/product.js';

export const load: PageServerLoad = (event) => loadPage<ProductPage>(event, `/admin/ingredients/${encodeURIComponent(event.params.id)}${event.url.search}`);

export const actions: Actions = {
	save: forward((event) => `/admin/ingredients/${encodeURIComponent(event.params.id ?? '')}`),
	remove: forward((event) => `/admin/ingredients/${encodeURIComponent(event.params.id ?? '')}/delete`)
};
