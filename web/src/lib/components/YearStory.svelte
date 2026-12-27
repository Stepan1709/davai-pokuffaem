<script lang="ts">
	/**
	 * The story of a year, screen by screen. They stand in a row that is scrolled sideways, so a
	 * finger turns them, and without scripts too; with them there are buttons and arrow keys.
	 */
	import { onMount, type Snippet } from 'svelte';
	import Still from '#lib/art/Still.svelte';
	import type { Slide } from '#lib/year.js';

	let { slides, last }: { slides: Slide[]; /** The screen that ends the story. */ last: Snippet } = $props();
	const count = $derived(slides.length + 1);
	let row: HTMLElement;
	let at = $state(0);
	let live = $state(false);
	onMount(() => (live = true));

	function turn(to: number) {
		const next = Math.max(0, Math.min(count - 1, to));
		const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
		row.scrollTo({ left: next * row.clientWidth, behavior: calm ? 'auto' : 'smooth' });
	}

	function key(event: KeyboardEvent) {
		if ((event.target as Element).closest?.('input, textarea, select, [contenteditable]')) return;
		if (event.key === 'ArrowRight') turn(at + 1);
		else if (event.key === 'ArrowLeft') turn(at - 1);
		else return;
		event.preventDefault();
	}
</script>

<svelte:window onkeydown={key} />

<section class="year-story" aria-label="Итоги года">
	{#if live}
		<div class="year-steps">
			{#each { length: count }, i}
				<button type="button" class={{ done: i <= at }} aria-label="Экран {i + 1} из {count}" aria-current={i === at ? 'step' : undefined} onclick={() => turn(i)}></button>
			{/each}
		</div>
	{/if}
	<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
	<div class="year-row" bind:this={row} tabindex="0" role="group" aria-label="Экраны" onscroll={() => (at = Math.round(row.scrollLeft / row.clientWidth))}>
		{#each slides as slide, i (slide.id)}
			<article class="year-slide tone-{i % 5}">
				<p class="year-label">{slide.label}</p>
				<h2 class={{ long: slide.big.length > 16 }}>{slide.big}</h2>
				{#if slide.text}<p class="year-text">{slide.text}</p>{/if}
				{#if slide.items?.length}
					<ul>
						{#each slide.items as item (item.text)}
							<li>{#if item.href}<a href={item.href}>{item.text}</a>{:else}<span>{item.text}</span>{/if}{#if item.value}<strong>{item.value}</strong>{/if}</li>
						{/each}
					</ul>
				{/if}
				{#if slide.photos?.length}
					<div class="year-photos">
						{#each slide.photos as one (one.photo)}<a href={one.href}><img src={one.photo} alt={one.title} loading="lazy" /></a>{/each}
					</div>
				{/if}
				{#if slide.note}<p class="year-note">{slide.note}</p>{/if}
				{#if slide.link}<p><a href={slide.link.href}>{slide.link.text}</a></p>{/if}
				<div class="year-art" aria-hidden="true"><Still variant="corner" /></div>
			</article>
		{/each}
		<article class="year-slide tone-{slides.length % 5}">{@render last()}</article>
	</div>
	{#if live}
		<div class="year-turn">
			<button class="btn btn-secondary" type="button" disabled={at === 0} onclick={() => turn(at - 1)}>Назад</button>
			<span class="muted">{at + 1} из {count}</span>
			<button class="btn" type="button" disabled={at === count - 1} onclick={() => turn(at + 1)}>Дальше</button>
		</div>
	{/if}
</section>
