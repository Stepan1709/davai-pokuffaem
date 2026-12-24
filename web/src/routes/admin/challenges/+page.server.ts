import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	draft: {
		id: number | null; title: string; description: string; badge: string; goal: string; target: string;
		starts: string; ends: string; mode: string; products: string; words: string;
		tags: string[]; cuisines: string[]; dish_types: string[];
	};
	error: string;
	goals: Record<string, string>;
	modes: Record<string, string>;
	badges: Record<string, string>;
	choices: Record<'tags' | 'cuisines' | 'dish_types', [string, string][]>;
	planned: { id: number; title: string; badge: string; starts: string; ends: string; settled: boolean; people: number; recipes: number }[];
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/challenges' + event.url.search);

export const actions: Actions = {
	save: forward('/admin/challenges'),
	remove: forward((_event, form) => `/admin/challenges/${encodeURIComponent(String(form.get('id') ?? ''))}/delete`)
};
