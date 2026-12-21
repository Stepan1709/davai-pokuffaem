import type { RequestHandler } from './$types';
import { API_URL } from '#lib/server/api.js';

/** The file of the person's own data: passed through with its cookie, never kept. */
export const GET: RequestHandler = async ({ request }) => {
	const response = await fetch(API_URL + '/profile/export', {
		headers: { cookie: request.headers.get('cookie') ?? '', origin: new URL(API_URL).origin }
	});
	const headers = new Headers();
	for (const name of ['content-type', 'content-disposition', 'cache-control']) {
		const value = response.headers.get(name);
		if (value) headers.set(name, value);
	}
	return new Response(response.body, { status: response.status, headers });
};
