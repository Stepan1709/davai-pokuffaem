import type { RequestHandler } from './$types';
import { createApi } from '#lib/server/api.js';

/** The answer from the window in the corner: no page change. */
export const POST: RequestHandler = async (event) => {
	const form = await event.request.formData();
	const reply = await createApi(event).post<{ error?: string }>('/feedback', {
		text: String(form.get('text') ?? ''),
		inline: '1'
	});
	if (reply.status === 204) return new Response(null, { status: 204 });
	const message = reply.status === 429 ? 'Слишком много попыток. Попробуйте позже.' : (reply.data?.error ?? '');
	return new Response(message || 'Не удалось отправить, попробуйте позже.', { status: reply.status === 422 ? 422 : 400 });
};
