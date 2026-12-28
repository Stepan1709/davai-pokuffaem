<script lang="ts">
	/** The percent on a card. */
	import { level } from '#lib/match.js';

	let { percent }: { percent: number | null | undefined } = $props();
</script>

{#if percent !== null && percent !== undefined}
	<span class="ym-hide-content match-chip match-{level(percent)}" title={percent ? `Подойдёт вам на ${percent}%` : 'Вам не подходит'}>{percent}%<span class="sr-only">{percent ? ' подойдёт вам' : ' вам не подходит'}</span></span>
{/if}
