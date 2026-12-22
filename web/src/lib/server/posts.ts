/** The form of a post: the same for a new one and for editing. */
export type PostForm = {
	values: { text: string; recipe: string; comments_enabled: boolean };
	errors: Record<string, string>;
	recipe: { slug: string; title: string; description: string; photo: string | null } | null;
	post_id: number | null;
	max_photos: number;
};
