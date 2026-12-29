/** The words of a goal for the year. */
import { plural } from './format.js';
import type { Goal, OwnGoal } from './types.js';

export const newDishes = (count: number) => plural(count, 'новое блюдо', 'новых блюда', 'новых блюд');

/** Easy to choose from: once a month, every other week, every week. */
export const PRESETS: [number, string][] = [[12, 'раз в месяц'], [26, 'раз в две недели'], [52, 'раз в неделю']];

/** How it goes, for the owner alone. */
export function plan(goal: OwnGoal): string {
	if (goal.ahead) return 'Начнётся 1 января';
	if (goal.done) return 'Цель достигнута!';
	if (goal.lead > 0) return `Опережаете план на ${goal.lead}`;
	return goal.lead === 0 ? 'Идёте по плану' : `Отстаёте на ${-goal.lead}`;
}

export const progress = (goal: Pick<Goal, 'count' | 'target'>) => Math.min(100, Math.round((goal.count / goal.target) * 100));
