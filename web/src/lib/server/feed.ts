import type { Card, Face, Post } from '#lib/types.js';

export type FeedItem = { kind: 'post' | 'recipe'; id: number; post: Post | null; recipe: Card | null; author: Face | null; liked: boolean; at: string | null };

export type Feed = {
	items: FeedItem[];
	mode: 'follows' | 'popular';
	sort: string;
	next_cursor: string;
	suggestions: Face[];
};
