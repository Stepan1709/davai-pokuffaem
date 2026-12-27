/**
 * The sound of a timer, played as music is, by one <audio> of the page.
 *
 * Tones made by the page itself are silent on an iPhone switched to vibration, and a phone puts
 * a page with nothing to play to sleep. So while a timer runs a track that cannot be heard is
 * played, and when it ends, the melody: a phone lets the same <audio> go on without a new touch.
 */
export type Sound = 'off' | 'quiet' | 'ring';

const RATE = 22050;
/** The melody: when a note starts, in seconds, and its pitch; then a pause, and again. */
const NOTES: [number, number][] = [[0, 880], [0.22, 1109], [0.44, 1319], [0.66, 1760], [1.2, 1319], [1.42, 1760]];
const MELODY_SECONDS = 2.6;
const QUIET_SECONDS = 5;

/** A WAV file of one channel, 16 bits. `level` is from -1 to 1. */
export function wav(seconds: number, level: (at: number) => number): ArrayBuffer {
	const count = Math.round(seconds * RATE);
	const view = new DataView(new ArrayBuffer(44 + count * 2));
	const word = (at: number, text: string) => [...text].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
	word(0, 'RIFF');
	view.setUint32(4, 36 + count * 2, true);
	word(8, 'WAVEfmt ');
	view.setUint32(16, 16, true);
	view.setUint16(20, 1, true);
	view.setUint16(22, 1, true);
	view.setUint32(24, RATE, true);
	view.setUint32(28, RATE * 2, true);
	view.setUint16(32, 2, true);
	view.setUint16(34, 16, true);
	word(36, 'data');
	view.setUint32(40, count * 2, true);
	for (let i = 0; i < count; i++) {
		view.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, level(i / RATE))) * 32767), true);
	}
	return view.buffer as ArrayBuffer;
}

/** Bell-like: each note starts at once and fades, with a higher one over it to cut through noise. */
export function melody(at: number): number {
	let sum = 0;
	for (const [start, pitch] of NOTES) {
		const since = at - start;
		if (since < 0 || since > 1) continue;
		const wave = Math.sin(2 * Math.PI * pitch * since) + 0.5 * Math.sin(4 * Math.PI * pitch * since);
		sum += wave * Math.exp(-5 * since) * Math.min(1, since / 0.004);
	}
	return sum * 0.6;
}

/** The least that is not nothing: a phone may take true silence for nothing played. */
const hush = (at: number) => (Math.floor(at * RATE) % 2 ? 1 : -1) / 32767;

export class Bell {
	/** The phone did not let it play: it waits for a touch. */
	blocked = $state(false);
	#audio: HTMLAudioElement | undefined;
	#files: Partial<Record<Sound, string>> = {};
	#now: Sound = 'off';
	#trying = false;

	#file(sound: 'quiet' | 'ring'): string {
		return (this.#files[sound] ??= URL.createObjectURL(
			new Blob([sound === 'ring' ? wav(MELODY_SECONDS, melody) : wav(QUIET_SECONDS, hush)], { type: 'audio/wav' })
		));
	}

	#play(sound: 'quiet' | 'ring', loop: boolean) {
		const audio = (this.#audio ??= new Audio());
		const file = this.#file(sound);
		if (audio.src !== file) audio.src = file;
		audio.loop = loop;
		audio.currentTime = 0;
		audio.play().then(
			() => (this.blocked = false),
			// Interrupted by the next sound is not a refusal.
			(error: { name?: string }) => {
				if (error?.name !== 'AbortError') this.blocked = true;
			}
		);
	}

	/** Called again and again; does something only when the sound is to change or was cut off. */
	set(sound: Sound) {
		if (this.#trying && sound !== 'ring') return;
		this.#trying = false;
		if (sound === 'off') {
			if (this.#now !== 'off') this.#audio?.pause();
			this.#now = sound;
			this.blocked = false;
			return;
		}
		if (sound === this.#now && (this.blocked || !this.#audio?.paused)) return;
		this.#now = sound;
		this.#play(sound, true);
	}

	/** At a touch: what was refused is tried again. */
	touched() {
		if (!this.blocked || this.#now === 'off') return;
		this.#play(this.#now, true);
	}

	/** The melody once, to hear whether it is loud enough; then what was before. */
	try() {
		if (this.#now === 'ring') return;
		this.#trying = true;
		this.#play('ring', false);
		this.#audio!.onended = () => {
			if (!this.#trying) return;
			this.#trying = false;
			const before = this.#now;
			this.#now = 'off';
			this.set(before);
		};
	}

	close() {
		this.#trying = false;
		this.#audio?.pause();
		this.#audio = undefined;
		this.#now = 'off';
		for (const file of Object.values(this.#files)) URL.revokeObjectURL(file);
		this.#files = {};
	}
}
