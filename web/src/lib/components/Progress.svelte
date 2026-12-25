<script lang="ts">
	import { num } from '#lib/format.js';

	let { value, target, label }: { value: number; target: number; label: string } = $props();
</script>

<span class="progress">
	<span class="progress-line" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={target} aria-valuenow={Math.min(value, target)}><span style:width="{Math.min(100, (value / target) * 100)}%"></span></span>
	<span>{label}: <strong>{num(value)}</strong>{value > target ? `, цель ${num(target)}` : ` из ${num(target)}`}</span>
</span>
