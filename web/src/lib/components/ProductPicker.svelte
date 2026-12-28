<script lang="ts">
	import { joined } from '#lib/products.js';

	/** A field that hints products by their first letters; the chosen ones become chips. */
	let {
		label,
		name,
		items,
		onpick,
		onremove
	}: {
		label: string;
		name: string;
		items: string[];
		onpick: (product: string) => void;
		onremove: (product: string) => void;
	} = $props();

	const id = $derived(`f-${name}`);
	let typed = $state('');
	let hints = $state<string[]>([]);
	let active = $state(-1);
	// What the shown hints answer: no message about an empty result before the answer comes.
	let heard = $state('');
	let timer: ReturnType<typeof setTimeout> | undefined;
	let asked: AbortController | undefined;

	const chosen = (product: string) => items.some((item) => item.toLowerCase() === product.toLowerCase());
	const shown = $derived(hints.filter((hint) => !chosen(hint)));

	function ask() {
		clearTimeout(timer);
		asked?.abort();
		const q = typed.trim();
		if (!q) {
			hints = [];
			return;
		}
		timer = setTimeout(async () => {
			asked = new AbortController();
			const answer = await fetch('/catalog/suggest?q=' + encodeURIComponent(q), { signal: asked.signal }).catch(() => null);
			if (answer?.ok && typed.trim() === q) {
				hints = await answer.json();
				heard = q;
				active = -1;
			}
		}, 120);
	}

	function pick(product: string) {
		onpick(product);
		typed = '';
		hints = [];
		active = -1;
	}

	function keys(event: KeyboardEvent) {
		if (event.key === 'ArrowDown' && shown.length) {
			event.preventDefault();
			active = (active + 1) % shown.length;
		} else if (event.key === 'ArrowUp' && shown.length) {
			event.preventDefault();
			active = (active - 1 + shown.length) % shown.length;
		} else if (event.key === 'Enter' && typed.trim()) {
			// Enter chooses a hint instead of sending the whole form.
			event.preventDefault();
			if (shown.length) pick(shown[Math.max(active, 0)]);
		} else if (event.key === 'Escape') {
			hints = [];
		} else if (event.key === 'Backspace' && !typed && items.length) {
			onremove(items[items.length - 1]);
		}
	}
</script>

<div class="field picker">
	<label for={id}>{label}</label>
	<div class="picker-box">
		{#each items as item (item)}
			<span class="product-chip ym-hide-content">{item}<button type="button" aria-label="Убрать {item}" onclick={() => onremove(item)}>×</button></span>
		{/each}
		<input class="ym-disable-keys"
			{id}
			type="text"
			role="combobox"
			autocomplete="off"
			maxlength={100}
			placeholder={items.length ? '' : 'начните вводить название'}
			aria-expanded={shown.length > 0}
			aria-controls="{id}-list"
			aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined}
			bind:value={typed}
			oninput={ask}
			onkeydown={keys}
			onblur={() => setTimeout(() => (hints = []), 150)}
		/>
	</div>
	{#if shown.length}
		<ul class="picker-list" id="{id}-list" role="listbox">
			{#each shown as hint, i (hint)}
				<li id="{id}-{i}" role="option" aria-selected={i === active} class={{ active: i === active }}>
					<button type="button" tabindex="-1" onmousedown={(event) => event.preventDefault()} onclick={() => pick(hint)}>{hint}</button>
				</li>
			{/each}
		</ul>
	{:else if typed.trim() && heard === typed.trim() && !hints.length}
		<p class="muted picker-none">В справочнике нет продукта, который начинается так.</p>
	{/if}
	<input type="hidden" {name} value={joined(items)} />
</div>
