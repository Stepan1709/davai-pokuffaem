import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** A like given or taken back from a card, without leaving the page. */
export const POST: RequestHandler = async (event) => {
	const { kind, target, on } = (await event.request.json().catch(() => ({}))) as { kind?: string; target?: string; on?: boolean };
	const path =
		kind === 'post' && /^[0-9]{1,12}$/.test(String(target))
			? `/p/${target}`
			: kind === 'comment' && /^[0-9]{1,12}$/.test(String(target))
				? `/comments/${target}`
				: kind === 'snap' && /^[0-9]{1,12}$/.test(String(target))
					? `/snaps/${target}`
				: kind === 'recipe' && /^[a-z0-9-]{1,64}$/.test(String(target))
					? `/recipe/${target}`
					: null;
	if (!path) return new Response(null, { status: 400 });
	const reply = await createApi(event).post(`${path}/${on ? 'like' : 'unlike'}`);
	// The API answers a like with a redirect back to the page or with «ok»; the rest are refusals.
	return new Response(null, { status: reply.status === 303 || reply.status === 200 ? 204 : reply.status });
};
