import type { RequestEvent } from '@sveltejs/kit';
import { API_URL } from './api';

/** A file from the API (a CSV, a table) passed to the browser with the cookies of the visitor. */
export async function download(event: RequestEvent, path: string): Promise<Response> {
	const response = await fetch(API_URL + path, {
		headers: { cookie: event.request.headers.get('cookie') ?? '', origin: new URL(API_URL).origin }
	});
	const headers = new Headers();
	for (const name of ['content-type', 'content-disposition', 'cache-control']) {
		const value = response.headers.get(name);
		if (value) headers.set(name, value);
	}
	return new Response(response.body, { status: response.status, headers });
}
