import type { Actions, PageServerLoad } from './$types';
import { forward, loadPage } from '#lib/server/page.js';
import type { PostForm } from '#lib/server/posts.js';

export const load: PageServerLoad = (event) => loadPage<PostForm>(event, '/posts/new' + event.url.search);

export const actions: Actions = { default: forward('/posts') };
