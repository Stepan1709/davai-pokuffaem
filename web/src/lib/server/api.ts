import type { Cookies, RequestEvent } from '@sveltejs/kit';
import type { Session } from '#lib/types.js';
import {
	applyToJar,
	cookieHeader,
	parseCookieHeader,
	parseSetCookie,
	type SetCookie
} from './cookies';

// Where the Python service listens; compose sets it to the address inside its network.
export const API_URL = (process.env.API_URL ?? 'http://127.0.0.1:8001').replace(/\/$/, '');

export interface Reply<T = unknown> {
	status: number;
	data: T;
	headers: Headers;
}

export class ApiUnavailable extends Error {}

export type Body = Record<string, string | string[] | undefined>;

function toForm(fields: Body): URLSearchParams {
	const form = new URLSearchParams();
	for (const [key, value] of Object.entries(fields)) {
		if (value === undefined) continue;
		for (const item of Array.isArray(value) ? value : [value]) form.append(key, item);
	}
	return form;
}

function relay(cookies: Cookies, cookie: SetCookie, secureConnection: boolean): void {
	if (cookie.maxAge !== undefined && cookie.maxAge <= 0) {
		cookies.delete(cookie.name, { path: cookie.path });
		return;
	}
	cookies.set(cookie.name, cookie.value, {
		path: cookie.path,
		maxAge: cookie.maxAge,
		httpOnly: cookie.httpOnly,
		// The API marks cookies Secure; a plain-http address of the developer's machine is
		// treated as secure by browsers, anything else keeps the flag it was given.
		secure: cookie.secure && secureConnection,
		sameSite: cookie.sameSite
	});
}

/**
 * The calls of one request of a visitor to the API. The cookies of the visitor go there, the
 * cookies it sets come back to the browser, and the next call already sees them.
 */
export function createApi(event: RequestEvent, fetcher: typeof fetch = event.fetch) {
	const jar = parseCookieHeader(event.request.headers.get('cookie'));
	let token: string | undefined;

	function address(): string | undefined {
		try {
			return event.getClientAddress();
		} catch {
			return undefined;
		}
	}

	async function call<T>(
		method: string,
		path: string,
		options: { form?: Body | FormData; token?: string } = {}
	): Promise<Reply<T>> {
		const headers: Record<string, string> = {
			accept: 'application/json',
			cookie: cookieHeader(jar),
			// The API checks that a form comes from its own address; the browser checks are ours.
			origin: new URL(API_URL).origin
		};
		const client = address();
		if (client) headers['x-forwarded-for'] = client;
		if (options.token) headers['x-csrf-token'] = options.token;
		let body: URLSearchParams | FormData | undefined;
		if (options.form instanceof FormData) {
			// Files: the boundary of the parts is set by fetch itself.
			body = options.form;
		} else if (options.form) {
			body = toForm(options.form);
			headers['content-type'] = 'application/x-www-form-urlencoded';
		}
		let response: Response;
		try {
			response = await fetcher(API_URL + path, { method, headers, body, redirect: 'manual' });
		} catch (error) {
			throw new ApiUnavailable(String(error));
		}
		const secureConnection = event.url.protocol === 'https:' || event.url.hostname !== 'localhost';
		for (const header of response.headers.getSetCookie()) {
			const cookie = parseSetCookie(header);
			if (!cookie) continue;
			applyToJar(jar, cookie);
			relay(event.cookies, cookie, secureConnection);
		}
		let data: unknown = null;
		if (response.headers.get('content-type')?.includes('application/json')) {
			data = await response.json();
		}
		return { status: response.status, data: data as T, headers: response.headers };
	}

	return {
		get: <T>(path: string) => call<T>('GET', path),
		/** A form is sent with the token of the session, which is asked for again every time. */
		async post<T>(path: string, form: Body | FormData = {}): Promise<Reply<T>> {
			token ??= (await call<Pick<Session, 'csrf_token'>>('GET', '/api/token')).data.csrf_token;
			return call<T>('POST', path, { form, token });
		},
		/** Never fails on a missing session: a new visitor gets one. */
		async session(): Promise<Session> {
			const reply = await call<Session>('GET', '/api/session');
			if (reply.status !== 200) throw new ApiUnavailable(`session ${reply.status}`);
			token = reply.data.csrf_token;
			return reply.data;
		},
		call
	};
}

export type Api = ReturnType<typeof createApi>;
