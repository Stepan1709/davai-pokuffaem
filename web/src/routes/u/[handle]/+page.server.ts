import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Award, AwardProgress, Badge, Card, Cooking, Face, Post } from '#lib/types.js';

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
	/** Seen by everyone, even in a closed profile. */
	badges: Badge[];
	awards: Award[];
	/** For the owner of the page alone. */
	progress: AwardProgress[];
	hidden: boolean;
	posts: Post[];
	/** Nothing for those to whom the profile is closed. */
	cooking: Cooking | null;
	can_report: boolean;
	report_reasons: Record<string, string>;
	post_reasons: Record<string, string>;
	reported: boolean;
};

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/u/${encodeURIComponent(event.params.handle)}${event.url.search}`);

export const actions: Actions = {
	follow: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/follow`),
	unfollow: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/unfollow`),
	report: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/report`)
};
