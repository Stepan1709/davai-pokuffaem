/** The form of a post: the same for a new one and for editing. */
export type PostForm = {
	values: { text: string; recipes: string[]; comments_enabled: boolean };
	errors: Record<string, string>;
	// The blocks of the chosen recipes the author may see, in order.
	recipes: { slug: string; title: string; description: string; photo: string | null }[];
	post_id: number | null;
	max_photos: number;
	max_recipes: number;
};

/** A recipe offered in the window that attaches one to a post. */
export type FoundRecipe = { slug: string; title: string; description: string; photo: string | null; author: string };
