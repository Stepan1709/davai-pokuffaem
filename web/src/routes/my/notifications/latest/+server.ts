import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** What the bell shows: the newest notices and how many are unread. */
export const GET: RequestHandler = async (event) => {
	const reply = await createApi(event).get('/api/notifications');
	return reply.status === 200 ? json(reply.data) : json({ unread: 0, rows: [] }, { status: reply.status });
};
