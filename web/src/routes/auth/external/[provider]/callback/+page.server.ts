import { error, redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import { createApi } from '#lib/server/api.js';
import { localPath } from '#lib/server/page.js';
import { takeNext } from '#lib/server/next.js';
import { TOKEN_PAGE } from '#lib/server/headers.js';

/** The person comes back from another service: the API decides, we pass the result on. */
export const load: PageServerLoad = async (event) => {
	event.setHeaders(TOKEN_PAGE);
	const reply = await createApi(event).get<{ message?: string }>(
		`/auth/external/${encodeURIComponent(event.params.provider)}/callback${event.url.search}`
	);
	const location = reply.headers.get('location');
	if (reply.status >= 300 && reply.status < 400 && location) {
		const target = localPath(location);
		// After a sign-in the API leads to the main page; the person was going somewhere else.
		redirect(303, target === '/' ? takeNext(event.cookies) : target);
	}
	error(reply.status >= 400 ? reply.status : 400, reply.data?.message ?? 'Вход не удался.');
};
