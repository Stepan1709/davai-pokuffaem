import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = (event) => loadPage<object>(event, '/admin');
