<script lang="ts">
	import Avatar from '#lib/components/Avatar.svelte';
	import Field from '#lib/components/Field.svelte';
	import Notice from '#lib/components/Notice.svelte';

	let { data, form } = $props();
	// A refused form comes back with what was typed and its errors.
	const values = $derived((form?.values as typeof data.values | undefined) ?? data.values);
	const errors = $derived((form?.errors as Record<string, string> | undefined) ?? data.errors);
	let picture = $derived(Number(values.default_avatar));
</script>

<svelte:head><title>Настройки профиля — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="card stack" style="max-width: 44rem; margin-inline: auto">
		<h1>Настройки профиля</h1>
		<p class="muted">
			Ваша страница: <a href="/u/{data.face.handle}">/u/{data.face.handle}</a>. Ещё:
			<a href="/profile">анкета питания</a>, <a href="/account">почта и способы входа</a>.
		</p>
		{#if data.saved}<Notice kind="ok">Сохранено.</Notice>{/if}
		{#if form?.error && !form?.errors}<Notice>{form.error}</Notice>{/if}

		<h2>Аватар</h2>
		<div class="avatar-row">
			<Avatar face={data.face} size={96} />
			<div class="stack">
				<form class="row" method="post" action="?/avatar" enctype="multipart/form-data">
					<input type="file" name="avatar" accept="image/jpeg,image/png,image/webp" required />
					<button class="btn btn-secondary" type="submit">Загрузить</button>
				</form>
				{#if data.face.avatar}
					<form method="post" action="?/drop">
						<button class="btn btn-secondary" type="submit">Убрать фото, вернуть картинку</button>
					</form>
				{/if}
				<p class="muted">JPEG, PNG или WebP до 5 МБ, обрежем до квадрата.</p>
			</div>
		</div>

		<form class="form stack" method="post" action="?/save">
			<fieldset class="avatar-choice">
				<legend>Картинка, если фото нет</legend>
				{#each Array.from({ length: data.pictures }, (_, i) => i + 1) as n (n)}
					<label>
						<input type="radio" name="default_avatar" value={n} checked={picture === n} onchange={() => (picture = n)} />
						<Avatar face={data.face} picture={n} size={48} />
					</label>
				{/each}
			</fieldset>
			{#if errors.default_avatar}<p class="field-error">{errors.default_avatar}</p>{/if}
			<Field label="Ник" name="handle" value={values.handle} error={errors.handle} maxlength={31}
				hint="Латинские буквы, цифры и «_», от 3 до 30 знаков. По нику открывается ваша страница." />
			<Field label="Имя" name="display_name" value={values.display_name} error={errors.display_name} maxlength={50} />
			<Field label="О себе" name="bio" as="textarea" rows={3} value={values.bio} error={errors.bio} maxlength={300} />
			<label class="check">
				<input type="checkbox" name="closed" checked={values.closed} />
				<span>Закрытый профиль: посты и списки подписок видят только те, чью заявку вы приняли</span>
			</label>
			<p><button class="btn" type="submit">Сохранить</button></p>
		</form>
	</div>
</main>
