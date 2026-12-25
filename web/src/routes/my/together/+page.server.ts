import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { Face, Streak } from '#lib/types.js';

type Data = {
	streaks: Streak[];
	incoming: { id: number; person: Face }[];
	outgoing: { id: number; person: Face }[];
	/** Who may be invited: they follow each other. */
	friends: Face[];
	/** The numbers of weeks that bring a badge. */
	round: number[];
	confirmed: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/together');

const about = (action: string) =>
	forward((_event, form) => `/my/together/${encodeURIComponent(String(form.get('id') ?? ''))}/${action}`);

export const actions: Actions = {
	invite: forward('/my/together/invite'),
	accept: about('accept'),
	decline: about('decline'),
	end: about('end'),
	cheer: about('cheer'),
	freeze: about('freeze')
};
