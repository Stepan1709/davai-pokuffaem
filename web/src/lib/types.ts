/** Answers of the Python API, as the pages use them. */

export interface User {
	id: number;
	email: string | null;
	role: 'user' | 'editor' | 'moderator' | 'admin';
	confirmed: boolean;
	unread: number;
	face: Face;
	/** The year in the kitchen: offered on the pages now, and the last one there is. */
	year: { season: number | null; latest: number | null };
}

/** How a person is shown next to what they made. */
export interface Face {
	id: number;
	handle: string;
	name: string;
	avatar: string | null;
	default_avatar: number;
}

/** A recipe in a list: the catalog, a profile, the feed. */
export interface Card {
	title: string;
	slug: string;
	minutes: number | null;
	kcal: number;
	cuisine: string;
	have: string;
	problems: string[];
	swaps: string[];
	views: number;
	likes: number;
	/** How well it suits the reader, in percent; nothing for a guest or before there are enough marks. */
	match: number | null;
}

/** A shared board in a list. */
export interface BoardShort {
	id: number;
	title: string;
	/** People on it. */
	count: number;
	recipes: number;
	open: boolean;
	owner: Face;
	own: boolean;
}

export interface BoardItem {
	id: number;
	card: Card;
	votes: number;
	voted: boolean;
	added_by: Face | null;
	can_remove: boolean;
}

export interface BoardPage {
	id: number;
	title: string;
	open: boolean;
	role: 'owner' | 'member' | 'invited' | 'guest';
	owner: Face;
	count: number;
	members: Face[];
	items: BoardItem[];
	/** Recipes on it that this reader may not open. */
	unseen: number;
	invited: Face[];
	/** The end of the link to join; for the owner only. */
	link: string | null;
}

/** What a year in the kitchen came to. */
/** A dish on a day of one's plan. */
export interface Planned {
	id: number;
	servings: number;
	/** Nothing when the recipe cannot be opened any more. */
	card: Card | null;
	/** Its products are in the shopping list already. */
	listed: boolean;
	cooked: boolean;
}

type DayFacts = { kcal?: number; protein?: number; fat?: number; carbs?: number };

export interface PlanDay {
	day: string;
	past: boolean;
	dishes: Planned[];
	/** A portion of each dish. */
	total: DayFacts;
}

export interface Plan {
	monday: string;
	days: PlanDay[];
	to_buy: number;
	can_copy: boolean;
	can_fill: boolean;
	goals: DayFacts;
}

/** A goal for the year with what there is of it: so many new dishes. */
export interface Goal {
	year: number;
	target: number;
	count: number;
	done: boolean;
	/** The year has not begun. */
	ahead: boolean;
	over: boolean;
}

/** One's own: nobody else sees whether it goes by the plan. */
export interface OwnGoal extends Goal {
	hidden: boolean;
	/** So many dishes more than planned by today; below zero, fewer. */
	lead: number;
}

export interface YearSummary {
	full: boolean;
	dishes: number;
	different: number;
	minutes: number;
	cuisines: { code: string; name: string; times: number }[];
	favourite: { title: string; slug: string; times: number } | null;
	month: { number: number; dishes: number } | null;
	weeks: number;
	post: { id: number; text: string; likes: number } | null;
	challenges: { id: number; title: string; badge: string }[];
	awards: { code: string; title: string; level: number; level_name: string }[];
	author: {
		recipes: number;
		cooked: number;
		followers: number;
		views: number;
		best: { title: string; slug: string; times: number } | null;
	} | null;
	photos: { photo: string; title: string; slug: string }[];
	goal: Goal | null;
	/** For the owner of a short year. */
	ideas?: { title: string; slug: string }[];
}

/** A comment with its replies, as a reader sees it. */
export interface TalkComment {
	id: number;
	author: Face;
	text: string;
	created_at: string;
	likes: number;
	liked: boolean;
	can_delete: boolean;
	can_report: boolean;
	replies: TalkComment[];
}

/** A photo of a dish cooked by a recipe: added to «Я приготовил», or of a post about it. */
export interface Snap {
	kind: 'snap' | 'post';
	id: number;
	author: Face;
	text: string;
	photo: string;
	large: string;
	width: number;
	height: number;
	likes: number;
	liked: boolean;
	liked_by_author: boolean;
	created_at: string;
	can_delete: boolean;
	can_report: boolean;
}

export interface Gallery {
	count: number;
	items: Snap[];
	/** Where the next page begins; empty on the last one. */
	next: string;
	can_add: boolean;
	reasons: Record<string, string>;
}

/** Likes and comments under a recipe or a post. */
export interface Talk {
	kind: 'recipe' | 'post';
	likes: number;
	views: number;
	liked: boolean;
	comments_enabled: boolean;
	count: number;
	comments: TalkComment[];
	can_write: boolean;
}

/** A post as a reader sees it. */
export interface Post {
	id: number;
	author: Face;
	text: string;
	created_at: string;
	edited: boolean;
	photos: string[];
	// Up to three, in the order the author chose.
	recipes: { slug: string; title: string; description: string; photo: string | null }[];
	comments_enabled: boolean;
	own: boolean;
	likes: number;
	comments: number;
	views: number;
	liked: boolean;
}

export interface Provider {
	name: string;
	title: string;
	/** Without its keys a service has a button that says it does not work yet. */
	ready: boolean;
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
	// Whether there are holiday sets to link to.
	specials: boolean;
}

