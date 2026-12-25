<script lang="ts">
	/** The shared streaks of a person on their profile. */
	import { inWeeks } from '#lib/format.js';
	import type { Flame } from '#lib/types.js';
	import Avatar from './Avatar.svelte';
	import FlameMark from './FlameMark.svelte';

	let { streaks, own }: { streaks: Flame[]; own: boolean } = $props();
</script>

{#if streaks.length}
	<section class="card together" aria-labelledby="together-title">
		<div class="row together-head">
			<h2 id="together-title">Готовим вместе</h2>
			{#if own}<a href="/my/together">Мои серии</a>{/if}
		</div>
		<ul>
			{#each streaks as streak (streak.partner.id)}
				<li>
					<FlameMark length={streak.length} size={48} />
					<a class="person" href="/u/{streak.partner.handle}"><Avatar face={streak.partner} size={36} /><span><strong>{streak.partner.name}</strong><span class="muted">{streak.length ? `вместе ${inWeeks(streak.length)}` : streak.best ? 'начинают заново' : 'начинают серию'}{#if streak.best > streak.length}, рекорд {inWeeks(streak.best)}{/if}</span></span></a>
				</li>
			{/each}
		</ul>
	</section>
{/if}
