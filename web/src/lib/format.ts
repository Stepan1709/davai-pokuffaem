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
