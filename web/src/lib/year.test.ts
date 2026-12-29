import { describe, expect, it } from 'vitest';
import type { YearSummary } from './types.js';
import { facts, slides, wrap } from './year.js';

const empty: YearSummary = {
	full: false, dishes: 0, different: 0, minutes: 0, cuisines: [], favourite: null, month: null, weeks: 0,
	post: null, challenges: [], awards: [], author: null, photos: [], goal: null
};
const rich: YearSummary = {
	full: true, dishes: 42, different: 30, minutes: 1500,
	cuisines: [{ code: 'italian', name: 'итальянская', times: 20 }, { code: 'georgian', name: 'грузинская', times: 5 }],
	favourite: { title: 'Плов с бараниной', slug: 'plov', times: 6 },
	month: { number: 5, dishes: 12 }, weeks: 7,
	post: { id: 3, text: 'Вот это ужин', likes: 11 },
	challenges: [{ id: 1, title: 'Неделя супов', badge: 'soup' }],
	awards: [{ code: 'cooked', title: 'Повар', level: 2, level_name: 'серебро' }],
	author: { recipes: 3, cooked: 21, followers: 2, views: 1200, best: { title: 'Щи', slug: 'shchi', times: 9 } },
	photos: [{ photo: '/p.webp', title: 'Плов', slug: 'plov' }], goal: null
};
const ids = (summary: YearSummary, name?: string) => slides(summary, 2026, name).map((slide) => slide.id);

describe('the story of a year', () => {
	it('tells everything that a full year has', () => {
		expect(ids(rich)).toEqual(['start', 'dishes', 'time', 'cuisine', 'favourite', 'month', 'post', 'wins', 'photos', 'author']);
	});
	it('tells of the goal and leads to a post where posts live', () => {
		const goal = { year: 2026, target: 50, count: 52, done: true, ahead: false, over: false };
		const told = slides({ ...rich, goal }, 2026);
		expect(told.map((slide) => slide.id).slice(0, 3)).toEqual(['start', 'dishes', 'goal']);
		expect(told[2]).toMatchObject({ big: '52 из 50', note: 'Цель достигнута!' });
		expect(told.find((slide) => slide.id === 'post')?.link?.href).toBe('/p/3');
	});
	it('leaves out what did not happen', () => {
		const plain = { ...rich, minutes: 30, cuisines: [], favourite: null, post: null, challenges: [], awards: [], author: null, photos: [] };
		expect(ids(plain)).toEqual(['start', 'dishes', 'month']);
	});
	it('is short after a few dishes, with something to cook next', () => {
		const idea = { title: 'Борщ', slug: 'borsch' };
		expect(ids({ ...rich, full: false, dishes: 3, author: null, ideas: [idea] })).toEqual(['start', 'dishes', 'photos', 'ideas']);
		expect(ids({ ...empty, ideas: [idea] })).toEqual(['start', 'ideas']);
	});
	it('speaks to the owner and tells others whose year it is', () => {
		const text = (name?: string) => JSON.stringify(slides(rich, 2026, name));
		expect(text()).toContain('вас');
		expect(text('Маша')).toContain('Маша');
		expect(text('Маша')).not.toMatch(/ (вы|вас|вам|ваш[а-я]*)[ ,.]/i);
	});
	it('puts numbers and words together', () => {
		const [, dishes, time] = slides(rich, 2026);
		expect(dishes.big).toBe('42 блюда');
		expect(time.big).toBe('25 часов');
	});
});

describe('the picture of a year', () => {
	it('has the main facts only, and no more than five', () => {
		expect(facts(rich)).toEqual([
			['Кухня года', 'итальянская'],
			['Блюдо года', 'Плов с бараниной'],
			['У плиты', '25 часов'],
			['Готовка без перерыва', '7 недель'],
			['По моим рецептам готовили', '21 раз']
		]);
		expect(facts(empty)).toEqual([]);
	});
	it('breaks long names into lines and cuts what does not fit', () => {
		const width = (text: string) => text.length;
		expect(wrap('Плов с бараниной и айвой', 10, 3, width)).toEqual(['Плов с', 'бараниной', 'и айвой']);
		expect(wrap('один два три четыре пять', 8, 2, width)).toEqual(['один два', 'три…']);
		expect(wrap('Непроизносимое', 5, 2, width)).toEqual(['Непр…']);
	});
});
