<script lang="ts">
	/** Under the ingredients: puts them in the shopping list for the servings shown, or takes them out. */
	import Icon from './Icon.svelte';
	import Notice from './Notice.svelte';

	let {
		slug,
		servings,
		listed,
		signedIn,
		confirmed,
		error
	}: {
		slug: string;
		servings: number;
		/** For how many servings it is in the list now. */
		listed?: number | null;
		signedIn: boolean;
		confirmed?: boolean;
		error?: string;
	} = $props();
</script>

<div class="row to-shopping">
	{#if !signedIn}
		<a class="btn btn-secondary with-icon" href="/auth/login?next=/recipe/{slug}/"><Icon name="basket" /> Войдите, чтобы собрать список покупок</a>
	{:else if listed}
		{#if listed !== servings}
			<form method="post" action="?/buy"><input type="hidden" name="servings" value={servings} /><button class="btn btn-secondary with-icon" type="submit"><Icon name="basket" /> Пересчитать в списке на {servings} порц.</button></form>
		{/if}
		<span class="with-icon in-shopping" role="status"><Icon name="done" /> <span>В <a href="/my/shopping">списке покупок</a>, порций: {listed}</span></span>
		<form method="post" action="?/notBuy"><button class="link-btn muted" type="submit">Убрать</button></form>
	{:else if confirmed}
		<form method="post" action="?/buy"><input type="hidden" name="servings" value={servings} /><button class="btn btn-secondary with-icon" type="submit"><Icon name="basket" /> В список покупок</button></form>
	{/if}
</div>
{#if error}<Notice>{error}</Notice>{/if}
