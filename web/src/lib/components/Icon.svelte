<script lang="ts">
	/** Small line pictures for buttons that show no words. */
	let { name }: { name: 'share' | 'pen' | 'bookmark' | 'bookmarked' | 'done' | 'basket' | 'cross' | 'board' | 'calendar' | 'camera' } = $props();
</script>

<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
	{#if name === 'share'}
		<circle cx="18" cy="5" r="3" /><circle cx="6" cy="12" r="3" /><circle cx="18" cy="19" r="3" />
		<path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4" />
	{:else if name === 'done'}
		<path d="M5 12.5l4.5 4.5L19 7.5" />
	{:else if name === 'basket'}
		<path d="M3 10h18l-1.8 9.2a1 1 0 0 1-1 .8H5.800a1 1 0 0 1-1-.8Z" /><path d="M8 10l3-6M16 10l-3-6M9.500 13.500v3M14.500 13.500v3" />
	{:else if name === 'cross'}
		<path d="M7 7l10 10M17 7L7 17" />
	{:else if name === 'camera'}
		<path d="M4 8h3.500l1.500-2.500h6L16.500 8H20a1 1 0 0 1 1 1v9.500a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z" /><circle cx="12" cy="13.500" r="3.500" />
	{:else if name === 'calendar'}
		<path d="M4 6h16v14H4ZM4 10.500h16M8.500 3.500v4M15.500 3.500v4" />
	{:else if name === 'board'}
		<rect x="3.5" y="4" width="17" height="16" rx="2" /><path d="M10 4v16M10 11h10.5" />
	{:else if name === 'pen'}
		<path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
	{:else}
		<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2Z" fill={name === 'bookmarked' ? 'currentColor' : 'none'} />
	{/if}
</svg>
