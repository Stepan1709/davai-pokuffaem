<script lang="ts">
	/** A folded form of a complaint: a reason from the list and a few words. */
	import type { Snippet } from 'svelte';
	import Field from './Field.svelte';

	let {
		reasons,
		what,
		action = '?/report',
		children
	}: { reasons: Record<string, string>; what: string; action?: string; children?: Snippet } = $props();
</script>

<details class="report-form">
	<summary>Пожаловаться на {what}</summary>
	<form class="form" method="post" {action}>
		{@render children?.()}
		<Field label="Причина" name="reason" as="select" value="" options={[['', 'выберите причину'], ...Object.entries(reasons)]} />
		<Field label="Подробнее, если нужно (до 200 символов)" name="comment" as="textarea" rows={2} maxlength={200} />
		<div><button class="btn btn-secondary" type="submit">Пожаловаться</button></div>
	</form>
</details>
