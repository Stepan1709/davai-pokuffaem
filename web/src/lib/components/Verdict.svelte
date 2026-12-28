<script lang="ts">
	import type { Verdict } from '#lib/types.js';

	let { verdict }: { verdict: Verdict } = $props();
	// Optional products can simply be left out: then the dish suits as it is.
	const leaveOut = $derived(verdict.problems.every((problem) => problem.optional));
</script>

<section class="ym-hide-content warning" aria-label="Предупреждение">
	<h2>{leaveOut ? 'Подойдёт, если не класть то, что по желанию' : 'Вам не подходит'}</h2>
	<ul>
		{#each verdict.problems as problem (problem.line)}
			<li>{problem.line}{problem.optional ? ' (по желанию)' : ''}: {problem.reasons.join('; ')}</li>
		{/each}
	</ul>
	{#if verdict.instead}
		<p>Подойдёт с заменами:</p>
		<ul>
			{#each verdict.instead as item (item.old)}
				<li>{item.new ? `вместо «${item.old}» — «${item.new}»` : `без «${item.old}»`}</li>
			{/each}
		</ul>
	{:else if verdict.similar.length}
		<p>Похожие рецепты, которые вам подходят:</p>
		<ul>
			{#each verdict.similar as [slug, title] (slug)}<li><a href="/recipe/{slug}/">{title}</a></li>{/each}
		</ul>
	{/if}
</section>
