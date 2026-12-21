/** The state of cooking mode: timers keep the moment they end, so a locked screen does not slow them. */

export interface Timer {
	step: number;
	end: number;
}

export interface CookState {
	step: number;
	checked: number[];
	timers: Timer[];
}

export function empty(): CookState {
	return { step: 0, checked: [], timers: [] };
}

export function restore(raw: string | null): CookState {
	try {
		const state = JSON.parse(raw ?? 'null');
		if (state && Array.isArray(state.checked) && Array.isArray(state.timers)) {
			return { step: Number(state.step) || 0, checked: state.checked, timers: state.timers };
		}
	} catch {
		// Damaged, or written by something else.
	}
	return empty();
}

export function stop(state: CookState, step: number): CookState {
	return { ...state, timers: state.timers.filter((timer) => timer.step !== step) };
}

export function start(state: CookState, step: number, minutes: number, now: number): CookState {
	const rest = stop(state, step);
	return { ...rest, timers: [...rest.timers, { step, end: now + minutes * 60000 }] };
}

export function left(timer: Timer, now: number): number {
	return Math.max(0, timer.end - now);
}

export function due(state: CookState, now: number): Timer[] {
	return state.timers.filter((timer) => left(timer, now) === 0);
}

export function clock(milliseconds: number): string {
	const seconds = Math.ceil(milliseconds / 1000);
	const rest = seconds % 60;
	return `${Math.floor(seconds / 60)}:${rest < 10 ? '0' : ''}${rest}`;
}

export function check(state: CookState, line: number, on: boolean): CookState {
	const others = state.checked.filter((item) => item !== line);
	return { ...state, checked: on ? [...others, line] : others };
}
