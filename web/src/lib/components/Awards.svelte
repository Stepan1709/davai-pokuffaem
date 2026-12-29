<script lang="ts">
	/** The awards of a person and the badges of challenges; the owner also sees what is still ahead. */
	import { inWeeks, num } from '#lib/format.js';
	import { newDishes } from '#lib/goal.js';
	import type { Goal, Award, AwardProgress, Badge, StreakBadge } from '#lib/types.js';
	import AwardMedal from './AwardMedal.svelte';
	import Medal from './Medal.svelte';
	import Progress from './Progress.svelte';

	let {
		goals,
		awards,
		badges,
		streaks,
		weeks,
		progress
	}: { /** Goals of years reached. */ goals: Goal[]; awards: Award[]; badges: Badge[]; streaks: StreakBadge[]; /** Of one's own streak. */ weeks: number | null; progress: AwardProgress[] } = $props();
	const some = $derived(goals.length || awards.length || badges.length || streaks.length || weeks);
	const levelOf = (weeks: number) => (weeks >= 52 ? 4 : weeks >= 26 ? 3 : weeks >= 12 ? 2 : 1);
</script>

{#if some || progress.length}
	<section class="card awards" aria-labelledby="awards-title">
		<h2 id="awards-title">Награды</h2>
		{#if some}
			<ul class="badges">
				{#each awards as award (award.code)}
					<li><AwardMedal code={award.code} level={award.level} size={60} /><span>{award.title}<br /><small class="muted">{award.level_name}</small></span></li>
				{/each}
				{#if weeks}<li><AwardMedal code="together" level={levelOf(weeks)} size={60} /><span>{inWeeks(weeks)} подряд<br /><small class="muted">с готовкой</small></span></li>{/if}
				{#each streaks as streak (streak.partner?.id ?? 0)}
					<li><AwardMedal code="together" level={levelOf(streak.weeks)} size={60} /><span>Вместе {inWeeks(streak.weeks)}<br /><small class="muted">{#if streak.partner}с <a href="/u/{streak.partner.handle}">@{streak.partner.handle}</a>{:else}серия на двоих{/if}</small></span></li>
				{/each}
				{#each goals as goal (goal.year)}<li><AwardMedal code="goal" level={levelOf(goal.target)} size={60} /><span>Цель {goal.year}<br /><small class="muted">{newDishes(goal.count)}</small></span></li>{/each}
				{#each badges as badge (badge.id)}
					<li><a href="/challenges/{badge.id}"><Medal badge={badge.badge} size={60} /><span>{badge.title}<br /><small class="muted">челлендж</small></span></a></li>
				{/each}
			</ul>
		{:else}
			<p class="muted">Пока наград нет. Первые совсем рядом: опубликуйте рецепт или отметьте пять приготовленных блюд.</p>
		{/if}
		{#if progress.length}
			<details class="award-progress">
				<summary>Все награды и что осталось до следующей</summary>
				<p class="muted">Это видите только вы. Полученная награда остаётся навсегда.</p>
				<ul>
					{#each progress as item (item.code)}
						<li>
							<AwardMedal code={item.code} level={item.level} size={40} />
							<span>
								<strong>{item.title}</strong> <span class="muted">{item.what}</span>
								{#if item.next}<Progress value={item.value} target={item.next} label="Сейчас" />{:else}<span class="progress">Высший уровень, сейчас {num(item.value)}</span>{/if}
							</span>
						</li>
					{/each}
				</ul>
			</details>
		{/if}
	</section>
{/if}
