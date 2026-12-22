import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Card, Face } from '#lib/types.js';

type Data = {
	person: Face;
	bio: string;
	closed: boolean;
	recipe_count: number;
	cards: Card[];
	next_cursor: string;
	own: boolean;
};

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/u/${encodeURIComponent(event.params.handle)}${event.url.search}`);
