import { describe, expect, it } from 'vitest';
import { dayFacts, dayTitle, done, openDays, shift, weekTitle } from './plan.js';
import type { PlanDay } from './types.js';

describe('the plan of a week', () => {
	it('names days and weeks', () => {
		expect(dayTitle('2027-01-04')).toBe('Понедельник, 4 января');
		expect(weekTitle('2027-01-04')).toBe('4–10 января');
		expect(weekTitle('2026-12-28')).toBe('28 декабря – 3 января');
	});
	it('offers days from today to the end of the next week', () => {
		const days = openDays('2027-01-02', '2026-12-28');
		expect([days[0], days.at(-1), days.length]).toEqual(['2027-01-02', '2027-01-10', 9]);
		expect(shift('2027-03-01', -1)).toBe('2027-02-28');
	});
	it('tells a day beside the goals, and without them', () => {
		const day: PlanDay = { day: '2027-01-04', past: false, dishes: [], total: { kcal: 900, protein: 40, fat: 30, carbs: 100 } };
		expect(dayFacts(day, {})).toEqual(['900 ккал', 'белки 40 г', 'жиры 30 г', 'углеводы 100 г']);
		expect(dayFacts(day, { kcal: 1800 })[0]).toMatch(/^900 из 1\s800 ккал$/);
		expect(dayFacts({ ...day, total: {} }, { kcal: 1800 })).toEqual([]);
	});
	it('says what a button did', () => {
		expect(done({ filled: 3 })).toBe('Добавили: 3 блюда.');
		expect(done({ copied: 0 })).toMatch(/нечего/);
		expect(done(null)).toBe('');
	});
});
