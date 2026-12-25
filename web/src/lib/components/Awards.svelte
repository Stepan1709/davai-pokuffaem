<script lang="ts">
	/** The awards of a person and the badges of challenges; the owner also sees what is still ahead. */
	import { num } from '#lib/format.js';
	import type { Award, AwardProgress, Badge } from '#lib/types.js';
	import AwardMedal from './AwardMedal.svelte';
	import Medal from './Medal.svelte';
	import Progress from './Progress.svelte';

	let { awards, badges, progress }: { awards: Award[]; badges: Badge[]; progress: AwardProgress[] } = $props();
</script>

{#if awards.length || badges.length || progress.length}
	<section class="card awards" aria-labelledby="awards-title">
		<h2 id="awards-title">Награды</h2>
		{#if awards.length || badges.length}
			<ul class="badges">
				{#each awards as award (award.code)}
					<li><AwardMedal code={award.code} level={award.level} size={60} /><span>{award.title}<br /><small class="muted">{award.level_name}</small></span></li>
				{/each}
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
