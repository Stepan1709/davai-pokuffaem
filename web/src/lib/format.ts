const number = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });

/** Up to two decimals, no trailing zeros: 200, 0,5. */
export function num(value: number | null | undefined): string {
	return number.format(value ?? 0);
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

export function dayName(iso: string): string {
	return dayFormat.format(new Date(iso + 'T00:00:00Z'));
}

export function when(iso: string): string {
	return dateTime.format(new Date(iso));
}
