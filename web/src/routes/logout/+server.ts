import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

export const POST: RequestHandler = async (event) => {
	await createApi(event).post('/auth/logout');
	redirect(303, '/');
};