export interface Facts {
	kcal: number;
	protein: number;
	fat: number;
	carbs: number;
}

export interface Verdict {
	problems: { line: string; reasons: string[]; optional: boolean }[];
	instead: { old: string; new: string | null }[] | null;
	similar: [string, string][];
}

/** How the viewer cooked a recipe: marks and posts; the same dish counts once in twelve hours. */
export interface Cooked {
	recent: boolean;
	/** When it can be marked again. */
	until: string | null;
	/** Marked by the button, so it can be taken back. */
	undo: boolean;
	times: number;
	/** What the person said of the dish; nobody else sees it. */
	opinion: Opinion | null;
	/** It has a place in the top already. */
	placed: boolean;
	/** The person shows their top to others. */
	shown: boolean;
}

/** The next question about a dish, or the place it has got; neither when it was put off. */
export interface TopStep {
	slug: string | null;
	title: string | null;
	group: 'dishes' | 'desserts' | 'drinks' | null;
	place: number | null;
	points: number | null;
}

/** One of the three tops: dishes, desserts, drinks. */
export interface Top {
	code: string;
	title: string;
	dishes: { card: Card; points: number }[];
	/** For the owner alone: not compared yet, and not liked. */
	waiting: Card[];
	bad: Card[];
}

export type Opinion = 'yes' | 'ok' | 'no';

/** How well a recipe suits the reader. */
export interface Match {
	/** Nothing until there are enough marks; `left` says how many are missing. */
	percent: number | null;
	left: number;
	reasons: { good: boolean; text: string }[];
	/** With the replacements, when something in the dish does not suit. */
	instead: number | null;
}

/** A portion against the daily goals of the questionnaire, in percent of the day. */
export interface Fit {
	parts: [string, number][];
	fits: boolean;
}

/** What a profile tells of a person's cooking. */
export interface Cooking {
	dishes: number;
	different: number;
	per_day: number;
	cuisine: string | null;
	favourite: { title: string; slug: string; times: number } | null;
}

export interface RecipePage {
	recipe_id: number;
	title: string;
	description: string;
	cuisine: string;
	dish_type: string;
	difficulty: string;
	/** The words about the dish, each opening the catalog filtered by it. */
	tags: { label: string; link: string }[];
	servings: number;
	active_minutes: number | null;
	total_minutes: number | null;
	complete: boolean;
	lines: {
		name: string;
		quantity: string;
		unit: string;
		grams: string;
		group: string;
		optional: boolean;
		to_taste: boolean;
	}[];
	/** `seconds` is the timer of the step. */
	steps: { text: string; seconds: number | null; photo: string | null; photo_large: string | null }[];
	photos: { medium: string; large: string; width: number; height: number }[];
	per_serving: Facts;
	per_100g: Facts | null;
	whole: Facts;
	missing: string[];
	markup: string;
	sporty: boolean;
	variants: { name: string; changes: string[]; per_serving: Facts; missing: string[] }[];
}

/** A product to buy: all the recipes of the list need of it, or a line written by hand. */
export interface ShoppingRow {
	key: string;
	name: string;
	amount: string;
	recipes: string[];
}

export interface Shopping {
	to_buy: ShoppingRow[];
	bought: ShoppingRow[];
	/** No title: the recipe is no longer shown to this person. */
	recipes: { slug: string; title: string | null; servings: number }[];
}

/** A challenge of the site as lists and its page show it. */
export interface Challenge {
	id: number;
	title: string;
	description: string;
	badge: string;
	/** One goal for everyone together. */
	shared: boolean;
	target: number;
	starts: string;
	ends: string;
	/** Today included; nothing before the start and after the end. */
	days_left: number | null;
	total: number;
	people: number;
	mine: number;
	done: boolean;
}

/** A badge won in a challenge. */
export interface Badge {
	id: number;
	title: string;
	badge: string;
}

/** An award for what a person does on the site: 1 bronze, 2 silver, 3 gold. */
export interface Award {
	code: string;
	title: string;
	level: number;
	level_name: string;
}

/** How far the owner of the page is in one award. */
export interface AwardProgress {
	code: string;
	title: string;
	what: string;
	value: number;
	/** 0: not won yet. */
	level: number;
	/** What the next level asks for; nothing after gold. */
	next: number | null;
}

/** A shared streak as its two people see it. */
export interface Streak {
	id: number;
	partner: Face;
	/** Weeks in a row, the current one included once both have cooked. */
	length: number;
	best: number;
	me_done: boolean;
	partner_done: boolean;
	/** Which week is let off: "this", "next" or "". */
	frozen: string;
	can_freeze: boolean;
	can_freeze_next: boolean;
	freeze_from: string | null;
	at_risk: boolean;
	can_cheer: boolean;
}

/** A shared streak on a profile, as anyone sees it. */
export interface Flame {
	partner: Face;
	length: number;
	best: number;
}

/** A badge for weeks of cooking together; the partner may have left the site. */
export interface StreakBadge {
	weeks: number;
	partner: Face | null;
}

/** Weeks in a row in which a person has cooked. */
export interface CookingStreak {
	length: number;
	best: number;
	/** The highest number of weeks that has brought a badge. */
	badge: number | null;
	done: boolean;
	/** The rest is for the owner: which week is let off, "this", "next" or "". */
	frozen: string;
	can_freeze: boolean;
	can_freeze_next: boolean;
	freeze_from: string | null;
}
