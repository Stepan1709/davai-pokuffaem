/** Loading the data of a page from the API and passing forms to it. */
import { error, fail, redirect, type Action, type RequestEvent } from '@sveltejs/kit';
import { ApiUnavailable, createApi } from './api';

export type PageData<T> = T & { page: string };

/** Only a path of this site: an address from outside is never followed. */
export function localPath(target: string | null | undefined, fallback = '/'): string {
	// Browsers read a backslash as a slash, so «/\\site» would lead away as well.
	return target && /^\/(?![/\\])/.test(target) ? target : fallback;
}

function loginAddress(event: RequestEvent): string {
	return '/auth/login?next=' + wanted(event);
}

function wanted(event: RequestEvent): string {
	return encodeURIComponent(event.url.pathname + event.url.search);
}

export async function loadPage<T extends object>(
	event: RequestEvent,
	path: string
): Promise<PageData<T>> {
	const api = createApi(event);
	let reply;
	try {
		reply = await api.get<PageData<T>>(path);
	} catch (cause) {
		if (cause instanceof ApiUnavailable) error(503, 'Сервис временно недоступен. Попробуйте чуть позже.');
		throw cause;
	}
	if (reply.status === 200) return reply.data;
	if (reply.status === 401 || reply.status === 403) {
		// A guest is sent to sign in, a signed-in person is told they may not.
		const { user } = await api.session();
		if (!user) redirect(303, loginAddress(event));
		// Until the address is confirmed the way there is the letter, not a refusal.
		if (!user.confirmed) redirect(303, '/auth/pending?next=' + wanted(event));
		error(403, 'Недостаточно прав для этой страницы.');
	}
	if (reply.status === 404) error(404, 'Такой страницы нет.');
	if (reply.status === 429) error(429, 'Слишком много запросов. Попробуйте чуть позже.');
	error(reply.status >= 500 ? 502 : reply.status, 'Не удалось загрузить страницу.');
}

type Fields = Record<string, string | string[] | undefined>;

/** The form as it goes to the API: with its files when it has any, as plain fields otherwise. */
export function payloadOf(form: FormData): Fields | FormData {
	let files = false;
	const parts = new FormData();
	for (const [key, value] of form) {
		if (typeof value === 'string') parts.append(key, value);
		else if (value.size > 0) {
			files = true;
			parts.append(key, value, value.name);
		}
	}
	return files ? parts : fieldsOf(form);
}

export function fieldsOf(form: FormData): Fields {
	const fields: Fields = {};
	for (const key of new Set(form.keys())) {
		const values = form.getAll(key).filter((value): value is string => typeof value === 'string');
		fields[key] = values.length > 1 ? values : values[0];
	}
	return fields;
}

/**
 * An action that sends the form to the API as it is. A redirect of the API becomes ours,
 * the data of a refused form (its errors and what was typed) goes back to the same page.
 */
export function forward(
	path: string | ((event: RequestEvent, form: FormData) => string),
	options: { follow?: (location: string, event: RequestEvent) => string } = {}
): Action {
	return async (event) => {
		const form = await event.request.formData();
		const target = typeof path === 'string' ? path : path(event, form);
		const reply = await createApi(event).post<Record<string, unknown> | null>(target, payloadOf(form));
		const location = reply.headers.get('location');
		if (reply.status >= 300 && reply.status < 400 && location) {
			redirect(303, options.follow ? options.follow(location, event) : localPath(location));
		}
		if (reply.status >= 200 && reply.status < 300) return { ok: true, ...(reply.data ?? {}) };
		if (reply.status === 429) {
			return fail(429, { error: 'Слишком много попыток. Попробуйте чуть позже.' });
		}
		const data = reply.data ?? {};
		const detail = typeof data.detail === 'string' ? data.detail : undefined;
		return fail(reply.status >= 400 && reply.status < 600 ? reply.status : 400, {
			...data,
			error: (data.error as string | undefined) ?? detail ?? 'Не удалось выполнить действие.'
		});
	};
}
