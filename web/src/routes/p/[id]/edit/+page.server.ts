import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { PostForm } from '#lib/server/posts.js';

const id = (event: { params: { id?: string } }) => (/^[0-9]{1,12}$/.test(event.params.id ?? '') ? event.params.id : '0');

export const load: PageServerLoad = (event) => loadPage<PostForm>(event, `/p/${id(event)}/edit`);

export const actions: Actions = { default: forward((event) => `/p/${id(event)}/edit`) };
