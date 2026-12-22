import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';
import { localPath } from '#lib/server/page.js';

/** Follow a notice: it becomes read, then the browser goes where it points. */
export const GET: RequestHandler = async (event) => {
	const id = /^[0-9]{1,12}$/.test(event.params.id) ? event.params.id : '0';
	const reply = await createApi(event).get(`/my/notifications/${id}/open`);
	redirect(303, localPath(reply.headers.get('location'), '/my/notifications'));
};
