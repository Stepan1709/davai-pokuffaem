import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { rememberNext } from '#lib/server/next.js';
import { forward, loadPage, localPath } from '#lib/server/page.js';

type Data = { errors: Record<string, string>; email: string };

export const load: PageServerLoad = async (event) => {
	const { session } = await event.parent();
	if (session.user) redirect(303, localPath(event.url.searchParams.get('next')));
	const next = rememberNext(event.cookies, event.url);
	return { ...(await loadPage<Data>(event, '/auth/register')), next };
};

export const actions: Actions = {
	register: forward('/auth/register'),
	external: forward('/auth/external/start')
};
