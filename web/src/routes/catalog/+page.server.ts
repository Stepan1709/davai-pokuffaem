import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Card } from '#lib/types.js';

type Query = {
	q: string; cuisine: string; dish_type: string; difficulty: string; max_minutes: number | null;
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
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/catalog' + event.url.search);
