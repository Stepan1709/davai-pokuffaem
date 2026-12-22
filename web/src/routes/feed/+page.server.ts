import type { PageServerLoad } from './$types';
import type { Feed } from '#lib/server/feed.js';
import { loadPage } from '#lib/server/page.js';

export const load: PageServerLoad = (event) =>
	loadPage<{ feed: Feed; signed_in: boolean; post_reasons: Record<string, string> }>(event, '/feed' + event.url.search);
