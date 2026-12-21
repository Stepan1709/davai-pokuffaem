import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = {
	values: Record<string, string | string[]> & { allergies: string[] };
	errors: Record<string, string>;
	goals: Record<string, string>;
	diets: Record<string, string>;
	allergens: Record<string, string>;
	consented: boolean;
	saved: boolean;
	owner: { birth_day: number | null; birth_month: number | null };
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/profile' + event.url.search);

export const actions: Actions = {
	save: forward('/profile'),
	revoke: forward('/profile/revoke'),
	birthday: forward('/profile/birthday'),
	delete: forward('/profile/delete')
};
