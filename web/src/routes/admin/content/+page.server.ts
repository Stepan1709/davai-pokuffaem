import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	coverage: {
		published: number;
		complete: number;
		cuisines: [string, number][];
		dish_types: [string, number][];
		restrictions: [string, number][];
		incomplete: { title: string; slug: string | null; lacks: string[] }[];
	};
	result: { created: number; skipped: number; drafts: string[]; errors: string[] } | null;
	error: string;
	columns: string[];
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/content');

export const actions: Actions = { import: forward('/admin/content/import') };
