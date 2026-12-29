/** The screens of the story of a year, in the order they are told, and the facts of its picture. */
import { dishes, inWeeks, num, plural, times } from './format.js';
import type { YearSummary } from './types.js';

export interface Slide {
	id: string;
	label: string;
	big: string;
	text?: string;
	/** A joke or a remark in small letters. */
	note?: string;
	link?: { href: string; text: string };
	items?: { text: string; value?: string; href?: string }[];
	photos?: { photo: string; title: string; href: string }[];
}

const MONTHS = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];

const ENOUGH: [number, string][] = [
	[5, 'Хватит на дружеский ужин.'],
	[15, 'Хватит на день рождения с гостями.'],
	[40, 'Хватит на свадьбу.'],
	[100, 'Хватит на свадьбу, и двоюродных тоже позвали.'],
	[250, 'Небольшое кафе уже нервничает.']
];

const JOKES: Record<string, string> = {
	russian: 'Сметана в холодильнике не задерживалась.',
	italian: 'Паста сама себя не сварит. Хотя кто знает.',
	french: 'Сливочного масла много не бывает.',
	georgian: 'Стол накрыт, тосты готовы.',
	japanese: 'Рис промыт до прозрачной воды.',
	chinese: 'Вок ни разу не остыл.',
	korean: 'Кимчи стоит в холодильнике на почётном месте.',
	thai: 'Остро, кисло, сладко и всё сразу.',
	indian: 'Специй на полке больше, чем книг.',
	mexican: 'Лайм, кинза и немного огня.',
	american: 'Порции были честные.',
	mediterranean: 'Оливковое масло заканчивалось первым.',
	german: 'Капуста, колбаски, порядок.',
	turkish: 'Баклажан знает своё дело.',
	uzbek: 'Казан трудился без выходных.'
};

const hours = (minutes: number) => plural(Math.round(minutes / 60), 'час', 'часа', 'часов');
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
const recipe = (slug: string) => `/recipe/${slug}/`;

