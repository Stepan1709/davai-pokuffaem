import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** The post was opened: the browser says so once, preloading never does. */
export const POST: RequestHandler = async (event) => {
	if (/^[0-9]{1,12}$/.test(event.params.id)) await createApi(event).post(`/views/post/${event.params.id}`);
	return new Response(null, { status: 204 });
};
