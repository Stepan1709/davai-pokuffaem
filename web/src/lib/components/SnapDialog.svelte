<script lang="ts">
	/** A window to show what came out: one photo and a few words, under the recipe or in the feed too. */
	import { enhance } from '$app/forms';
	import { invalidateAll } from '$app/navigation';
	import Field from './Field.svelte';

	let { open = $bindable(false), added }: { open?: boolean; /** The photo is there. */ added: () => void } = $props();
	let error = $state('');
	let sending = $state(false);
	let preview = $state('');

	function chose(event: Event & { currentTarget: HTMLInputElement }) {
		if (preview) URL.revokeObjectURL(preview);
		const file = event.currentTarget.files?.[0];
		preview = file ? URL.createObjectURL(file) : '';
		error = '';
	}

	function send(form: HTMLFormElement) {
		const enhanced = enhance(form, () => {
			sending = true;
			error = '';
			return async ({ result }) => {
				if (result.type === 'success') {
					await invalidateAll();
					open = false;
					added();
				} else if (result.type === 'failure') error = String(result.data?.error ?? 'Не удалось добавить фото.');
				else error = 'Не удалось добавить фото. Проверьте связь: файл должен быть не больше 8 МБ.';
				sending = false;
			};
		});
		return () => enhanced.destroy();
	}

	function shown(dialog: HTMLDialogElement) {
		dialog.showModal();
		const closed = () => (open = false);
		dialog.addEventListener('close', closed);
		return () => {
			dialog.removeEventListener('close', closed);
			if (preview) URL.revokeObjectURL(preview);
		};
	}
	function backdrop(event: MouseEvent) {
		if (event.target === event.currentTarget && !sending) (event.currentTarget as HTMLDialogElement).close();
	}
</script>

<dialog class="report-dialog" {@attach shown} onclick={backdrop} aria-labelledby="snap-title">
	<form class="form" method="post" action="?/snapAdd" enctype="multipart/form-data" {@attach send}>
		<h2 id="snap-title">Что получилось?</h2>
		<label class={['snap-choose', preview && 'chosen']}>
			{#if preview}<img src={preview} alt="Выбранное фото" />{:else}<span>Выбрать фото или снять</span>{/if}
			<input class="sr-only" type="file" name="photo" accept="image/jpeg,image/png,image/webp" required onchange={chose} />
		</label>
		<Field label="Что поменяли, как вышло (по желанию)" name="text" as="textarea" rows={3} maxlength={300} />
		<label class="check"><input type="checkbox" name="feed" value="on" /> <span>Показать и в ленте, обычным постом</span></label>
		{#if error}<p class="field-error" role="alert">{error}</p>{/if}
		<div class="row">
			<button class="btn" type="submit" disabled={sending || !preview}>{sending ? 'Загружаем…' : 'Добавить фото'}</button>
			<button class="btn btn-secondary" type="button" disabled={sending} onclick={() => (open = false)}>Отмена</button>
		</div>
	</form>
</dialog>
