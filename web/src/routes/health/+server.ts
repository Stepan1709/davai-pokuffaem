import type { RequestHandler } from './$types';

/** For the checks of the container: the site is up. */
export const GET: RequestHandler = () => new Response('ok');
