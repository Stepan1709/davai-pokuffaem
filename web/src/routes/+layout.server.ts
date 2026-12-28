import { error } from '@sveltejs/kit';
import type { LayoutServerLoad } from './$types';
import { CHOICE_COOKIE, parseChoice } from '#lib/metrika.js';
import { ApiUnavailable, createApi } from '#lib/server/api.js';
import { METRIKA_ID } from '#lib/server/metrika.js';

export const load: LayoutServerLoad = async (event) => {
	const theme = event.locals.theme;
	const metrika = METRIKA_ID ? { id: METRIKA_ID, choice: parseChoice(event.cookies.get(CHOICE_COOKIE)) } : null;
	try {
		const session = await createApi(event).session();
		// The token of forms stays on the server: forms are sent by it.
		return { theme, metrika, session: { user: session.user, providers: session.providers, csrf_token: '' } };
	} catch (cause) {
		if (cause instanceof ApiUnavailable) error(503, 'Сервис временно недоступен. Попробуйте чуть позже.');
		throw cause;
	}
};