/** Without a name it is told to the owner, with one about them. */
export function slides(summary: YearSummary, year: number, name?: string): Slide[] {
	const own = name === undefined;
	const told: Slide[] = [
		{
			id: 'start',
			label: 'Год у плиты',
			big: String(year),
			text: own ? 'Вот каким он был на кухне у вас.' : `${name}: вот каким был этот год на кухне.`,
			note: summary.dishes ? undefined : own ? 'Отметок «Я приготовил» пока не было. Самое время начать!' : 'Самое вкусное ещё впереди.'
		}
	];
	if (summary.dishes) {
		told.push({
			id: 'dishes',
			label: 'Приготовлено',
			big: dishes(summary.dishes),
			text: `Разных рецептов: ${num(summary.different)}`,
			note: ENOUGH.findLast(([from]) => summary.dishes >= from)?.[1] ?? 'Начало положено.'
		});
	}
	if (summary.goal)
		told.push({
			id: 'goal',
			label: `Кулинарная цель ${year}`,
			big: `${num(summary.goal.count)} из ${num(summary.goal.target)}`,
			text: 'Новых блюд за год',
			note: summary.goal.done ? 'Цель достигнута!' : summary.goal.over ? 'Не всё сразу: каждое новое блюдо уже победа.' : 'Год ещё не закончился.'
		});
	if (summary.full) {
		const films = Math.round(summary.minutes / 120);
		if (summary.minutes >= 60)
			told.push({
				id: 'time',
				label: 'Время у плиты',
				big: hours(summary.minutes),
				note: films > 1 ? `Это ${plural(films, 'фильм', 'фильма', 'фильмов')} подряд. Только вкуснее.` : undefined
			});
		const [first, ...rest] = summary.cuisines;
		if (first)
			told.push({
				id: 'cuisine',
				label: own ? 'Ваша кухня года' : 'Кухня года',
				big: capital(first.name),
				text: dishes(first.times),
				note: JOKES[first.code],
				items: rest.map((taste) => ({ text: capital(taste.name), value: num(taste.times) }))
			});
		if (summary.favourite)
			told.push({
				id: 'favourite',
				label: 'Блюдо года',
				big: summary.favourite.title,
				text: `Приготовлено ${times(summary.favourite.times)}`,
				link: { href: recipe(summary.favourite.slug), text: 'Открыть рецепт' }
			});
		if (summary.month)
			told.push({
				id: 'month',
				label: 'Самый жаркий месяц',
				big: MONTHS[summary.month.number - 1],
				text: dishes(summary.month.dishes),
				note: summary.weeks > 1 ? `Лучшая серия: ${inWeeks(summary.weeks)} подряд с готовкой.` : undefined
			});
		if (summary.post)
			told.push({
				id: 'post',
				label: 'Пост года',
				big: plural(summary.post.likes, 'лайк', 'лайка', 'лайков'),
				text: summary.post.text,
				link: { href: `/p/${summary.post.id}`, text: 'Открыть пост' }
			});
		const won = summary.challenges.length + summary.awards.length;
		if (won)
			told.push({
				id: 'wins',
				label: 'Победы года',
				big: plural(won, 'награда', 'награды', 'наград'),
				items: [
					...summary.awards.map((award) => ({ text: award.title, value: award.level_name })),
					...summary.challenges.map((one) => ({ text: one.title, value: 'челлендж', href: `/challenges/${one.id}` }))
				].slice(0, 6)
			});
	}
	if (summary.photos.length)
		told.push({
			id: 'photos',
			label: 'Год в фото',
			big: own ? 'Ваши блюда' : 'Блюда года',
			photos: summary.photos.map((one) => ({ photo: one.photo, title: one.title, href: recipe(one.slug) }))
		});
	if (summary.author) {
		const { best, ...author } = summary.author;
		told.push({
			id: 'author',
			label: own ? 'Ваши рецепты у других' : 'Рецепты автора у других',
			big: `Готовили ${times(author.cooked)}`,
			text: best ? `Чаще всего: ${best.title}` : undefined,
			link: best ? { href: recipe(best.slug), text: 'Открыть рецепт' } : undefined,
			items: [
				{ text: 'Новых рецептов', value: num(author.recipes) },
				{ text: 'Новых подписчиков', value: num(author.followers) },
				{ text: 'Просмотров', value: num(author.views) }
			]
		});
	}
	if (summary.ideas?.length)
		told.push({
			id: 'ideas',
			label: 'На новый год',
			big: 'Что приготовить',
			items: summary.ideas.map((idea) => ({ text: idea.title, href: recipe(idea.slug) }))
		});
	return told;
}

/** What goes on the picture under the number of dishes: a name and its value. */
export function facts(summary: YearSummary): [string, string][] {
	const found: [string, string][] = [];
	if (summary.cuisines.length) found.push(['Кухня года', summary.cuisines[0].name]);
	if (summary.favourite) found.push(['Блюдо года', summary.favourite.title]);
	if (summary.minutes >= 60) found.push(['У плиты', hours(summary.minutes)]);
	if (summary.weeks > 1) found.push(['Готовка без перерыва', inWeeks(summary.weeks)]);
	if (summary.author?.cooked) found.push(['По моим рецептам готовили', times(summary.author.cooked)]);
	return found;
}

/** Lines no wider than `width`, at most `most` of them; the last one tells when something is cut. */
export function wrap(text: string, width: number, most: number, measure: (text: string) => number): string[] {
	const lines: string[] = [];
	const cut = (line: string) => {
		while (line && measure(line + '…') > width) line = line.slice(0, -1);
		return line.trimEnd() + '…';
	};
	for (const word of text.split(/\s+/).filter(Boolean)) {
		const longer = lines.length ? `${lines[lines.length - 1]} ${word}` : word;
		if (lines.length && measure(longer) <= width) lines[lines.length - 1] = longer;
		else if (lines.length === most) {
			lines[most - 1] = cut(lines[most - 1]);
			return lines;
		} else if (measure(word) > width) {
			lines.push(cut(word));
			return lines;
		} else lines.push(word);
	}
	return lines;
}
