import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** What the reader had on screen: "post:12,recipe:5". */
export const POST: RequestHandler = async (event) => {
	const items = (await event.request.text()).slice(0, 2000);
	await createApi(event).post('/feed/seen', { items });
	return new Response(null, { status: 204 });
};
