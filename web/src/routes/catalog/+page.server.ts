import type { PageServerLoad } from './$types';
import { FOLD_COOKIE, folding } from '#lib/catalog.js';
import { loadPage } from '#lib/server/page.js';
import type { Card } from '#lib/types.js';

type Query = {
	q: string; cuisine: string; dish_type: string; difficulty: string; sporty: boolean; max_minutes: number | null;
	ranges: Record<string, number | null>; exclude: string; diet: string; without: string;
	have: string; sort: string;
};
type Data = {
	query: Query;
	found: { cards: Card[]; personal: boolean; unknown_have: string[]; conflicts: string[] };
	next_url: string;
	cuisines: Record<string, string>;
	dish_types: Record<string, string>;
	difficulties: Record<string, string>;
	kinds: Record<string, string>;
	diets: Record<string, string>;
	show_all_link: string;
	signed_in: boolean;
	/** Marks missing before the site can tell what suits. */
	taste_left: number;
};

// The cookie is written by the page's script: with it the page is drawn as it will look once alive.
export const load: PageServerLoad = async (event) => ({
	...(await loadPage<Data>(event, '/catalog' + event.url.search)),
	fold: folding(event.cookies.get(FOLD_COOKIE))
});
