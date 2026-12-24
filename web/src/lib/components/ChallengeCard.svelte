<script lang="ts">
	/** A challenge in a list: its badge, until when, and how far the reader or everyone is. */
	import { dayName, dishes, plural } from '#lib/format.js';
	import type { Challenge } from '#lib/types.js';
	import Medal from './Medal.svelte';
	import Progress from './Progress.svelte';

	let { challenge: c }: { challenge: Challenge } = $props();
</script>

<a class="card challenge" href="/challenges/{c.id}">
	<Medal badge={c.badge} won={c.done} size={56} />
	<span class="challenge-words">
		<strong>{c.title}</strong>
		<span class="muted">
			{c.shared ? 'Вместе' : 'Цель'}: {dishes(c.target)} ·
			{#if c.days_left === 1}последний день{:else if c.days_left}ещё {plural(c.days_left, 'день', 'дня', 'дней')}{:else}{dayName(c.starts)} – {dayName(c.ends)}{/if}
		</span>
		{#if c.days_left}<Progress value={c.shared ? c.total : c.mine} target={c.target} label={c.shared ? 'Приготовили вместе' : 'Вы приготовили'} />{/if}
		{#if c.done}<span class="challenge-done">Значок ваш!</span>{/if}
	</span>
</a>
