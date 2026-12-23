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

	// The recipe of the post: what the server knows, until one is chosen or removed here.
	type Block = PostForm['recipe'];
	let picked = $state<{ address: string; block: Block } | null>(null);
	const address = $derived(picked ? picked.address : values.recipe);
	const recipe = $derived(picked ? picked.block : form?.recipe !== undefined ? form.recipe : data.recipe);
	// With scripts the recipe is chosen in a window; without them it is typed in a field.
	let live = $state(false);
	onMount(() => (live = true));
	let picking = $state(false);
	function chosen(found: FoundRecipe) {
		picked = { address: found.slug, block: found };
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
			<input type="hidden" name="recipe" value={address} />
			<div class="field">
				<span class="label">Рецепт, о котором пост</span>
				{#if recipe}
					<div class="recipe-block">
						{#if recipe.photo}<img src={recipe.photo} alt="" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
						<span><strong>{recipe.title}</strong>{#if recipe.description}<span class="muted">{recipe.description}</span>{/if}</span>
					</div>
				{:else if address}
					<p class="muted">Рецепт по адресу «{address}»</p>
				{/if}
				{#if errors.recipe && !picked}<p class="field-error">{errors.recipe}</p>{/if}
				<div class="row">
					<button class="btn btn-secondary" type="button" onclick={() => (picking = true)}>
						{address ? 'Заменить рецепт' : '＋ Прикрепить рецепт'}
					</button>
					{#if address}
						<button class="btn btn-secondary" type="button" onclick={() => (picked = { address: '', block: null })}>Убрать</button>
					{/if}
				</div>
			</div>
			<RecipePicker bind:open={picking} {chosen} />
		{:else}
			<Field label="Рецепт, о котором пост (ссылка или адрес)" name="recipe" value={values.recipe} error={errors.recipe} maxlength={200} />
			{#if recipe}
				<div class="recipe-block">
					{#if recipe.photo}<img src={recipe.photo} alt="" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
					<span><strong>{recipe.title}</strong>{#if recipe.description}<span class="muted">{recipe.description}</span>{/if}</span>
				</div>
			{/if}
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
