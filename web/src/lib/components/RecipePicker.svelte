<script lang="ts">
	/** A window to attach a recipe to a post: found by its title, a link or its address. */
	import type { FoundRecipe } from '#lib/server/posts.js';

	let {
		open = $bindable(false),
		chosen,
		taken = [],
		title = 'Прикрепить рецепт',
		there = 'уже в посте'
	}: {
		open?: boolean;
		chosen: (recipe: FoundRecipe) => void;
		taken?: string[];
		title?: string;
		/** Said of the recipes that are taken. */
		there?: string;
	} = $props();

	let query = $state('');
	let found: FoundRecipe[] = $state([]);
	let searching = $state(false);
	let failed = $state(false);
	let timer: ReturnType<typeof setTimeout> | undefined;
	// Only the answer to the latest question is shown, however the replies arrive.
	let asked = 0;

	function typed() {
		clearTimeout(timer);
		timer = setTimeout(search, 300);
	}

	async function search() {
		const q = query.trim();
		const mine = ++asked;
		if (!q) {
			found = [];
			searching = false;
			return;
		}
		searching = true;
		failed = false;
		try {
			const reply = await fetch('/posts/recipes?' + new URLSearchParams({ q }));
			const data = reply.ok ? ((await reply.json()) as { recipes: FoundRecipe[] }) : null;
			if (mine !== asked) return;
			found = data?.recipes ?? [];
			failed = !data;
		} catch {
			if (mine === asked) failed = true;
		} finally {
			if (mine === asked) searching = false;
		}
	}

	function pick(recipe: FoundRecipe) {
		chosen(recipe);
		open = false;
	}

	function shown(dialog: HTMLDialogElement) {
		query = '';
		found = [];
		failed = false;
		dialog.showModal();
		const closed = () => (open = false);
		dialog.addEventListener('close', closed);
		return () => dialog.removeEventListener('close', closed);
	}
	function backdrop(event: MouseEvent) {
		if (event.target === event.currentTarget) (event.currentTarget as HTMLDialogElement).close();
	}
</script>

{#if open}
	<dialog class="report-dialog picker-dialog" {@attach shown} onclick={backdrop} aria-labelledby="picker-title">
		<div class="form">
			<h2 id="picker-title">{title}</h2>
			<label class="field">
				<span class="label">Название, ссылка или адрес рецепта</span>
				<!-- svelte-ignore a11y_autofocus -->
				<input class="ym-disable-keys" type="search" bind:value={query} oninput={typed} placeholder="например, шарлотка" autocomplete="off" autofocus />
			</label>
			<div class="picker-results" aria-live="polite">
				{#if searching}
					<p class="muted">Ищем…</p>
				{:else if failed}
					<p class="field-error">Не удалось найти, попробуйте ещё раз.</p>
				{:else if query.trim() && !found.length}
					<p class="muted">Ничего не нашлось. Проверьте название или вставьте ссылку на рецепт.</p>
				{:else if found.length}
					<ul class="found-list">
						{#each found as recipe (recipe.slug)}
							<li>
								<button type="button" class="recipe-block found-item" onclick={() => pick(recipe)} disabled={taken.includes(recipe.slug)}>
									{#if recipe.photo}<img src={recipe.photo} alt="" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
									<span>
										<strong>{recipe.title}{#if taken.includes(recipe.slug)}{' '}<span class="chip">{there}</span>{/if}</strong>
										<span class="muted">@{recipe.author}{#if recipe.description}{' · '}{recipe.description}{/if}</span>
									</span>
								</button>
							</li>
						{/each}
					</ul>
				{/if}
			</div>
			<div><button class="btn btn-secondary" type="button" onclick={() => (open = false)}>Отмена</button></div>
		</div>
	</dialog>
{/if}
