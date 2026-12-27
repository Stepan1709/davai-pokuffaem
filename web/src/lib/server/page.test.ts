import type { RequestEvent } from '@sveltejs/kit';
import { describe, expect, it } from 'vitest';
import { loadPage } from './page.js';

/** A page that the API refuses, opened by this person. */
async function refused(user: object | null): Promise<{ status?: number; location?: string }> {
	const answers = [
		new Response('{"detail":"no"}', { status: 403, headers: { 'content-type': 'application/json' } }),
		new Response(JSON.stringify({ csrf_token: 'tok', user, providers: [] }), { headers: { 'content-type': 'application/json' } })
	];
	const event = {
		request: new Request('http://site.test/my/recipes?x=1'),
		url: new URL('http://site.test/my/recipes?x=1'),
		getClientAddress: () => '10.0.0.7',
		cookies: {},
		fetch: async () => answers.shift()!
	} as unknown as RequestEvent;
	return loadPage(event, '/my/recipes').then(
		() => ({}),
		(thrown: { status: number; location?: string }) => thrown
	);
}

describe('a page that one may not open', () => {
	it('sends a guest to sign in and back', async () => {
		expect(await refused(null)).toMatchObject({ status: 303, location: '/auth/login?next=%2Fmy%2Frecipes%3Fx%3D1' });
	});
	it('sends one whose address is not confirmed to the letter, and back after it', async () => {
		expect(await refused({ confirmed: false })).toMatchObject({ status: 303, location: '/auth/pending?next=%2Fmy%2Frecipes%3Fx%3D1' });
	});
	it('is refused to anyone else', async () => {
		const answer = await refused({ confirmed: true });
		expect(answer.status).toBe(403);
		expect(answer.location).toBeUndefined();
	});
});
