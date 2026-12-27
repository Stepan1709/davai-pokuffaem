import { fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import { TOKEN_PAGE } from '#lib/server/headers.js';
import { loadPage } from '#lib/server/page.js';
import type { Face } from '#lib/types.js';

type Data = { id: number; title: string; owner: Face; count: number; role: 'member' | 'guest' };
const path = (event: { params: { token: string } }) => '/boards/join/' + encodeURIComponent(event.params.token);

export const load: PageServerLoad = async (event) => {
	const { session } = await event.parent();
	const page = await loadPage<Data>(event, path(event));
	if (page.role === 'member') redirect(303, `/boards/${page.id}`);
	// The link lets people in, so it must not travel on to other sites or into searches.
	event.setHeaders({ ...TOKEN_PAGE, 'x-robots-tag': 'noindex' });
	return { ...page, signedIn: !!session.user, confirmed: !!session.user?.confirmed, here: event.url.pathname };
};

export const actions: Actions = {
	default: async (event) => {
		const reply = await createApi(event).post<{ id?: number; error?: string }>(path(event));
		if (reply.status === 200 && reply.data?.id) redirect(303, `/boards/${reply.data.id}`);
		return fail(reply.status >= 400 ? reply.status : 400, { error: reply.data?.error ?? 'Не удалось вступить. Обновите страницу и попробуйте ещё раз.' });
	}
};
