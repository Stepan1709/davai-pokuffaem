import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** A product of the shared list ticked off or back, without leaving the page. */
export const POST: RequestHandler = async (event) => {
	const { key, bought } = (await event.request.json().catch(() => ({}))) as { key?: string; bought?: boolean };
	const path = `/boards/${encodeURIComponent(event.params.id)}/shopping/mark`;
	const reply = await createApi(event).post(path, { key: String(key ?? ''), bought: bought ? '1' : '0' });
	return new Response(null, { status: reply.status === 200 ? 204 : reply.status });
};
