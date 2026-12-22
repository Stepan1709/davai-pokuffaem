import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** Mark every notice read, from the bell. */
export const POST: RequestHandler = async (event) => {
	const reply = await createApi(event).post('/api/notifications/read');
	return new Response(null, { status: reply.status === 204 ? 204 : 400 });
};
