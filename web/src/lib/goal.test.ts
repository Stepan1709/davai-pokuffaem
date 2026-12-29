import { describe, expect, it } from 'vitest';
import { newDishes, plan, progress } from './goal.js';
import type { OwnGoal } from './types.js';

const goal = (changes: Partial<OwnGoal>): OwnGoal => ({ year: 2027, target: 50, count: 12, done: false, ahead: false, over: false, hidden: false, lead: 0, ...changes });

describe('a goal for the year', () => {
	it('says how it goes', () => {
		expect(plan(goal({}))).toBe('Идёте по плану');
		expect(plan(goal({ lead: -2 }))).toBe('Отстаёте на 2');
		expect(plan(goal({ lead: 3 }))).toBe('Опережаете план на 3');
		expect(plan(goal({ done: true, lead: 9 }))).toBe('Цель достигнута!');
		expect(plan(goal({ ahead: true, count: 0 }))).toBe('Начнётся 1 января');
	});
	it('fills the line up to its end and no further', () => {
		expect([0, 25, 50, 80].map((count) => progress({ count, target: 50 }))).toEqual([0, 50, 100, 100]);
	});
	it('counts dishes in words', () => {
		expect([1, 3, 12].map(newDishes)).toEqual(['1 новое блюдо', '3 новых блюда', '12 новых блюд']);
	});
});
