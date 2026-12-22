/**
 * Every form that posts to an action of its page is sent without reloading it: the page keeps its
 * place, the background stays still, and only the data is loaded again. A form opts out with
 * data-reload; data-reset empties it after it was sent (a comment box). Without JavaScript the
 * forms work as before.
 */
import { applyAction, deserialize } from '$app/forms';
import { goto, invalidateAll } from '$app/navigation';
import { inPlace, samePage } from './inplace.js';

async function send(event: SubmitEvent): Promise<void> {
	const form = event.target;
	if (event.defaultPrevented || !(form instanceof HTMLFormElement)) return;
	const submitter = event.submitter as HTMLButtonElement | HTMLInputElement | null;
	const method = submitter?.getAttribute('formmethod') ?? form.getAttribute('method') ?? 'get';
	const action = submitter?.getAttribute('formaction') ?? form.getAttribute('action');
	if (!inPlace(method, action) || form.hasAttribute('data-reload') || form.target) return;
	event.preventDefault();
	// A second press while the first is on its way does nothing.
	if (form.hasAttribute('aria-busy')) return;
	form.setAttribute('aria-busy', 'true');
	const address = new URL(action || location.href, location.href);
	address.hash = '';
	try {
		const reply = await fetch(address, {
			method: 'POST',
			body: new FormData(form, submitter),
			headers: { accept: 'application/json', 'x-sveltekit-action': 'true' },
			cache: 'no-store'
		});
		const result = deserialize(await reply.text());
		if (result.type === 'redirect') {
			const target = new URL(result.location, location.href);
			if (samePage(target, new URL(location.href))) {
				if (form.hasAttribute('data-reset')) form.reset();
				await goto(target, { reset: false, replace: true, invalidateAll: true });
				return;
			}
		} else if (result.type === 'success') {
			if (form.hasAttribute('data-reset')) form.reset();
			await invalidateAll();
		}
		await applyAction(result);
	} catch {
		// The answer did not come or could not be read: let the browser send it the old way.
		form.setAttribute('data-reload', '');
		HTMLFormElement.prototype.requestSubmit.call(form, submitter);
	} finally {
		form.removeAttribute('aria-busy');
	}
}

/** Starts listening; the returned function stops. */
export function sendInPlace(): () => void {
	const listener = (event: SubmitEvent) => void send(event);
	document.addEventListener('submit', listener);
	return () => document.removeEventListener('submit', listener);
}
