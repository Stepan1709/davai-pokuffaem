const number = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });

/** Up to two decimals, no trailing zeros: 200, 0,5. */
export function num(value: number | null | undefined): string {
	return number.format(value ?? 0);
}

const whole = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 });
const tenth = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 });

/** Calories, whole: 352. */
export function energy(value: number | null | undefined): string {
	return whole.format(value ?? 0);
}

/** Protein, fat or carbohydrates, to one decimal: 12,3. */
export function nutrient(value: number | null | undefined): string {
	return tenth.format(value ?? 0);
}

const dayFormat = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const dateTime = new Intl.DateTimeFormat('ru-RU', {
	day: '2-digit',
	month: '2-digit',
	year: 'numeric',
	hour: '2-digit',
	minute: '2-digit',
	timeZone: 'Europe/Moscow'
});

/** «1 раз», «3 раза», «5 раз». */
export function times(count: number): string {
	const few = [2, 3, 4].includes(count % 10) && ![12, 13, 14].includes(count % 100);
	return `${count} ${few ? 'раза' : 'раз'}`;
}

export function dayName(iso: string): string {
	return dayFormat.format(new Date(iso + 'T00:00:00Z'));
}

export function when(iso: string): string {
	return dateTime.format(new Date(iso));
}

const clockTime = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Moscow' });
const wholeDay = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'short', timeZone: 'Europe/Moscow' });

/** A moment within a day from now: «в 22:15» or «завтра в 08:15». */
export function soon(iso: string, now = new Date()): string {
	const at = new Date(iso);
	return `${wholeDay.format(at) === wholeDay.format(now) ? '' : 'завтра '}в ${clockTime.format(at)}`;
}

/** Dishes a day: «1,5», and «меньше 0,1» for one who cooks rarely. */
export function perDay(value: number): string {
	return value < 0.1 ? 'меньше 0,1' : nutrient(value);
}

/** The word after a number: plural(5, 'блюдо', 'блюда', 'блюд') is «5 блюд». */
export function plural(count: number, one: string, few: string, many: string): string {
	const [last, tens] = [count % 10, count % 100];
	const word = tens > 10 && tens < 20 ? many : last === 1 ? one : last > 1 && last < 5 ? few : many;
	return `${whole.format(count)} ${word}`;
}

/** How long a dish takes: «90 мин», «2 ч 30 мин», «6 дн». Beyond a day minutes say nothing. */
export function lasting(minutes: number): string {
	if (minutes < 120) return `${minutes} мин`;
	const [days, hours, rest] = [Math.floor(minutes / 1440), Math.floor((minutes % 1440) / 60), minutes % 60];
	const parts: [number, string][] = days ? [[days, 'дн'], [hours, 'ч']] : [[hours, 'ч'], [rest, 'мин']];
	return parts.filter(([count]) => count).map(([count, unit]) => `${count} ${unit}`).join(' ');
}

export const dishes = (count: number) => plural(count, 'блюдо', 'блюда', 'блюд');
export const inWeeks = (count: number) => plural(count, 'неделя', 'недели', 'недель');
export const inDays = (count: number) => plural(count, 'день', 'дня', 'дней');
