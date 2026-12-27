import { describe, expect, it } from 'vitest';
import { check, clock, due, empty, left, restore, start, stop } from './cook';

describe('cooking timers', () => {
	it('count from the clock, not from ticks', () => {
		const state = start(start(empty(), 0, 600, 1000), 2, 60, 1000);
		// Half an hour of a locked screen later both are over; before that each has its own rest.
		expect(state.timers.map((timer) => left(timer, 31000))).toEqual([570_000, 30_000]);
		expect(due(state, 1_801_000).map((timer) => timer.step)).toEqual([0, 2]);
	});

	it('keep one timer per step and can be removed', () => {
		const state = start(start(empty(), 1, 300, 0), 1, 300, 9000);
		expect(state.timers).toHaveLength(1);
		expect(stop(state, 1).timers).toEqual([]);
	});

	it('survive a reload, and bad data is ignored', () => {
		const state = start(empty(), 1, 90, 0);
		expect(restore(JSON.stringify(state))).toEqual(state);
		for (const raw of [null, '{', '[1]', '{"timers": 5}', '"x"']) expect(restore(raw)).toEqual(empty());
	});

	it('show minutes and seconds', () => {
		expect([0, 1, 59000, 61000, 3600000].map(clock)).toEqual(['0:00', '0:01', '0:59', '1:01', '60:00']);
	});

	it('marks of ingredients are kept once and can be taken off', () => {
		let state = check(check(empty(), 2, true), 2, true);
		expect(state.checked).toEqual([2]);
		state = check(state, 2, false);
		expect(state.checked).toEqual([]);
	});
});
