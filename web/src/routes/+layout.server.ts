import { error } from '@sveltejs/kit';
import type { LayoutServerLoad } from './$types';
import { ApiUnavailable, createApi } from '#lib/server/api.js';

export const load: LayoutServerLoad = async (event) => {
	const theme = event.locals.theme;
	try {
		const session = await createApi(event).session();
		// The token of forms stays on the server: forms are sent by it.
		return { theme, session: { user: session.user, providers: session.providers, csrf_token: '' } };
	} catch (cause) {
		if (cause instanceof ApiUnavailable) error(503, 'Сервис временно недоступен. Попробуйте чуть позже.');
		throw cause;
	}
};
