import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

export type Option = { id: number; name: string; mark: number };
type Data = {
	left: number; marks: number; cuisines: Option[]; kinds: Option[];
	likes: string[]; dislikes: string[]; noticed: string[]; saved: boolean;
};

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/my/taste' + event.url.search);

export const actions: Actions = { default: forward('/my/taste') };
