<script lang="ts">
	/** «Подойдёт вам: 87%» on the page of a recipe, with the reasons; the goals of the day apart. */
	import { level, missing } from '#lib/match.js';
	import type { Fit, Match } from '#lib/types.js';

	let { match, fit }: { match: Match; fit?: Fit | null } = $props();
</script>

<section class="ym-hide-content match-block" aria-label="Подойдёт ли вам">
	{#if match.percent === null}
		<p class="match-line">{missing(match.left)}, и мы подскажем, насколько вам подойдёт рецепт. <a href="/my/taste">Рассказать о вкусе сразу</a></p>
	{:else if match.percent === 0}
		<p class="match-line"><span class="match-chip match-none">0%</span> <strong>Вам не подходит</strong>{#if match.instead !== null}<span>, с заменой: <span class="match-chip match-{level(match.instead)}">{match.instead}%</span></span>{/if}</p>
	{:else}
		<p class="match-line"><strong>Подойдёт вам:</strong> <span class="match-chip match-{level(match.percent)}">{match.percent}%</span></p>
		{#if match.reasons.length}
			<ul class="match-reasons">
				{#each match.reasons as reason (reason.text)}<li class={{ against: !reason.good }}><span aria-hidden="true">{reason.good ? '＋' : '−'}</span> {reason.text}</li>{/each}
			</ul>
		{/if}
		<p class="muted match-more">Видите только вы. <a href="/my/taste">Настроить вкус</a></p>
	{/if}
	{#if fit}
		<p class="match-fit">{#if fit.fits}<strong>Вписывается в вашу цель.</strong> {/if}Порция от дневной цели: {fit.parts.map(([name, part]) => `${name} ${part}%`).join(', ')}.</p>
	{/if}
</section>
