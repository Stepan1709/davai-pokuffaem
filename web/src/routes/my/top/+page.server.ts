import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face, Top } from '#lib/types.js';

type Data = {
	tops: Top[];
	sharing: { top: boolean; alike: boolean };
	/** Those one follows, the nearest in taste first. */
	friends: { face: Face; percent: number }[];
	saved: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/top' + event.url.search);

export const actions: Actions = { share: forward('/my/top/share') };
