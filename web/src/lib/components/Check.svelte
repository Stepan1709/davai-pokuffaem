<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		name,
		checked = false,
		value,
		error = '',
		required = false,
		children
	}: {
		name: string;
		checked?: boolean;
		value?: string;
		error?: string;
		required?: boolean;
		children: Snippet;
	} = $props();
</script>

<div class="field">
	<label class="check">
		<input type="checkbox" {name} {checked} {value} {required} />
		<span>{@render children()}</span>
	</label>
	{#if error}<p class="field-error" role="alert">{error}</p>{/if}
</div>
