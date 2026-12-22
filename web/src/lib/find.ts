/** Whether a title holds the query, whatever the case and with ё read as е. */
export function matches(title: string, query: string): boolean {
	const plain = (text: string) => text.trim().toLowerCase().replaceAll('ё', 'е');
	return plain(title).includes(plain(query));
}
