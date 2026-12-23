<script lang="ts">
	/** «Я приготовил»: marks the dish as cooked today, or takes today's mark back. */
	import Icon from './Icon.svelte';
	import type { Cooked } from '#lib/types.js';

	let {
		cooked,
		confirmed,
		next,
		page = ''
	}: {
		cooked?: Cooked;
		confirmed?: boolean;
		/** Where a guest returns after signing in. */
		next: string;
		/** The recipe page, when the button is shown elsewhere; on the page itself nothing reloads. */
		page?: string;
	} = $props();
</script>

{#if !cooked}
	<a class="btn btn-secondary cooked-btn" href="/auth/login?next={encodeURIComponent(next)}" title="Войдите, чтобы отмечать приготовленное"><Icon name="done" /> Я приготовил</a>
{:else if cooked.today}
	<form method="post" action="{page}?/uncooked">
		<button class="btn btn-secondary cooked-btn on" type="submit" title="Убрать сегодняшнюю отметку"><Icon name="done" /> Приготовлено сегодня</button>
	</form>
{:else if confirmed}
	<form method="post" action="{page}?/cooked">
		<button class="btn btn-secondary cooked-btn" type="submit" title="Отметить, что вы приготовили это блюдо сегодня"><Icon name="done" /> Я приготовил</button>
	</form>
{/if}
