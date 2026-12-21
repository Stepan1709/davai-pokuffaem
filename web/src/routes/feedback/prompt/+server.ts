import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** Whether to ask this visitor for feedback now; the server decides and remembers it asked. */
export const GET: RequestHandler = async (event) => {
	const reply = await createApi(event).get('/feedback/prompt');
	return new Response(null, { status: reply.status === 200 ? 200 : 204 });
};
