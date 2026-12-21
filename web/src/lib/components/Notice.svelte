<script lang="ts">
	import type { Snippet } from 'svelte';

	let { kind = 'error', children }: { kind?: 'error' | 'ok' | 'info'; children: Snippet } = $props();
</script>

<p class="alert alert-{kind}" role={kind === 'error' ? 'alert' : 'status'}>{@render children()}</p>
