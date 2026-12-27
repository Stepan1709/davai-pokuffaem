import { fail, redirect } from '@sveltejs/kit';
import type { Actions, PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import { rememberNext, takeNext } from '#lib/server/next.js';
import { forward, localPath } from '#lib/server/page.js';

export const load: PageServerLoad = async ({ parent, url, cookies }) => {
	const { session } = await parent();
	if (session.user) redirect(303, localPath(url.searchParams.get('next')));
	return { reset: url.searchParams.has('reset'), next: rememberNext(cookies, url) };
};

export const actions: Actions = {
	login: async (event) => {
		const form = await event.request.formData();
		const email = String(form.get('email') ?? '');
		const reply = await createApi(event).post<{ error?: string }>('/auth/login', {
			email,
			password: String(form.get('password') ?? '')
		});
		if (reply.status === 303) {
			const next = event.url.searchParams.get('next');
			takeNext(event.cookies);
			redirect(303, localPath(next ?? reply.headers.get('location')));
		}
		if (reply.status === 429) {
			return fail(429, { email, error: 'Слишком много попыток. Попробуйте чуть позже.' });
		}
		return fail(reply.status === 422 ? 422 : 400, {
			email,
			error: reply.data?.error ?? 'Не удалось войти. Обновите страницу и попробуйте ещё раз.'
		});
	},

	external: forward('/auth/external/start')
};
