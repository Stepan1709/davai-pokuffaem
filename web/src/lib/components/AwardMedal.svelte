<script lang="ts">
	/** The medal of an award: a picture of what it is for, a rim and dots of its level; grey until won. */
	let { code, level, size = 64 }: { code: string; level: number; size?: number } = $props();
</script>

<svg class={['medal', level && `won level-${level}`]} viewBox="0 0 100 120" width={size} height={size * 1.2} aria-hidden="true">
	<path class="medal-ribbon" d="M28 70L18 116L36 106L48 118L54 76ZM72 70L82 116L64 106L52 118L46 76Z" />
	<circle class="medal-rim" cx="50" cy="46" r="45" />
	<circle class="medal-face" cx="50" cy="46" r="37" />
	<g class="medal-sign" transform="translate(26 {level ? 18 : 22}) scale(2)">
		{#if code === 'together'}
			<path d="M12.500 3c1 4 6 6.500 6 12a6.500 6.500 0 0 1-13 0c0-3 1.700-4.700 3-6.700.4 1.700 1.200 2.500 2 3C11.400 8 10.500 6 12.500 3Z" />
		{:else if code === 'recipes'}
			<path d="M12 6C10 4.500 7 4 3.500 4v14c3.500 0 6.500.5 8.500 2 2-1.500 5-2 8.500-2V4C17 4 14 4.500 12 6ZM12 6v14" />
		{:else if code === 'cooked'}
			<path d="M4 10h16v6a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4ZM2 12h2M20 12h2M3.500 7.500h17M10 5h4" />
		{:else if code === 'posts'}
			<path d="M12 20h8M16 4.500a2.100 2.100 0 0 1 3 3L8 18.500l-4 1 1-4Z" />
		{:else if code === 'comments'}
			<path d="M4 5h16v11h-9l-4.500 4v-4H4ZM8 9h8M8 12h5" />
		{:else if code === 'likes_given'}
			<path d="M12 12S7 9 7 5.700A2.700 2.700 0 0 1 12 4.200a2.700 2.700 0 0 1 5 1.500C17 9 12 12 12 12ZM3 15h3l4 1.500h4M6 20l5 1 9-4.500c-.8-1.600-2.300-1.600-3.500-1L12 18" />
		{:else if code === 'likes_received'}
			<path d="M12 20S4 15 4 9.500A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 8 2.500C20 15 12 20 12 20Z" />
		{:else if code === 'views'}
			<path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12Z" /><circle cx="12" cy="12" r="3" />
		{:else if code === 'followers'}
			<circle cx="9" cy="8" r="3.500" /><path d="M2.500 20c0-4 2.500-6.500 6.500-6.500s6.500 2.500 6.500 6.500M15.500 5a3.200 3.200 0 0 1 0 6M18 14.500c2.300.8 3.500 2.800 3.500 5.500" />
		{:else}
			<path d="M6 21V4M6 5h12l-2.500 4L18 13H6" />
		{/if}
	</g>
	{#each { length: level }, i (i)}<circle class="medal-dot" cx={50 + (i - (level - 1) / 2) * 11} cy="74" r="3.6" />{/each}
</svg>
