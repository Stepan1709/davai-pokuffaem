import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Card, Face } from '#lib/types.js';

type Data = {
	person: Face;
	bio: string;
	closed: boolean;
	recipe_count: number;
	cards: Card[];
	next_cursor: string;
	own: boolean;
	counts: { followers: number; following: number };
	follow: 'none' | 'pending' | 'active';
	open: boolean;
};

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/u/${encodeURIComponent(event.params.handle)}${event.url.search}`);

export const actions: Actions = {
	follow: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/follow`),
	unfollow: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/unfollow`)
};
