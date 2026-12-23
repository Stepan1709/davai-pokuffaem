/** Tells the server that a dish was cooked, or takes it back. */
import type { Cooked } from './types.js';

export async function tellCooked(slug: string, on: boolean): Promise<Cooked> {
	const reply = await fetch('/cooked', {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ slug, on })
	});
	if (!reply.ok) throw new Error(String(reply.status));
	return (await reply.json()) as Cooked;
}
