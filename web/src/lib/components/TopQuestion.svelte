<script lang="ts">
	/** Up to three questions «better or worse than that one», and the place the dish has got. */
	import { onMount } from 'svelte';
	import { askTop, placeWords, type Answers } from '#lib/top.js';
	import type { TopStep } from '#lib/types.js';

	let { slug, placed }: { slug: string; /** Called when the dish has its place. */ placed?: () => void } = $props();
	let answers: Answers = { better: [], worse: [] };
	let step: TopStep | null = $state(null);
	let busy = $state(true);
	let failed = $state(false);

	async function ask(next: Answers, skip = false) {
		busy = true;
		failed = false;
		try {
			step = await askTop(slug, next, skip);
			answers = next;
			if (step.place) placed?.();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
	onMount(() => void ask(answers));

	function say(better: boolean) {
		const other = step?.slug;
		if (busy || !other) return;
		void ask(better ? { ...answers, better: [...answers.better, other] } : { ...answers, worse: [...answers.worse, other] });
	}
</script>

<div class="ym-hide-content top-question" aria-live="polite">
	{#if step?.slug}
		<p>Это блюдо лучше или хуже, чем <strong>«{step.title}»</strong>?</p>
		<div class="opinion">
			<button type="button" class="opinion-btn" disabled={busy} onclick={() => say(true)}>Лучше</button>
			<button type="button" class="opinion-btn" disabled={busy} onclick={() => say(false)}>Хуже</button>
			<button type="button" class="link-btn muted" disabled={busy} onclick={() => ask(answers, true)}>Не могу выбрать</button>
		</div>
	{:else if step?.place}
		<p>{placeWords(step)}. <a href="/my/top">Мой топ</a></p>
	{/if}
	{#if failed}<p class="muted">Не получилось, попробуйте ещё раз. <button type="button" class="link-btn" onclick={() => ask(answers)}>Повторить</button></p>{/if}
</div>
