import type { Actions, PageServerLoad } from './$types';
import { fail } from '@sveltejs/kit';
import { createApi } from '#lib/server/api.js';
import { forward, loadPage } from '#lib/server/page.js';
import type { Award, AwardProgress, Badge, BoardShort, Card, Cooking, CookingStreak, Face, Flame, Post, StreakBadge, Goal, OwnGoal, Top } from '#lib/types.js';

type Data = {
	person: Face;
	bio: string;
	closed: boolean;
	recipe_count: number;
	cards: Card[];
	next_cursor: string;
	own: boolean;
	counts: { followers: number; following: number };
	follow: 'none' | 'pending' | 'active';
	open: boolean;
	/** Seen by everyone, even in a closed profile. */
	badges: Badge[];
	awards: Award[];
	/** Dishes they liked, when they show them; always for the owner. */
	tops: Top[];
	top_shown: boolean;
	/** How much the tastes are alike, when both allow it. */
	alike: number | null;
	/** One's own goals of the years that are not over. */
	own_goals: OwnGoal[];
	/** Of another person, when it may be seen. */
	goal: Goal | null;
	goals_reached: Goal[];
	/** The year a goal is set for now. */
	goal_year: number;
	streaks: Flame[];
	/** Weeks in a row with cooking; nothing before the first dish. */
	cooking_streak: CookingStreak | null;
	/** Days in a row on the site, for the owner alone. */
	visits: { length: number; best: number } | null;
	streak_badges: StreakBadge[];
	/** The open ones, for those who may see what the person writes. */
	boards: BoardShort[];
	/** They follow each other and have no shared streak yet. */
	may_invite: boolean;
	/** For the owner of the page alone. */
	progress: AwardProgress[];
	hidden: boolean;
	posts: Post[];
	/** Nothing for those to whom the profile is closed. */
	cooking: Cooking | null;
	can_report: boolean;
	report_reasons: Record<string, string>;
	post_reasons: Record<string, string>;
	reported: boolean;
};

export const load: PageServerLoad = (event) =>
	loadPage<Data>(event, `/u/${encodeURIComponent(event.params.handle)}${event.url.search}`);

export const actions: Actions = {
	follow: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/follow`),
	together: async (event) => {
		// The nickname comes from the address, not from the form.
		const reply = await createApi(event).post<{ error?: string } | null>('/my/together/invite', { handle: event.params.handle ?? '' });
		return reply.status === 200 ? { invited: true } : fail(reply.status, { error: reply.data?.error ?? 'Не удалось отправить приглашение.' });
	},
	freeze: forward('/my/streak/freeze'),
	unfollow: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/unfollow`),
	report: forward((event) => `/u/${encodeURIComponent(event.params.handle ?? '')}/report`)
};
