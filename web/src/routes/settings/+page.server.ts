import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face } from '#lib/types.js';

type Values = { handle: string; display_name: string; bio: string; closed: boolean; default_avatar: string };
type Data = {
	values: Values;
	errors: Record<string, string>;
	face: Face;
	pictures: number;
	saved: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/settings' + event.url.search);

export const actions: Actions = {
	save: forward('/settings'),
	avatar: forward('/settings/avatar'),
	drop: forward('/settings/avatar/delete')
};
