<script lang="ts">
	/**
	 * Under «Я приготовил»: how many times, when it can be told again, a way to take it back, and
	 * whether it was liked: a cooked dish is not always a liked one.
	 */
	import { invalidateAll } from '$app/navigation';
	import { tellCooked, tellOpinion } from '#lib/cooked.js';
	import { soon, times } from '#lib/format.js';
	import type { Cooked, Opinion } from '#lib/types.js';
	import TopQuestion from './TopQuestion.svelte';

	let { slug, cooked }: { slug: string; cooked?: Cooked } = $props();
	let busy = $state(false);
	let failed = $state(false);

	async function undo() {
		if (busy) return;
		busy = true;
		failed = false;
		try {
			await tellCooked(slug, false);
			await invalidateAll();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}

	const ANSWERS: [Opinion, string][] = [['yes', 'Да'], ['ok', 'Нормально'], ['no', 'Нет']];
	/** On its way to the server: shown at once, put back if the server says no. */
	let saying = $state<Opinion | '' | null>(null);
	let unsaid = $state(false);
	/** The questions of the top are open; the number starts them anew. */
	let comparing = $state(0);
	const opinion = $derived(saying === null ? (cooked?.opinion ?? '') : saying);
	async function say(value: Opinion) {
		if (saying !== null) return;
		saying = opinion === value ? '' : value;
		unsaid = false;
		comparing = 0;
		try {
			await tellOpinion(slug, saying);
			await invalidateAll();
			if (saying === 'yes' || saying === 'ok') comparing = Date.now();
		} catch {
			unsaid = true;
		} finally {
			saying = null;
		}
	}
</script>

<div class="muted cooked-note" role="status">
	{#if cooked?.times}
		{#key cooked.times}<span class="cooked-count">Вы готовили это блюдо {times(cooked.times)}.</span>{/key}
		{#if cooked.recent && cooked.until}Снова можно отметить {soon(cooked.until)}.{/if}
		{#if cooked.undo}<button type="button" class="link-btn" onclick={undo} disabled={busy}>Отменить</button>{/if}
		{#if failed}Не получилось отменить, попробуйте ещё раз.{/if}
	{/if}
</div>
{#if cooked?.times}
	<div class="ym-hide-content opinion" role="group" aria-label="Понравилось?">
		<span>Понравилось?</span>
		{#each ANSWERS as [value, label] (value)}
			<button type="button" class="opinion-btn" aria-pressed={opinion === value} onclick={() => say(value)}>{label}</button>
		{/each}
		<span class="muted opinion-who">{unsaid ? 'Не получилось сохранить, попробуйте ещё раз.' : cooked.shown && opinion === 'yes' ? 'Вы показываете свой топ: это блюдо увидят в нём.' : 'Ответ видите только вы.'}</span>
	</div>
	{#if comparing}
		{#key comparing}<TopQuestion {slug} />{/key}
	{:else if opinion === 'yes' || opinion === 'ok'}
		<p class="ym-hide-content top-again"><button type="button" class="link-btn" onclick={() => (comparing = Date.now())}>{cooked.placed ? 'Сравнить заново' : 'Сравнить с другими блюдами'}</button>{#if cooked.placed} · <a href="/my/top">Мой топ</a>{/if}</p>
	{/if}
{/if}
