/** Answers of the Python API, as the pages use them. */

export interface User {
	id: number;
	email: string | null;
	role: 'user' | 'editor' | 'moderator' | 'admin';
	confirmed: boolean;
	unread: number;
}

export interface Provider {
	name: string;
	title: string;
}

export interface Session {
	csrf_token: string;
	user: User | null;
	providers: Provider[];
}

export interface Dish {
	recipe_id: number;
	slot: string;
	dish_type: string;
	title: string;
	slug: string;
	minutes: number | null;
	kcal: number;
	tags: string[];
	replaced: boolean;
}

export interface CollectionView {
	id: number;
	kind: 'daily' | 'special' | 'birthday';
	title: string;
	day: string | null;
	dishes: Dish[];
	missing: string[];
}

export interface Home {
	views: CollectionView[];
	slots: Record<string, string>;
	today: string;
}
