export interface ProductPage {
	ingredient_id: number | null;
	values: {
		name?: string;
		source?: string;
		density?: string;
		parent?: string;
		synonyms: string[];
		alternatives?: string[];
		tag_ids: number[];
		unit_grams: Record<string, string>;
		verified: boolean;
		[nutrient: string]: unknown;
	};
	errors: Record<string, string>;
	saved: boolean;
	nutrients: [string, string, number][];
	sources: Record<string, string>;
	tags: { id: number; name: string; kind: string }[];
	units: { id: number; name: string }[];
}
