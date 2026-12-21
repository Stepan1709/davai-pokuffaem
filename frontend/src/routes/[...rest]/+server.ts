/**
 * Pages that are not made here yet are taken from the Python service as they are.
 * Every migrated page removes a use of this; the whole file goes when none is left.
 */
import type { RequestHandler } from '@sveltejs/kit';
import { API_URL } from '#lib/server/api.js';

const HOP = new Set(['connection', 'keep-alive', 'transfer-encoding', 'content-length', 'host']);

const forward: RequestHandler = async ({ request, url, getClientAddress }) => {
	// The data of the API is for this service only; the browser has no door to it.
	if (url.pathname.startsWith('/api/')) return new Response('Not found', { status: 404 });
	const headers = new Headers();
	for (const [name, value] of request.headers) {
		if (!HOP.has(name)) headers.set(name, value);
	}
	// The API compares the origin of a form with its own address.
	if (headers.has('origin')) headers.set('origin', new URL(API_URL).origin);
	headers.delete('referer');
	try {
		headers.set('x-forwarded-for', getClientAddress());
	} catch {
		// Not known in some setups: the API then sees this service.
	}
	const hasBody = request.method !== 'GET' && request.method !== 'HEAD';
	const response = await fetch(API_URL + url.pathname + url.search, {
		method: request.method,
		headers,
		body: hasBody ? request.body : undefined,
		// @ts-expect-error: a streamed request body needs this in Node
		duplex: 'half',
		redirect: 'manual'
	});
	const out = new Headers();
	for (const [name, value] of response.headers) {
		if (!HOP.has(name) && name !== 'set-cookie' && name !== 'content-encoding') {
			out.set(name, value);
		}
	}
	for (const cookie of response.headers.getSetCookie()) out.append('set-cookie', cookie);
	return new Response(response.body, { status: response.status, headers: out });
};

export const GET = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
