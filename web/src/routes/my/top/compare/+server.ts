import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';
import type { TopStep } from '#lib/types.js';

const SLUG = /^[a-z0-9-]{1,64}$/;
const slugs = (value: unknown): string[] => (Array.isArray(value) ? value.map(String).filter((one) => SLUG.test(one)).slice(0, 3) : []);

/** «Better or worse than that one?», answered without leaving the page. */
export const POST: RequestHandler = async (event) => {
	const sent = (await event.request.json().catch(() => ({}))) as Record<string, unknown>;
	const slug = String(sent.slug);
	if (!SLUG.test(slug)) return new Response(null, { status: 400 });
	const reply = await createApi(event).post<TopStep>(`/my/top/${slug}/compare`, {
		better: slugs(sent.better),
		worse: slugs(sent.worse),
		skip: sent.skip ? '1' : ''
	});
	return reply.status === 200 ? json(reply.data) : new Response(null, { status: reply.status });
};
