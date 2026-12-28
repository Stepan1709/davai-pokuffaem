<script lang="ts">
	/** Once in a while a signed-in person who has not written yet is asked for feedback. */
	import { onMount } from 'svelte';

	let shown = $state(false);
	let thanks = $state(false);
	let error = $state('');
	let text = $state('');

	onMount(async () => {
		const answer = await fetch('/feedback/prompt').catch(() => null);
		shown = answer?.status === 200;
	});

	async function send(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		const answer = await fetch('/feedback/send', { method: 'POST', body: new URLSearchParams({ text }) }).catch(() => null);
		if (answer?.status === 204) {
			thanks = true;
			setTimeout(() => (shown = false), 3000);
		} else {
			error = (await answer?.text()) || 'Не удалось отправить, попробуйте позже.';
		}
	}
</script>

{#if shown}
	<div class="feedback-prompt" role="dialog" aria-labelledby="feedback-title">
		{#if thanks}
			<p style="margin: 0">Спасибо за отзыв!</p>
		{:else}
			<h2 id="feedback-title">Помогите сделать сайт лучше</h2>
			<p>Напишите, что вам нравится, а что нет, что добавить на платформу, а что убрать.</p>
			<form class="form" onsubmit={send}>
				<textarea class="ym-disable-keys" bind:value={text} rows="4" maxlength="2000" required aria-label="Ваш отзыв"></textarea>
				{#if error}<p class="field-error">{error}</p>{/if}
				<div class="row">
					<button class="btn" type="submit">Отправить</button>
					<button class="btn btn-secondary" type="button" onclick={() => (shown = false)}>Не сейчас</button>
				</div>
			</form>
		{/if}
	</div>
{/if}
