/** The form of a post: the same for a new one and for editing. */
export type PostForm = {
	values: { text: string; recipe: string; comments_enabled: boolean };
	errors: Record<string, string>;
	recipe: { slug: string; title: string; description: string; photo: string | null } | null;
	post_id: number | null;
	max_photos: number;
};

/** A recipe offered in the window that attaches one to a post. */
export type FoundRecipe = { slug: string; title: string; description: string; photo: string | null; author: string };
