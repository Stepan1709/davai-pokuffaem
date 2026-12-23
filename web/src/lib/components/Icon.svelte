<script lang="ts">
	/** Small line pictures for buttons that show no words. */
	let { name }: { name: 'share' | 'pen' | 'bookmark' | 'bookmarked' | 'done' } = $props();
</script>

<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
	{#if name === 'share'}
		<circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" />
		<path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4" />
	{:else if name === 'done'}
		<path d="M5 12.5l4.5 4.5L19 7.5" />
	{:else if name === 'pen'}
		<path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
	{:else}
		<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2Z" fill={name === 'bookmarked' ? 'currentColor' : 'none'} />
	{/if}
</svg>
