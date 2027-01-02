/** The top of dishes: its questions and words. */
import { num } from './format.js';
import { goal } from './metrika.js';
import type { TopStep } from './types.js';

/** Those this dish is better than, and those it is worse than. */
export type Answers = { better: string[]; worse: string[] };

export async function askTop(slug: string, answers: Answers, skip = false): Promise<TopStep> {
	const reply = await fetch('/my/top/compare', {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ slug, ...answers, skip })
	});
	if (!reply.ok) throw new Error(String(reply.status));
	const step = (await reply.json()) as TopStep;
	if (step.place) goal('dish_compared');
	return step;
}

const WHERE = { dishes: 'блюд', desserts: 'десертов', drinks: 'напитков' };

/** «3-е место в вашем топе десертов, 8,5 из 10». */
export function placeWords(step: TopStep): string {
	if (!step.place || !step.group) return '';
	return `${step.place}-е место в вашем топе ${WHERE[step.group]}, ${num(step.points)} из 10`;
}
