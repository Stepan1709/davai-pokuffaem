<script lang="ts">
	/** The flame of a shared streak with its weeks; grey while there is nothing to lose. */
	let { length, size = 56 }: { length: number; size?: number } = $props();
</script>

<span class={['flame', length && 'lit']} style:--size="{size}px">
	<svg viewBox="0 0 48 56" aria-hidden="true">
		<path class="flame-outer" d="M25 2c2 9 15 15 15 31a16 16 0 0 1-32 0c0-7 4-11 7-16 1 4 3 6 5 7 2-8 0-14 5-22Z" />
		<path class="flame-inner" d="M25 24c1 6 7 8 7 15a8 8 0 0 1-16 0c0-4 2-6 4-9 1 2 2 3 3 3 1-3 0-6 2-9Z" />
	</svg>
	<strong>{length}</strong>
</span>
