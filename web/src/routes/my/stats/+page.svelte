<script lang="ts">
	let { data } = $props();
	const stats = $derived(data.stats);

	const PERIODS = [
		['week', 'неделя'],
		['month', 'месяц'],
		['year', 'год']
	];
	const METRICS = [
		['views', 'Просмотры'],
		['followers', 'Новые подписчики'],
		['likes', 'Лайки'],
		['comments', 'Комментарии']
	] as const;
	type Metric = (typeof METRICS)[number][0];

	let shown = $state<Metric>('views');
	// A month has too many days to sign each: every fifth and the last. A year shows months
	// without the year, which the full label in the hint keeps.
	const signed = (i: number) => stats.buckets.length <= 13 || i % 5 === 0 || i === stats.buckets.length - 1;
	const short = (label: string) => (stats.period === 'year' ? label.split(' ')[0] : label);
	const top = $derived(Math.max(1, ...stats.buckets.map((b) => b[shown])));
</script>

<svelte:head><title>Статистика — Давай покуфаем</title></svelte:head>

<main class="container stats">
	<div class="feed-head">
		<h1>Статистика</h1>
		<nav class="feed-sorts" aria-label="Период">
			{#each PERIODS as [value, label] (value)}
				<a href="?period={value}" aria-current={stats.period === value ? 'page' : undefined}>{label}</a>
			{/each}
		</nav>
	</div>
	<p class="muted">Видна только вам. Считаются действия других людей с вашими рецептами, постами и комментариями.</p>

	<div class="stats-totals">
		{#each METRICS as [key, label] (key)}
			<button type="button" class={['card', 'stats-total', shown === key && 'active']} aria-pressed={shown === key} onclick={() => (shown = key)}>
				<span class="muted">{label}</span>
				<strong>{stats.totals[key]}</strong>
			</button>
		{/each}
	</div>

	<section class="card">
		<h2>{METRICS.find(([key]) => key === shown)?.[1]} по {stats.period === 'year' ? 'месяцам' : 'дням'}</h2>
		<ol class="stats-bars" aria-label="По {stats.period === 'year' ? 'месяцам' : 'дням'}">
			{#each stats.buckets as bucket, i (i)}
				<li title="{bucket.label}: {bucket[shown]}">
					<span class="stats-bar" style="height: {(bucket[shown] / top) * 100}%"></span>
					<span class="stats-value">{bucket[shown] || ''}</span>
					<span class="stats-label">{signed(i) ? short(bucket.label) : '\u00a0'}</span>
				</li>
			{/each}
		</ol>
	</section>
</main>
