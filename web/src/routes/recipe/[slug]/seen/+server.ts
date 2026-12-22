import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** The page was opened: the browser says so once, preloading never does. */
export const POST: RequestHandler = async (event) => {
	await createApi(event).post(`/views/recipe/${encodeURIComponent(event.params.slug)}`);
	return new Response(null, { status: 204 });
};
