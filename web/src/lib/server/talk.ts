/** The forms of likes and comments, the same under a recipe and under a post. */
import { isActionFailure, type Action, type Actions, type RequestEvent } from '@sveltejs/kit';
import { forward } from './page.js';

const comment = (form: FormData) => {
	const id = String(form.get('comment') ?? '');
	return /^[0-9]{1,12}$/.test(id) ? id : '0';
};

/** A refused form says where it came from, so the page shows its error in that place. */
export function tagged(action: Action, name: string): Action {
	return async (event) => {
		const result = await action(event);
		if (isActionFailure(result) && result.data && typeof result.data === 'object') {
			(result.data as Record<string, unknown>)[name] = true;
		}
		return result;
	};
}

/** `base` is the address of the recipe or the post in the API, without a slash at the end. */
export function talkActions(base: (event: RequestEvent) => string): Actions {
	const actions: Actions = {
		like: forward((event) => `${base(event)}/like`),
		unlike: forward((event) => `${base(event)}/unlike`),
		comment: forward((event) => `${base(event)}/comments`),
		commentLike: forward((_event, form) => `/comments/${comment(form)}/like`),
		commentUnlike: forward((_event, form) => `/comments/${comment(form)}/unlike`),
		commentDelete: forward((_event, form) => `/comments/${comment(form)}/delete`),
		commentReport: forward((_event, form) => `/comments/${comment(form)}/report`)
	};
	return Object.fromEntries(Object.entries(actions).map(([name, action]) => [name, tagged(action, 'talk')]));
}
