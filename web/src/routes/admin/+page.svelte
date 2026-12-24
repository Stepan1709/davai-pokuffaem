<script lang="ts">
	const groups: [string, [string, string][]][] = [
		['Содержимое', [['/admin/moderation', 'Очередь модерации'], ['/admin/content', 'Наполнение: загрузка рецептов и отчёт'], ['/admin/collections', 'Подборки'], ['/admin/challenges', 'Челленджи'], ['/admin/drafts', 'Черновик карточки от ИИ']]],
		['Справочники', [['/admin/ingredients', 'Продукты'], ['/admin/ingredients?pending=1', 'Продукты на проверку'], ['/admin/dictionaries', 'Кухни и типы блюд']]],
		['Сайт', [['/admin/settings', 'Настройки сайта'], ['/admin/users', 'Роли'], ['/admin/feedback', 'Обратная связь'], ['/admin/audit', 'Журнал изменений']]]
	];
</script>

<svelte:head><title>Админка — Давай покуфаем</title></svelte:head>

<main class="container">
	<div class="page-head"><h1>Админка</h1></div>
	<div class="grid">
		{#each groups as [title, links] (title)}
			<div class="card">
				<h2>{title}</h2>
				<ul class="menu-links">
					{#each links as [href, label] (href)}<li><a href={href}>{label}</a></li>{/each}
				</ul>
			</div>
		{/each}
	</div>
</main>
