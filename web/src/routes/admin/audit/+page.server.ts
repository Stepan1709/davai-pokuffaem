import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';

type Data = { entries: [string, string | null, string, string, unknown][] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/audit');
