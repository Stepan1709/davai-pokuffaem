import { describe, expect, it } from 'vitest';
import type { RequestEvent } from '@sveltejs/kit';
import { createApi } from './api';

class Jar {
	set: Record<string, string> = {};
	deleted: string[] = [];
	set_(name: string, value: string) {
		this.set[name] = value;
	}
}

function event(cookie: string | null, jar: Jar): RequestEvent {
	return {
		request: new Request('http://localhost/x', { headers: cookie ? { cookie } : {} }),
		url: new URL('http://localhost:8000/x'),
		getClientAddress: () => '10.0.0.7',
		cookies: {
			set: (name: string, value: string) => jar.set_(name, value),
			delete: (name: string) => jar.deleted.push(name)
		}
	} as unknown as RequestEvent;
}

function answers(...replies: Response[]) {
	const calls: { url: string; init: RequestInit }[] = [];
	const fetcher = (async (url: string, init: RequestInit) => {
		calls.push({ url, init });
		return replies.shift()!;
	}) as unknown as typeof fetch;
	return { calls, fetcher };
}

const session = (extra: HeadersInit = {}) =>
	new Response(JSON.stringify({ csrf_token: 'tok', user: null, providers: [] }), {
		headers: { 'content-type': 'application/json', ...extra }
	});

describe('calls to the API', () => {
	it('sends the cookies and the address of the visitor, and its own origin', async () => {
		const { calls, fetcher } = answers(session());
		await createApi(event('session=1; theme=dark', new Jar()), fetcher).session();
		const headers = calls[0].init.headers as Record<string, string>;
		expect(headers.cookie).toBe('session=1; theme=dark');
		expect(headers['x-forwarded-for']).toBe('10.0.0.7');
		expect(headers.origin).toBe('http://127.0.0.1:8001');
		expect(calls[0].init.redirect).toBe('manual');
	});

	it('hands a new session to the browser and uses it at once', async () => {
		const jar = new Jar();
		const { calls, fetcher } = answers(
			session({ 'set-cookie': 'session=fresh; HttpOnly; Path=/; Max-Age=60' }),
			new Response(null, { status: 303 })
		);
		const api = createApi(event(null, jar), fetcher);
		await api.post('/auth/logout');
		expect(jar.set.session).toBe('fresh');
		const second = calls[1].init.headers as Record<string, string>;
		expect(second.cookie).toBe('session=fresh');
		expect(second['x-csrf-token']).toBe('tok');
	});

	it('sends a form as form fields, repeated for lists', async () => {
		const { calls, fetcher } = answers(session(), new Response(null, { status: 200 }));
		await createApi(event('session=1', new Jar()), fetcher).post('/x', {
			a: '1',
			b: ['x', 'y'],
			c: undefined
		});
		expect(String(calls[1].init.body)).toBe('a=1&b=x&b=y');
	});

	it('removes a cookie that the API removes', async () => {
		const jar = new Jar();
		const { fetcher } = answers(session(), new Response(null, { status: 303, headers: { 'set-cookie': 'session=; Max-Age=0; Path=/' } }));
		await createApi(event('session=1', jar), fetcher).post('/auth/logout');
		expect(jar.deleted).toEqual(['session']);
	});

	it('reports an API that does not answer', async () => {
		const fetcher = (async () => {
			throw new TypeError('fetch failed');
		}) as unknown as typeof fetch;
		await expect(createApi(event(null, new Jar()), fetcher).session()).rejects.toThrow();
	});
});
