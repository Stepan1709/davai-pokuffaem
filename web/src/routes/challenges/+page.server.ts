import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';
import type { Challenge } from '#lib/types.js';

export const load: PageServerLoad = (event) =>
	loadPage<{ current: Challenge[]; upcoming: Challenge[]; past: Challenge[] }>(event, '/challenges');
