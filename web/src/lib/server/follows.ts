/** The lists of followers and of followed people, the same for both pages. */
import type { RequestEvent } from '@sveltejs/kit';
import { loadPage } from './page';
import type { Face } from '#lib/types.js';

export type FollowList = { person: Face; which: 'followers' | 'following'; open: boolean; people: Face[]; own: boolean };

export function loadFollows(event: RequestEvent, which: 'followers' | 'following') {
	const handle = encodeURIComponent((event.params as { handle?: string }).handle ?? '');
	return loadPage<FollowList>(event, `/u/${handle}/${which}`);
}
