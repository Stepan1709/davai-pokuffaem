import { fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';

export const load: PageServerLoad = async ({ parent, url }) => {
	const { session } = await parent();
	if (session.user) redirect(303, '/');
	return { reset: url.searchParams.has('reset') };
};

/** Only a path of this site: the API answers with one, never trust more. */
function local(target: string | null): string {
	return target && target.startsWith('/') && !target.startsWith('//') ? target : '/';
}

export const actions: Actions = {
	login: async (event) => {
		const form = await event.request.formData();
		const email = String(form.get('email') ?? '');
		const reply = await createApi(event).post<{ error?: string }>('/auth/login', {
			email,
			password: String(form.get('password') ?? '')
		});
		if (reply.status === 303) redirect(303, local(reply.headers.get('location')));
		if (reply.status === 429) {
			return fail(429, { email, error: 'Слишком много попыток. Попробуйте чуть позже.' });
		}
		return fail(reply.status === 422 ? 422 : 400, {
			email,
			error: reply.data?.error ?? 'Не удалось войти. Обновите страницу и попробуйте ещё раз.'
		});
	},

	external: async (event) => {
		const form = await event.request.formData();
		const reply = await createApi(event).post('/auth/external/start', {
			provider: String(form.get('provider') ?? ''),
			consent: form.get('consent') ? 'on' : undefined
		});
		const target = reply.headers.get('location');
		if (reply.status === 303 && target) redirect(303, target);
		return fail(400, { error: 'Этот способ входа сейчас недоступен.' });
	}
};
