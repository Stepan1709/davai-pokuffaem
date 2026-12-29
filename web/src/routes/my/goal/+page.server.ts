import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face, OwnGoal } from '#lib/types.js';

type Data = {
	/** The year a goal is set for now: the next one from the 20th of December. */
	year: number;
	goals: OwnGoal[];
	/** New dishes of the year before, to go by. */
	before: number;
	friends: { face: Face; target: number; count: number }[];
	latest: { title: string; slug: string }[];
	latest_year: number;
	saved: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/goal' + event.url.search);

export const actions: Actions = { put: forward('/my/goal'), drop: forward('/my/goal/drop') };
