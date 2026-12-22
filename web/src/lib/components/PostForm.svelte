<script lang="ts">
	import Field from './Field.svelte';
	import Notice from './Notice.svelte';
	import type { PostForm } from '#lib/server/posts.js';

	let { data, form }: { data: PostForm; form: (Partial<PostForm> & { error?: string }) | null } = $props();
	const values = $derived(form?.values ?? data.values);
	const errors = $derived(form?.errors ?? data.errors);
	const recipe = $derived(form?.recipe !== undefined ? form.recipe : data.recipe);
	const editing = $derived(data.post_id !== null);
</script>

<svelte:head><title>{editing ? 'Изменить пост' : 'Новый пост'} — Давай покуфаем</title></svelte:head>

<main class="container">
	<form class="card form stack post-form" method="post" enctype="multipart/form-data">
		<h1>{editing ? 'Изменить пост' : 'Новый пост'}</h1>
		{#if form?.error && !form?.errors}<Notice>{form.error}</Notice>{/if}
		<Field label="Текст" name="text" as="textarea" rows={6} maxlength={3000} value={values.text} error={errors.text}
			hint="До 3000 символов. Ссылка на рецепт с нашего сайта станет карточкой рецепта под текстом." />
		<Field label="Рецепт, о котором пост (ссылка или адрес)" name="recipe" value={values.recipe} error={errors.recipe} maxlength={200} />
		{#if recipe}
			<div class="recipe-block">
				{#if recipe.photo}<img src={recipe.photo} alt="" />{:else}<span class="recipe-block-empty" aria-hidden="true">🍲</span>{/if}
				<span><strong>{recipe.title}</strong>{#if recipe.description}<span class="muted">{recipe.description}</span>{/if}</span>
			</div>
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
