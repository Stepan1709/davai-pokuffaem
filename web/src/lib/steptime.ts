/**
 * The time in the text of a step, for its timer: «варите 20 минут», «1 ч 30 мин», «полчаса».
 * Of a range the lesser end counts. What is not the time of cooking («через 2 часа», «каждые
 * 5 минут», «на ночь») is left alone, and so are vague words such as «пару минут».
 */

/** «В холодильник на 12 часов» is as good as «на ночь»: nobody waits for it by the stove. */
const LONGEST = 6 * 3600;

export interface Time {
	seconds: number;
	/** As it stands in the text. */
	words: string;
}

const NUMBERS: Record<string, number> = {
	один: 1, одну: 1, одной: 1, одного: 1, два: 2, две: 2, двух: 2, три: 3, трех: 3, четыре: 4, четырех: 4,
	пять: 5, пяти: 5, шесть: 6, шести: 6, семь: 7, семи: 7, восемь: 8, восьми: 8, девять: 9, девяти: 9,
	десять: 10, десяти: 10, двенадцать: 12, двенадцати: 12, пятнадцать: 15, пятнадцати: 15,
	двадцать: 20, двадцати: 20, тридцать: 30, тридцати: 30, сорок: 40, сорока: 40, пятьдесят: 50, пятидесяти: 50
};
const NUM = `(?:\\d+(?:[.,]\\d+)?|${Object.keys(NUMBERS).sort((a, b) => b.length - a.length).join('|')})`;
// «1 ч. л.» is a teaspoon.
const UNIT = '(?:час(?:а|ов|ик|ика|иков)?|ч(?!\\.?\\s*л)|минут(?:а|ы|у|ка|ки|ку|ок|очек)?|мин|секунд(?:а|ы|у|очек)?|сек)(?![а-яa-z])\\.?';
const JOIN = '\\s*(?:-|до|или)\\s*';

// One time, the longest reading first. A letter or a digit before it means another word.
const ONE = new RegExp(
	'(?<![а-яa-z\\d.,])(?:' +
		[
			`(?<half>полтора|полторы|полутора)\\s+(?<halfUnit>${UNIT})`,
			`(?<middle>полу?[- ]?(?:часа?|минуты))(?![а-яa-z])`,
			`(?<quarter>(?:три\\s+)?четверт[ьи]\\s+часа)`,
			`(?<from>${NUM})(?:${JOIN}${NUM})?(?<and>\\s+с\\s+половиной)?\\s*(?<unit>${UNIT})`,
			`(?<before>минут|часа|часов|секунд)\\s+(?:на\\s+)?(?<after>${NUM})(?:${JOIN}${NUM})?(?![а-яa-z\\d])(?!\\s*(?:°|градус|кг|г|мл|л|шт|раз|ст|ч|${UNIT}))`,
			`(?<bare>час|часа|минуту|минуты|минуте|секунду)(?![а-яa-z])`
		].join('|') +
		')',
	'g'
);

const word = (list: string) => new RegExp(`(?<![а-яa-z])(?:${list})\\s*$`);
const ABOUT = '(?:\\s+(?:примерно|около|где-то|приблизительно|ровно|еще))*';
/** Before a time: it is about something else than how long to cook. */
const OTHER = word(`(?:через|спустя|за|кажд[а-я]+|перв[а-я]+|последн[а-я]+|раз\\s+в)${ABOUT}`);
/** «Часа», «минуты» without a number are a time only after these: «около часа». */
const NEAR = word('около|примерно|порядка|течение|до|от|менее|более|меньше|больше|минимум|максимум');
/** «По минуте с каждой стороны». */
const EACH = word('по');
/** «Несколько минут» and «пару минут» say no number; «на пару 15 минут» is about steam. */
const VAGUE = word('несколько|пар[ауе]');
const NOT_ONE = word('в|эт[а-я]+|следующ[а-я]+|люб[а-я]+|сей|тот|ту');

const value = (text: string) => NUMBERS[text] ?? Number(text.replace(',', '.'));
const size = (unit: string) => (unit.startsWith('ч') ? 3600 : unit.startsWith('м') ? 60 : 1);

interface Found extends Time {
	from: number;
	to: number;
	/** The size of its smallest unit. */
	unit: number;
}

