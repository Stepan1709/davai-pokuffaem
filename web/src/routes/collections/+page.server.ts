import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';

type Data = { collections: { id: number; kind: string; day: string | null; title: string }[] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/collections');
