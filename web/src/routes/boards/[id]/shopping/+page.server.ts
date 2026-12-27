import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Shopping } from '#lib/types.js';

type Data = {
	id: number;
	title: string;
	shopping: Shopping;
	/** Dishes of the board that are not in the list yet. */
	missing: number;
};
const base = (event: { params: { id?: string } }) => `/boards/${encodeURIComponent(event.params.id ?? '')}/shopping`;

export const load: PageServerLoad = (event) => loadPage<Data>(event, base(event));

const to = (action: string) => forward((event) => `${base(event)}/${action}`);

export const actions: Actions = {
	collect: to('collect'),
	own: to('own'),
	drop: to('drop'),
	clear: to('clear'),
	remove: to('remove')
};
