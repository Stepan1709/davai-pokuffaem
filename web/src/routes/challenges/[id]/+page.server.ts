import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Challenge, Face } from '#lib/types.js';

type Data = {
	challenge: Challenge;
	/** The conditions in words. */
	rules: string[];
	/** Some of the recipes that count. */
	recipes: { slug: string; title: string }[];
	leaders: { place: number; face: Face; dishes: number; done: boolean }[];
	people: number;
	mine: { place: number; dishes: number; done: boolean } | null;
	counted: { post_id: number; title: string }[];
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, `/challenges/${encodeURIComponent(event.params.id)}`);
