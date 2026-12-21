import type { PageServerLoad } from './$types';
import { loadPage } from '#lib/server/page.js';

type Data = { messages: [{ id: number; text: string; created_at: string }, string | null][] };

export const load: PageServerLoad = (event) => loadPage<Data>(event, '/admin/feedback');
