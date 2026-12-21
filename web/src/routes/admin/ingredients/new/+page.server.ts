import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { ProductPage } from '#lib/product.js';

export const load: PageServerLoad = (event) => loadPage<ProductPage>(event, '/admin/ingredients/new' + event.url.search);

export const actions: Actions = {
	save: forward('/admin/ingredients/new'),
	remove: forward('/admin/ingredients/new')
};
