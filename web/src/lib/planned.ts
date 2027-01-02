/** Puts a recipe on a day of one's plan. Answers with what is wrong, or with nothing. */
import { goal } from './metrika.js';

const FAILED = 'Не получилось, попробуйте ещё раз.';

export async function putOnDay(slug: string, day: string, servings?: number): Promise<string> {
	const reply = await fetch(`/my/plan/for/${encodeURIComponent(slug)}`, {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ day, servings })
	}).catch(() => null);
	if (reply?.ok) {
		goal('plan_add');
		return '';
	}
	return ((await reply?.json().catch(() => null)) as { error?: string } | null)?.error ?? FAILED;
}
