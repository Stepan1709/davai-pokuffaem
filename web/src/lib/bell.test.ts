import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Bell, melody, wav } from './bell.svelte.js';

/** Stands in for the <audio> of a browser: remembers what it was told, may refuse to play. */
class FakeAudio {
	static last: FakeAudio;
	static refuses = false;
	src = '';
	loop = false;
	paused = true;
	currentTime = 0;
	plays = 0;
	onended: (() => void) | null = null;
	constructor() {
		FakeAudio.last = this;
	}
	async play() {
		if (FakeAudio.refuses) throw Object.assign(new Error('no'), { name: 'NotAllowedError' });
		this.plays++;
		this.paused = false;
	}
	pause() {
		this.paused = true;
	}
}
let sizes: number[] = [];
const settled = () => new Promise((r) => setTimeout(r));
const playing = () => (FakeAudio.last.src === 'blob:0' ? 'first' : 'second');

beforeEach(() => {
	sizes = [];
	FakeAudio.refuses = false;
	vi.stubGlobal('Audio', FakeAudio);
	vi.spyOn(URL, 'createObjectURL').mockImplementation((file) => `blob:${sizes.push((file as Blob).size) - 1}`);
	vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
});
afterEach(() => vi.unstubAllGlobals());

describe('the files', () => {
	it('are WAV of the length asked for', () => {
		const file = new DataView(wav(2, () => 0.5));
		expect(String.fromCharCode(...new Uint8Array(file.buffer, 0, 4))).toBe('RIFF');
		expect(file.byteLength).toBe(44 + 2 * 22050 * 2);
		expect(file.getInt16(44, true)).toBe(16384);
	});
	it('have a loud melody that ends in silence, so that it can be repeated', () => {
		const levels = Array.from({ length: 26000 }, (_, i) => Math.abs(melody(i / 10000)));
		expect(Math.max(...levels)).toBeGreaterThan(0.6);
		expect(levels.at(-1)).toBeLessThan(0.02);
	});
});

describe('the sound of the timers', () => {
	it('is not heard while they run, rings by the same player at the end and stops', async () => {
		const bell = new Bell();
		bell.set('quiet');
		await settled();
		const player = FakeAudio.last;
		expect([playing(), player.loop, player.paused]).toEqual(['first', true, false]);
		// Every half a second the same: nothing starts over.
		bell.set('quiet');
		expect(player.plays).toBe(1);

		bell.set('ring');
		await settled();
		expect(FakeAudio.last).toBe(player);
		expect([playing(), player.loop, player.plays]).toEqual(['second', true, 2]);

		bell.set('off');
		expect(player.paused).toBe(true);
	});
	it('goes on after a call or another player has cut it off', async () => {
		const bell = new Bell();
		bell.set('ring');
		await settled();
		FakeAudio.last.pause();
		bell.set('ring');
		await settled();
		expect([FakeAudio.last.paused, FakeAudio.last.plays]).toEqual([false, 2]);
	});
	it('says when the browser wants a touch first, and rings at the touch', async () => {
		FakeAudio.refuses = true;
		const bell = new Bell();
		bell.set('ring');
		await settled();
		expect(bell.blocked).toBe(true);
		FakeAudio.refuses = false;
		bell.set('ring');
		expect(FakeAudio.last.plays).toBe(0);
		bell.touched();
		await settled();
		expect([bell.blocked, FakeAudio.last.plays]).toEqual([false, 1]);
	});
	it('can be tried, and the timers go on after it', async () => {
		const bell = new Bell();
		bell.set('quiet');
		bell.try();
		await settled();
		expect([playing(), FakeAudio.last.loop]).toEqual(['second', false]);
		bell.set('quiet');
		expect(playing()).toBe('second');
		FakeAudio.last.pause();
		FakeAudio.last.onended?.();
		await settled();
		expect([playing(), FakeAudio.last.paused]).toEqual(['first', false]);
	});
	it('a timer that ends during a trial is not missed', async () => {
		const bell = new Bell();
		bell.set('quiet');
		bell.try();
		bell.set('ring');
		await settled();
		expect([playing(), FakeAudio.last.loop, FakeAudio.last.paused]).toEqual(['second', true, false]);
	});
});
