/** The words and the dates of the plan of a week. Days come as «2027-01-04». */
import { dishes, num } from './format.js';
import type { Plan, PlanDay } from './types.js';

const weekday = new Intl.DateTimeFormat('ru', { weekday: 'long', timeZone: 'UTC' });
const dayMonth = new Intl.DateTimeFormat('ru', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const at = (day: string) => new Date(day + 'T00:00:00Z');

export function shift(day: string, days: number): string {
	const date = at(day);
	date.setUTCDate(date.getUTCDate() + days);
	return date.toISOString().slice(0, 10);
}

/** «Понедельник, 4 января». */
export function dayTitle(day: string): string {
	const name = weekday.format(at(day));
	return `${name[0].toUpperCase()}${name.slice(1)}, ${dayMonth.format(at(day))}`;
}

/** «4–10 января» or «28 декабря – 3 января». */
export function weekTitle(monday: string): string {
	const sunday = shift(monday, 6);
	const last = dayMonth.format(at(sunday));
	return monday.slice(0, 7) === sunday.slice(0, 7) ? `${at(monday).getUTCDate()}–${last}` : `${dayMonth.format(at(monday))} – ${last}`;
}

/** Days a dish can be put on: from today to the end of the next week. */
export function openDays(today: string, thisWeek: string): string[] {
	const end = shift(thisWeek, 14);
	const found: string[] = [];
	for (let day = today; day < end; day = shift(day, 1)) found.push(day);
	return found;
}

const FACTS = [['kcal', 'ккал'], ['protein', 'белки'], ['fat', 'жиры'], ['carbs', 'углеводы']] as const;

/** What a portion of each dish of the day comes to, beside the goals of the questionnaire. */
export function dayFacts(day: PlanDay, goals: Plan['goals']): string[] {
	return FACTS.flatMap(([key, name]) => {
		const value = day.total[key];
		if (value === undefined) return [];
		const goal = goals[key] ? ` из ${num(goals[key])}` : '';
		return [key === 'kcal' ? `${num(value)}${goal} ${name}` : `${name} ${num(value)}${goal} г`];
	});
}

/** What was done by a button over the week. */
export function done(form: Record<string, unknown> | null): string {
	if (typeof form?.filled === 'number') return form.filled ? `Добавили: ${dishes(form.filled)}.` : 'Не нашлось, чем заполнить: подходящие блюда уже в плане или приготовлены недавно.';
	if (typeof form?.copied === 'number') return form.copied ? `Повторили: ${dishes(form.copied)}.` : 'Повторять нечего: эти блюда уже в плане.';
	return '';
}
