/** Tells the server that a dish was cooked, or takes it back. */
import { goal } from './metrika.js';
import type { Cooked, Opinion } from './types.js';

export async function tellCooked(slug: string, on: boolean): Promise<Cooked> {
	const reply = await fetch('/cooked', {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ slug, on })
	});
	if (!reply.ok) throw new Error(String(reply.status));
	if (on) goal('cooked');
	return (await reply.json()) as Cooked;
}

/** Tells whether a cooked dish was liked; an empty answer takes the former one back. */
export async function tellOpinion(slug: string, value: Opinion | ''): Promise<void> {
	const reply = await fetch('/opinions', {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ slug, value })
	});
	if (!reply.ok) throw new Error(String(reply.status));
	if (value) goal('opinion');
}
