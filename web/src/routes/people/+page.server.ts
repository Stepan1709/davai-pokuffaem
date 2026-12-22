import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Face } from '#lib/types.js';

type Data = { q: string; people: Face[]; suggested: Face[] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/people' + event.url.search);
