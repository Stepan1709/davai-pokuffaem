/** «Подойдёт вам»: the look of a percent and what is asked of a newcomer. */
import { plural } from './format.js';

export type Level = 'great' | 'fair' | 'low' | 'none';

export function level(percent: number): Level {
	if (percent === 0) return 'none';
	return percent >= 70 ? 'great' : percent >= 40 ? 'fair' : 'low';
}

/** «Отметьте ещё 3 блюда». */
export const missing = (left: number) => `Отметьте ещё ${plural(left, 'блюдо', 'блюда', 'блюд')}`;

/** What marking a taste does at each press: nothing, liked, not liked, and nothing again. */
export const next = (mark: number) => (mark === 0 ? 1 : mark === 1 ? -1 : 0);