function read(groups: Record<string, string | undefined>): [seconds: number, unit: number] {
	if (groups.half) return [1.5 * size(groups.halfUnit!), size(groups.halfUnit!)];
	if (groups.middle) return groups.middle.includes('ча') ? [1800, 60] : [30, 1];
	if (groups.quarter) return [groups.quarter.startsWith('три') ? 2700 : 900, 60];
	if (groups.unit) return [(value(groups.from!) + (groups.and ? 0.5 : 0)) * size(groups.unit), size(groups.unit)];
	if (groups.before) return [value(groups.after!) * size(groups.before), size(groups.before)];
	return [size(groups.bare!), size(groups.bare!)];
}

/** Every time to cook in the text, in order; what is said of one range or as one is one. */
export function times(text: string): Time[] {
	// Each replacement keeps the length, so the places found are those of the text itself.
	const plain = text.toLowerCase().replaceAll('ё', 'е').replace(/[\u2010-\u2015\u2212]/g, '-').replace(/\s/g, ' ');
	const found: (Found & { skip: boolean })[] = [];
	for (const match of plain.matchAll(ONE)) {
		const groups = match.groups!;
		const [seconds, unit] = read(groups);
		const from = match.index;
		const to = from + match[0].length;
		const head = plain.slice(0, from);
		const last = found.at(-1);
		const between = last ? plain.slice(last.to, from) : '';
		if (last && /^\s*(?:и\s+)?$/.test(between) && unit < last.unit) {
			// «1 час 30 минут»: one time in two units.
			Object.assign(last, { seconds: last.seconds + seconds, unit, to });
			continue;
		}
		if (last && new RegExp(`^${JOIN}$`).test(between)) {
			last.to = to;
			continue;
		}
		const lone = groups.bare;
		if (lone && (NOT_ONE.test(head) || VAGUE.test(head))) continue;
		if (lone && /^(?:часа|минуты)$/.test(lone) && !NEAR.test(head)) continue;
		if (lone === 'минуте' && !EACH.test(head)) continue;
		if (groups.before && VAGUE.test(head)) continue;
		found.push({ seconds, unit, from, to, words: '', skip: OTHER.test(head) || /^\s*(?:спустя|назад)/.test(plain.slice(to)) });
	}
	return found
		.filter((time) => !time.skip && time.seconds >= 1 && time.seconds <= LONGEST)
		.map((time) => ({ seconds: Math.round(time.seconds), words: text.slice(time.from, time.to).trim().replace(/\.$/, '') }));
}

export function longest(found: Time[]): number | null {
	return found.length ? Math.max(...found.map((time) => time.seconds)) : null;
}

export interface TimerField {
	minutes: string;
	seconds: string;
}

export interface Ear {
	/** What to put in the timer now that the text is this; nothing when it is to be left alone. */
	hear(text: string, field: TimerField): TimerField | null;
	/** The author has cleared the timer: they do not want one here. */
	erased(): void;
}

const same = (one: TimerField, other: TimerField) => one.minutes.trim() === other.minutes && one.seconds.trim() === other.seconds;

export function asField(seconds: number | null): TimerField {
	if (!seconds) return { minutes: '', seconds: '' };
	return { minutes: seconds >= 60 ? String(Math.floor(seconds / 60)) : '', seconds: seconds % 60 ? String(seconds % 60) : '' };
}

/** Follows the text of one step. It fills an empty timer and changes only what it put there. */
export function listen(step: { text: string } & TimerField): Ear {
	let known = longest(times(step.text));
	let put = asField(null);
	let off = false;
	return {
		hear(text, field) {
			const now = longest(times(text));
			if (now === known) return null;
			known = now;
			if (off || !same(field, put)) return null;
			put = asField(now);
			return put;
		},
		erased() {
			off = true;
		}
	};
}

/** «1 ч 30 мин», «45 сек». */
export function duration(seconds: number): string {
	const parts: [number, string][] = [
		[Math.floor(seconds / 3600), 'ч'],
		[Math.floor((seconds % 3600) / 60), 'мин'],
		[seconds % 60, 'сек']
	];
	return parts.filter(([count]) => count).map(([count, unit]) => `${count} ${unit}`).join(' ');
}

/** «5 минут, 40 минут и час». */
export function spoken(words: string[]): string {
	return words.length < 2 ? (words[0] ?? '') : `${words.slice(0, -1).join(', ')} и ${words[words.length - 1]}`;
}
