/** What the not found page says, by the kind of address that was asked for. */
export function notFound(path: string): string {
	if (path.startsWith('/recipe/')) return 'Такого рецепта нет: возможно, автор его удалил или скрыл, или адрес набран с ошибкой.';
	if (path.startsWith('/u/')) return 'Такого профиля нет: возможно, ник изменился или адрес набран с ошибкой.';
	if (path.startsWith('/p/')) return 'Такого поста нет: возможно, автор его удалил.';
	return 'Такой страницы нет. Возможно, адрес набран с ошибкой.';
}
