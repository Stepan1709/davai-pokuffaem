import { describe, expect, it } from 'vitest';
import { duration, listen, longest, spoken, times, type Ear } from './steptime.js';

const found = (text: string) => times(text).map((time) => time.seconds);
const MIN = 60;
const HOUR = 3600;

describe('the time in the text of a step', () => {
	it.each([
		['Варите 20 минут.', 20 * MIN],
		['Варить 20 мин', 20 * MIN],
		['Тушите 1 ч 30 мин под крышкой', 90 * MIN],
		['Запекайте 1 час 45 минут', 105 * MIN],
		['Жарьте 1 минуту и 30 секунд', 90],
		['Бланшируйте 45 сек.', 45],
		['Дайте постоять полчаса', 30 * MIN],
		['Дайте постоять пол часа', 30 * MIN],
		['Варите полтора часа', 90 * MIN],
		['Взбивайте полторы минуты', 90],
		['Оставьте на четверть часа', 15 * MIN],
		['Прогрейте полминуты', 30],
		['Варите 1,5 часа', 90 * MIN],
		['Томите два с половиной часа', 150 * MIN],
		['Варите пятнадцать минут', 15 * MIN],
		['Оставьте в тепле на час до увеличения вдвое', HOUR],
		['Выпекайте при 200 °C около часа', HOUR],
		['Прогрейте ещё минуту', MIN],
		['Варите минут 20', 20 * MIN],
		['Оставьте минут на 10', 10 * MIN],
		['ВАРИТЕ 5 МИНУТ', 5 * MIN],
		['Готовьте на пару 15 минут', 15 * MIN],
		['Остудите не меньше часа', HOUR],
		['Обжарьте по минуте с каждой стороны', MIN]
	])('%s', (text, seconds) => expect(found(text)).toEqual([seconds]));

	it('takes the lesser end of a range: the dish is better looked at sooner', () => {
		for (const text of ['20–25 минут', '20 - 25 мин', 'от 20 до 25 минут', '20 или 25 минут', '20 минут — 25 минут']) expect(found(text)).toEqual([20 * MIN]);
		expect(found('от 40 минут до 1 часа')).toEqual([40 * MIN]);
		expect(found('1,5–2 часа')).toEqual([90 * MIN]);
		expect(found('полчаса-час')).toEqual([30 * MIN]);
	});

	it('leaves alone what is not the time of cooking', () => {
		for (const text of [
			'Через 2 часа подавайте',
			'Спустя 10 минут добавьте соль',
			'Помешивайте каждые 5 минут',
			'За 5 минут до готовности добавьте зелень',
			'Не трогайте первые 2–3 минуты',
			'Уберите в холодильник на ночь',
			'Маринуйте сутки',
			'Уберите в холодильник минимум на 12 часов',
			'Прогрейте несколько минут',
			'Обжарьте пару минут',
			'Выпекайте при 180 °C до румяной корочки',
			'Нарежьте на 4 части по 2 см, время от времени помешивая',
			'Добавьте 200 мл воды и 3 яйца',
			'Мешайте раз в час',
			'Возьмите чашку и сковороду',
			'Замочите 100 г чечевицы',
			'Добавьте 1 ч. л. чили, 2 ч.л. паприки и 1 ч ложку соли',
			'Обжарьте по паре минут с каждой стороны'
		])
			expect(found(text), text).toEqual([]);
	});

	it('finds every time of the step', () => {
		const text = 'Обжарьте лук 5 минут, затем тушите 40 минут, через 20 минут посолите.';
		expect(found(text)).toEqual([5 * MIN, 40 * MIN]);
		expect(longest(times(text))).toBe(40 * MIN);
		expect(times(text).map((time) => time.words)).toEqual(['5 минут', '40 минут']);
		expect(longest([])).toBeNull();
	});
});

describe('the timer that listens to the text', () => {
	const ear = (text = '', set = false): Ear => listen({ text, minutes: set ? '7' : '', seconds: '' });
	const field = (minutes = '', seconds = '') => ({ minutes, seconds });

	it('fills in the empty field and follows what is typed', () => {
		const step = ear();
		expect(step.hear('Варить 1 ч', field())).toEqual(field('60'));
		expect(step.hear('Варить 1 ч 30 мин', field('60'))).toEqual(field('90'));
		expect(step.hear('Бланшировать 90 сек', field('90'))).toEqual(field('1', '30'));
		expect(step.hear('Бланшировать', field('1', '30'))).toEqual(field());
	});
	it('does not touch what the author typed', () => {
		const step = ear();
		expect(step.hear('Варить 20 минут', field('25'))).toBeNull();
		step.hear('Варить 30 минут', field());
		expect(step.hear('Варить 40 минут', field('35'))).toBeNull();
	});
	it('does not put back what was erased', () => {
		const step = ear();
		step.hear('Варить 20 минут', field());
		step.erased();
		expect(step.hear('Варить 20 минут на огне', field())).toBeNull();
		expect(step.hear('Варить 25 минут на огне', field())).toBeNull();
	});
	it('keeps quiet about a text that was there without a timer until its time changes', () => {
		const step = ear('Варить 20 минут.');
		expect(step.hear('Варить 20 минут!', field())).toBeNull();
		expect(step.hear('Варить 30 минут!', field())).toEqual(field('30'));
	});
});

describe('words for a time', () => {
	it('are short', () => {
		expect([45, 60, 90, 1200, 3600, 5400, 5430].map(duration)).toEqual(['45 сек', '1 мин', '1 мин 30 сек', '20 мин', '1 ч', '1 ч 30 мин', '1 ч 30 мин 30 сек']);
	});
	it('join into a list', () => {
		expect(spoken(['5 минут'])).toBe('5 минут');
		expect(spoken(['5 минут', '40 минут', 'час'])).toBe('5 минут, 40 минут и час');
	});
});
