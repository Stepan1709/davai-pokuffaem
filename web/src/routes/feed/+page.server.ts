import type { PageServerLoad } from './$types';
import type { Feed } from '#lib/server/feed.js';
import { loadPage } from '#lib/server/page.js';
import type { Challenge } from '#lib/types.js';

export const load: PageServerLoad = (event) =>
	loadPage<{ feed: Feed; challenges: Challenge[]; signed_in: boolean; post_reasons: Record<string, string> }>(event, '/feed' + event.url.search);
