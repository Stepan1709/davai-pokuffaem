/** What the recipe editor gets from the API (the values of the form and the options). */

export interface SubData {
	name: string;
	quantity: string;
	unit_id: number | null;
	remove: boolean;
	ok: boolean;
	awaiting: boolean;
	pending: boolean;
}

export interface LineValues {
	name: string;
	quantity: string;
	unit_id: number | null;
	group: string;
	optional: boolean;
	key: string;
	subs: Record<string, SubData>;
	conflicts: string[];
	alternatives?: Record<string, string[]>;
}

export interface StepValues {
	text: string;
	/** The timer: minutes and the seconds over them. */
	minutes: string;
	seconds: string;
	photo_key: string;
}

export interface EditorData {
	recipe_id: number;
	note: string | null;
	typos: Record<string, { word: string; suggestion: string }[]>;
	values: {
		title: string;
		description: string;
		cuisine: string;
		dish_type: string;
		difficulty: string;
		servings: string;
		active_minutes: string;
		total_minutes: string;
		finished_weight: string;
		lines: LineValues[];
		steps: StepValues[];
		photos: string[];
	};
	errors: Record<string, string>;
	saved: boolean;
	photo_failed: boolean;
	units: { id: number; code: string; name: string }[];
	cuisines: Record<string, string>;
	dish_types: Record<string, string>;
	difficulties: Record<string, string>;
	thumbs: Record<string, string>;
	max_photos: number;
	kinds: Record<string, string>;
}

export function blankLine(): LineValues {
	return { name: '', quantity: '', unit_id: null, group: '', optional: false, key: '', subs: {}, conflicts: [] };
}

export function blankStep(): StepValues {
	return { text: '', minutes: '', seconds: '', photo_key: '' };
}
