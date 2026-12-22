<script lang="ts">
	/** A complaint in a small window over the page: a reason from the list and a few words. */
	import { enhance } from '$app/forms';
	import Field from './Field.svelte';

	let {
		open = $bindable(false),
		reasons,
		what,
		action,
		fields = {}
	}: {
		open?: boolean;
		reasons: Record<string, string>;
		what: string;
		action: string;
		fields?: Record<string, string | number>;
	} = $props();

	// Sent without leaving the page: a thank-you or the reason of a refusal shows in the window.
	let sent = $state(false);
	let error = $state('');
	let sending = $state(false);
	function sending_(form: HTMLFormElement) {
		const enhanced = enhance(form, () => {
			sending = true;
			error = '';
			return async ({ result }) => {
				sending = false;
				if (result.type === 'redirect' || result.type === 'success') sent = true;
				else if (result.type === 'failure') error = String(result.data?.error ?? 'Не удалось отправить жалобу.');
				else error = 'Не удалось отправить жалобу. Попробуйте ещё раз.';
			};
		});
		return () => enhanced.destroy();
	}

	function shown(dialog: HTMLDialogElement) {
		sent = false;
		error = '';
		dialog.showModal();
		const closed = () => (open = false);
		dialog.addEventListener('close', closed);
		return () => dialog.removeEventListener('close', closed);
	}
	// A click on the dimmed backdrop closes the window, as Escape does.
	function backdrop(event: MouseEvent) {
		if (event.target === event.currentTarget) (event.currentTarget as HTMLDialogElement).close();
	}
</script>

{#if open}
	<dialog class="report-dialog" {@attach shown} onclick={backdrop} aria-labelledby="report-title">
		{#if sent}
			<div class="form">
				<h2 id="report-title">Жалоба отправлена</h2>
				<p>Спасибо! Модератор посмотрит, если жалоб наберётся несколько.</p>
				<div><button class="btn" type="button" onclick={() => (open = false)}>Закрыть</button></div>
			</div>
		{:else}
		<form class="form" method="post" {action} {@attach sending_}>
			<h2 id="report-title">Пожаловаться на {what}</h2>
			{#if error}<p class="field-error">{error}</p>{/if}
			{#each Object.entries(fields) as [name, value] (name)}<input type="hidden" {name} {value} />{/each}
			<Field label="Причина" name="reason" as="select" value="" required options={[['', 'выберите причину'], ...Object.entries(reasons)]} />
			<Field label="Подробнее, если нужно (до 200 символов)" name="comment" as="textarea" rows={3} maxlength={200} />
			<div class="row">
				<button class="btn" type="submit" disabled={sending}>{sending ? 'Отправляем…' : 'Отправить жалобу'}</button>
				<button class="btn btn-secondary" type="button" onclick={() => (open = false)}>Отмена</button>
			</div>
		</form>
		{/if}
	</dialog>
{/if}
