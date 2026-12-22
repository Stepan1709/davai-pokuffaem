<script lang="ts">
	/** Three dots that open a small menu; it closes on a choice, outside a click or Escape. */
	let { items, label = 'Ещё' }: { items: [string, () => void][]; label?: string } = $props();

	let open = $state(false);
	let root: HTMLElement | undefined = $state();

	function outside(event: MouseEvent) {
		if (open && root && !root.contains(event.target as Node)) open = false;
	}
	function key(event: KeyboardEvent) {
		if (open && event.key === 'Escape') open = false;
	}
	function choose(action: () => void) {
		open = false;
		action();
	}
</script>

<svelte:window onclick={outside} onkeydown={key} />

<div class="more-menu" bind:this={root}>
	<button type="button" class="more-button" aria-label={label} aria-haspopup="menu" aria-expanded={open} onclick={() => (open = !open)}>
		<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="5" cy="12" r="2" fill="currentColor" /><circle cx="12" cy="12" r="2" fill="currentColor" /><circle cx="19" cy="12" r="2" fill="currentColor" /></svg>
	</button>
	{#if open}
		<div class="more-list" role="menu">
			{#each items as [text, action] (text)}
				<button type="button" role="menuitem" onclick={() => choose(action)}>{text}</button>
			{/each}
		</div>
	{/if}
</div>
