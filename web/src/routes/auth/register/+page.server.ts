import { redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';

type Data = { errors: Record<string, string>; email: string };

export const load: PageServerLoad = async (event) => {
	const { session } = await event.parent();
	if (session.user) redirect(303, '/');
	return loadPage<Data>(event, '/auth/register');
};

export const actions: Actions = {
	register: forward('/auth/register'),
	external: forward('/auth/external/start')
};
