<script lang="ts">
	import { onMount } from 'svelte';
	import Field from './Field.svelte';
	import Notice from './Notice.svelte';
	import RecipePicker from './RecipePicker.svelte';
	import type { FoundRecipe, PostForm } from '#lib/server/posts.js';

	let { data, form }: { data: PostForm; form: (Partial<PostForm> & { error?: string }) | null } = $props();
	const values = $derived(form?.values ?? data.values);
	const errors = $derived(form?.errors ?? data.errors);
	const editing = $derived(data.post_id !== null);

	// The recipes of the post, in order: what the server knows, until changed here.
	type Block = PostForm['recipes'][number];
	type Chosen = { address: string; block: Block | null };
	function known(): Chosen[] {
		const blocks = form?.recipes ?? data.recipes;
		return values.recipes.map((address) => ({
			address,
			block: blocks.find((b) => b.slug === address.trim().replace(/\/+$/, '').split('/').pop()) ?? null
		}));
	}
	let edited = $state<Chosen[] | null>(null);
	const chosen = $derived(edited ?? known());
	const full = $derived(chosen.length >= data.max_recipes);
	// With scripts the recipes are chosen in a window; without them they are typed in fields.
	let live = $state(false);
	onMount(() => (live = true));
	let picking = $state(false);
	function add(found: FoundRecipe) {
		if (chosen.some((c) => c.block?.slug === found.slug) || full) return;
		edited = [...chosen, { address: found.slug, block: found }];
	}
	function drop(index: number) {
		edited = chosen.filter((_, i) => i !== index);
	}
	function up(index: number) {
		const next = [...chosen];
		[next[index - 1], next[index]] = [next[index], next[index - 1]];
		edited = next;
	}
</script>

<svelte:head><title>{editing ? 'Изменить пост' : 'Новый пост'} — Давай покуфаем</title></svelte:head>

<main class="container">
	<form class="card form stack post-form" method="post" enctype="multipart/form-data">
		<h1>{editing ? 'Изменить пост' : 'Новый пост'}</h1>
		{#if form?.error && !form?.errors}<Notice>{form.error}</Notice>{/if}
		<Field label="Текст" name="text" as="textarea" rows={6} maxlength={3000} value={values.text} error={errors.text}
			hint="До 3000 символов. Ссылка на рецепт с нашего сайта станет карточкой рецепта под текстом." />
		{#if live}
			{#each chosen as item (item.address)}<input type="hidden" name="recipe" value={item.address} />{/each}
			<div class="field">
				<span class="label">Рецепты, о которых пост{#if chosen.length}{` (${chosen.length} из ${data.max_recipes})`}{/if}</span>
				{#if chosen.length}
					<ol class="chosen-recipes">
						{#each chosen as item, i (item.address)}
							<li>
								{#if item.block}
									<div class="recipe-block">
										{#if item.block.photo}<img src={item.block.photo} alt="" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
										<span><strong>{item.block.title}</strong>{#if item.block.description}<span class="muted">{item.block.description}</span>{/if}</span>
									</div>
								{:else}
									<p class="muted">Рецепт по адресу «{item.address}»</p>
								{/if}
								<div class="chosen-tools">
									{#if i > 0}<button class="btn btn-secondary" type="button" onclick={() => up(i)} aria-label="Поднять выше «{item.block?.title ?? item.address}»">↑ Выше</button>{/if}
									<button class="btn btn-secondary" type="button" onclick={() => drop(i)} aria-label="Убрать «{item.block?.title ?? item.address}»">Убрать</button>
								</div>
							</li>
						{/each}
					</ol>
				{/if}
				{#if errors.recipe && !edited}<p class="field-error">{errors.recipe}</p>{/if}
				{#if full}
					<p class="muted">Прикреплено {data.max_recipes} рецепта — больше к одному посту нельзя.</p>
				{:else}
					<div><button class="btn btn-secondary" type="button" onclick={() => (picking = true)}>＋ Прикрепить рецепт</button></div>
				{/if}
			</div>
			<RecipePicker bind:open={picking} chosen={add} taken={chosen.map((c) => c.block?.slug ?? c.address)} />
		{:else}
			<fieldset class="field plain-recipes">
				<legend class="label">Рецепты, о которых пост: ссылка или адрес, до {data.max_recipes}</legend>
				{#each Array.from({ length: data.max_recipes }, (_, i) => i) as i (i)}
					<input class="ym-disable-keys" id="post-recipe-{i}" name="recipe" value={values.recipes[i] ?? ''} maxlength={200} aria-label="Рецепт {i + 1}" />
				{/each}
				{#if errors.recipe}<p class="field-error">{errors.recipe}</p>{/if}
			</fieldset>
		{/if}
		{#if !editing}
			<div class="field">
				<label for="post-photos">Фото, до {data.max_photos}</label>
				<input id="post-photos" type="file" name="photo" accept="image/jpeg,image/png,image/webp" multiple />
				{#if errors.photos}<p class="field-error">{errors.photos}</p>{/if}
			</div>
		{/if}
		<label class="check">
			<input type="checkbox" name="comments_enabled" checked={values.comments_enabled} />
			<span>Разрешить комментарии</span>
		</label>
		<div class="row">
			<button class="btn" type="submit">{editing ? 'Сохранить' : 'Опубликовать'}</button>
			<a class="btn btn-secondary" href={editing ? `/p/${data.post_id}` : '/'}>Отмена</a>
		</div>
	</form>
</main>
