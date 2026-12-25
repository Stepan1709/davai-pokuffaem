import type { Card, Face, Post } from '#lib/types.js';

export type FeedItem = { kind: 'post' | 'recipe'; id: number; post: Post | null; recipe: Card | null; author: Face | null; liked: boolean; at: string | null; /** Why it is shown, in the tabs that choose. */ reason: string };

export type Feed = {
	items: FeedItem[];
	tab: 'all' | 'for_you' | 'popular' | 'follows';
	/** Whether the reader follows anyone at all. */
	follows: boolean;
	/** Nothing is known of their taste yet. */
	cold: boolean;
	sort: string;
	next_cursor: string;
	suggestions: Face[];
};
