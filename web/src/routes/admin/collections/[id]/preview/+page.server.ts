import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { CollectionView } from '#lib/types.js';

type Data = { views: CollectionView[]; slots: Record<string, string>; today: string; heading: string };

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/admin/collections/${encodeURIComponent(event.params.id)}/preview`);
