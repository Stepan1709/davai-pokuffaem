<script lang="ts">
	/** One fruit or vegetable, drawn in a 100 x 100 box; to be placed inside an <svg>. */
	export type Kind =
		| 'pear' | 'apple' | 'peach' | 'banana' | 'lemon' | 'carrot' | 'corn' | 'pod' | 'cauliflower'
		| 'blueberries' | 'eggplant' | 'pomegranate' | 'plum' | 'grapes' | 'beet' | 'cherries';

	let {
		kind,
		x = 0,
		y = 0,
		size = 100,
		rotate = 0
	}: { kind: Kind; x?: number; y?: number; size?: number; rotate?: number } = $props();
</script>

<g transform="translate({x} {y}) scale({size / 100}) rotate({rotate} 50 50)">
	{#if kind === 'pear'}
		<path d="M50 12C57 12 59 20 59 27C59 38 76 46 76 65C76 83 64 93 50 93C36 93 24 83 24 65C24 46 41 38 41 27C41 20 43 12 50 12Z" fill="url(#g-pear)" />
		<path d="M50 12C50 7 52 4 56 2" stroke="#7b5632" stroke-width="3.2" fill="none" stroke-linecap="round" />
		<path d="M54 9C62 0 75 4 77 9C69 15 58 14 54 9Z" fill="url(#g-leaf)" />
		<ellipse cx="38" cy="64" rx="4.5" ry="13" fill="#fff" opacity=".3" transform="rotate(8 38 64)" />
		<circle cx="58" cy="82" r="1.1" fill="#8a9a35" opacity=".5" /><circle cx="46" cy="86" r="1" fill="#8a9a35" opacity=".5" /><circle cx="64" cy="70" r="1" fill="#8a9a35" opacity=".5" />
	{:else if kind === 'apple'}
		<path d="M50 27C61 17 83 21 85 45C87 69 72 91 58 91C54 91 52 89 50 89C48 89 46 91 42 91C28 91 13 69 15 45C17 21 39 17 50 27Z" fill="url(#g-apple)" />
		<path d="M50 27C50 19 52 13 57 8" stroke="#7b5632" stroke-width="3.2" fill="none" stroke-linecap="round" />
		<path d="M55 15C63 6 76 9 78 13C71 19 61 19 55 15Z" fill="url(#g-leaf)" />
		<ellipse cx="30" cy="48" rx="5" ry="12" fill="#fff" opacity=".32" transform="rotate(14 30 48)" />
		<path d="M64 62C68 68 66 78 60 84" stroke="#85a846" stroke-width="2" fill="none" opacity=".4" stroke-linecap="round" />
	{:else if kind === 'peach'}
		<path d="M50 23C70 12 91 31 87 55C83 79 65 93 50 93C35 93 17 79 13 55C9 31 30 12 50 23Z" fill="url(#g-peach)" />
		<path d="M50 24C43 42 44 68 53 91" stroke="#e48a68" stroke-width="2.4" fill="none" opacity=".55" stroke-linecap="round" />
		<path d="M50 23C50 17 52 12 55 9" stroke="#7b5632" stroke-width="3" fill="none" stroke-linecap="round" />
		<path d="M54 14C62 4 75 8 77 12C70 19 59 19 54 14Z" fill="url(#g-leaf)" />
		<ellipse cx="29" cy="46" rx="5" ry="12" fill="#fff" opacity=".36" transform="rotate(16 29 46)" />
		<ellipse cx="72" cy="66" rx="9" ry="14" fill="#f27f7c" opacity=".22" />
	{:else if kind === 'banana'}
		<path d="M10 62C16 86 52 96 82 62C92 51 92 38 88 28C86 24 81 25 81 30C80 40 76 48 68 55C52 68 30 70 18 56C14 51 9 56 10 62Z" fill="url(#g-banana)" />
		<path d="M86 28C87 22 88 19 86 16" stroke="#7b5632" stroke-width="4.5" fill="none" stroke-linecap="round" />
		<path d="M12 60C10 62 10 66 12 66" stroke="#6b4a2b" stroke-width="3.4" fill="none" stroke-linecap="round" />
		<path d="M22 62C40 76 62 66 76 48" stroke="#e0b030" stroke-width="2" fill="none" opacity=".6" stroke-linecap="round" />
		<path d="M20 66C38 84 66 78 82 52" stroke="#fff" stroke-width="2.6" fill="none" opacity=".35" stroke-linecap="round" />
	{:else if kind === 'lemon'}
		<path d="M8 52C8 33 28 22 50 22C72 22 92 33 92 52C92 71 72 82 50 82C28 82 8 71 8 52Z" fill="url(#g-lemon)" />
		<path d="M5 50C5 46 9 44 12 46L14 54C10 56 5 54 5 50Z" fill="#eacb42" /><path d="M95 50C95 46 91 44 88 46L86 54C90 56 95 54 95 50Z" fill="#eacb42" />
		<path d="M54 24C60 12 74 10 80 14C76 22 64 26 54 24Z" fill="url(#g-leaf)" />
		<ellipse cx="34" cy="40" rx="12" ry="5" fill="#fff" opacity=".4" transform="rotate(-14 34 40)" />
	{:else if kind === 'carrot'}
		<path d="M30 28C42 20 62 28 74 44L92 86C93 89 90 92 87 91L45 74C30 66 20 52 22 38C23 33 26 30 30 28Z" fill="url(#g-carrot)" />
		<path d="M38 40L50 46M48 54L60 58M58 66L68 70" stroke="#d57728" stroke-width="2.4" stroke-linecap="round" opacity=".6" />
		<path d="M28 28C20 16 14 12 8 14C10 22 18 28 28 28Z" fill="url(#g-leaf)" /><path d="M32 24C32 12 36 4 42 2C44 10 40 20 34 25Z" fill="url(#g-leaf)" /><path d="M38 28C46 18 54 14 60 16C58 24 48 30 40 30Z" fill="url(#g-leaf)" />
	{:else if kind === 'corn'}
		<path d="M50 6C64 6 70 28 70 52C70 74 62 88 50 88C38 88 30 74 30 52C30 28 36 6 50 6Z" fill="url(#g-corn)" />
		<path d="M38 20L62 20M34 32L66 32M32 44L68 44M32 56L68 56M34 68L66 68M40 80L60 80M50 8V86M42 8V86M58 8V86" stroke="#d9ac30" stroke-width="1.6" opacity=".55" />
		<path d="M50 92C26 90 16 70 22 52C30 62 40 72 50 80Z" fill="url(#g-leaf)" /><path d="M50 92C74 90 84 70 78 52C70 62 60 72 50 80Z" fill="url(#g-leaf)" />
		<path d="M50 94L50 76" stroke="#6f9f4d" stroke-width="3" />
	{:else if kind === 'pod'}
		<path d="M10 70C18 90 70 90 90 34C92 28 88 24 84 28C70 56 40 72 18 60C12 57 8 64 10 70Z" fill="url(#g-pod)" />
		<circle cx="32" cy="66" r="7" fill="#a6cf6d" /><circle cx="50" cy="64" r="7.5" fill="#b2d77a" /><circle cx="68" cy="54" r="7" fill="#a6cf6d" />
		<path d="M86 28C90 22 92 18 90 14" stroke="#6f9f4d" stroke-width="3.4" fill="none" stroke-linecap="round" />
		<ellipse cx="40" cy="62" rx="3" ry="2" fill="#fff" opacity=".4" /><ellipse cx="58" cy="60" rx="3" ry="2" fill="#fff" opacity=".4" />
	{:else if kind === 'cauliflower'}
		<path d="M50 94C26 94 12 82 14 70C16 60 24 56 32 56L68 56C76 56 84 60 86 70C88 82 74 94 50 94Z" fill="url(#g-leaf)" />
		<circle cx="30" cy="48" r="17" fill="url(#g-cauli)" /><circle cx="50" cy="36" r="20" fill="url(#g-cauli)" /><circle cx="70" cy="48" r="17" fill="url(#g-cauli)" /><circle cx="50" cy="56" r="17" fill="url(#g-cauli)" />
		<path d="M22 44C26 40 32 40 36 44M42 30C46 26 54 26 58 30M64 44C68 40 74 40 78 44M42 56C46 52 54 52 58 56" stroke="#d8ccb0" stroke-width="2" fill="none" stroke-linecap="round" />
		<path d="M50 94C46 84 46 76 50 70M30 86C34 80 38 76 42 74M70 86C66 80 62 76 58 74" stroke="#5f8e43" stroke-width="2" fill="none" opacity=".6" stroke-linecap="round" />
	{:else if kind === 'blueberries'}
		<circle cx="34" cy="64" r="22" fill="url(#g-blueberry)" /><circle cx="68" cy="60" r="20" fill="url(#g-blueberry)" /><circle cx="50" cy="32" r="21" fill="url(#g-blueberry)" />
		<path d="M50 24L52 30L58 30L53 34L55 40L50 36L45 40L47 34L42 30L48 30Z" fill="#232a5e" opacity=".85" /><path d="M34 57L36 62L41 62L37 65L38 70L34 67L30 70L31 65L27 62L32 62Z" fill="#232a5e" opacity=".85" /><path d="M68 53L70 58L75 58L71 61L72 66L68 63L64 66L65 61L61 58L66 58Z" fill="#232a5e" opacity=".85" />
		<ellipse cx="42" cy="24" rx="6" ry="3.5" fill="#fff" opacity=".28" transform="rotate(-24 42 24)" /><ellipse cx="26" cy="56" rx="5" ry="3" fill="#fff" opacity=".25" transform="rotate(-24 26 56)" /><ellipse cx="61" cy="52" rx="5" ry="3" fill="#fff" opacity=".25" transform="rotate(-24 61 52)" />
	{:else if kind === 'eggplant'}
		<path d="M60 26C74 28 86 44 82 66C78 88 56 98 38 92C20 86 14 66 22 54C30 42 40 42 46 34C50 28 54 25 60 26Z" fill="url(#g-eggplant)" />
		<path d="M54 26C50 20 56 14 64 14L72 12C74 18 72 26 64 28Z" fill="url(#g-leaf-dark)" /><path d="M62 28C70 30 74 28 78 24C78 30 72 36 64 34Z" fill="url(#g-leaf-dark)" />
		<path d="M66 12C66 8 68 5 72 4" stroke="#4a6f5c" stroke-width="3.2" fill="none" stroke-linecap="round" />
		<ellipse cx="34" cy="68" rx="5" ry="14" fill="#fff" opacity=".22" transform="rotate(32 34 68)" />
	{:else if kind === 'pomegranate'}
		<path d="M50 20C74 14 92 34 88 58C84 82 66 94 50 94C34 94 16 82 12 58C8 34 26 14 50 20Z" fill="url(#g-pomegranate)" />
		<path d="M38 22L42 12L48 18L54 10L58 18L64 12L64 24C58 22 44 22 38 22Z" fill="#a8304f" /><path d="M42 12L44 22M54 10L54 22M64 12L62 22" stroke="#7a1d38" stroke-width="1.6" />
		<ellipse cx="30" cy="50" rx="5.5" ry="13" fill="#fff" opacity=".24" transform="rotate(16 30 50)" />
		<path d="M62 48C68 56 68 70 60 80" stroke="#7a1d38" stroke-width="2" fill="none" opacity=".35" stroke-linecap="round" />
	{:else if kind === 'plum'}
		<path d="M50 20C72 16 90 34 88 58C86 80 68 94 50 94C32 94 14 80 12 58C10 34 28 16 50 20Z" fill="url(#g-plum)" />
		<path d="M50 20C42 40 42 70 52 93" stroke="#35194c" stroke-width="2.4" fill="none" opacity=".45" stroke-linecap="round" />
		<path d="M50 20C50 14 53 10 57 8" stroke="#6b4a2b" stroke-width="3" fill="none" stroke-linecap="round" />
		<path d="M55 13C63 4 76 8 78 12C71 19 60 19 55 13Z" fill="url(#g-leaf-dark)" />
		<ellipse cx="28" cy="46" rx="5.5" ry="12" fill="#fff" opacity=".24" transform="rotate(16 28 46)" />
		<ellipse cx="68" cy="66" rx="11" ry="16" fill="#b79ad6" opacity=".18" />
	{:else if kind === 'grapes'}
		<circle cx="30" cy="38" r="14" fill="url(#g-grape)" /><circle cx="52" cy="34" r="14" fill="url(#g-grape)" /><circle cx="72" cy="40" r="14" fill="url(#g-grape)" />
		<circle cx="40" cy="58" r="14" fill="url(#g-grape)" /><circle cx="62" cy="58" r="14" fill="url(#g-grape)" /><circle cx="50" cy="78" r="14" fill="url(#g-grape)" />
		<path d="M52 22C52 14 54 8 60 4" stroke="#6b4a2b" stroke-width="3.2" fill="none" stroke-linecap="round" />
		<path d="M56 12C64 2 78 6 80 12C72 18 62 18 56 12Z" fill="url(#g-leaf-dark)" />
		<ellipse cx="25" cy="32" rx="4" ry="2.6" fill="#fff" opacity=".3" transform="rotate(-30 25 32)" /><ellipse cx="47" cy="28" rx="4" ry="2.6" fill="#fff" opacity=".3" transform="rotate(-30 47 28)" /><ellipse cx="35" cy="52" rx="4" ry="2.6" fill="#fff" opacity=".3" transform="rotate(-30 35 52)" />
	{:else if kind === 'beet'}
		<path d="M50 92C70 92 86 76 84 56C82 38 66 32 50 32C34 32 18 38 16 56C14 76 30 92 50 92Z" fill="url(#g-beet)" />
		<path d="M50 92C50 96 52 98 54 99" stroke="#8a2f5c" stroke-width="2.6" fill="none" stroke-linecap="round" />
		<path d="M50 34C44 22 40 12 34 6C46 6 54 16 52 34Z" fill="url(#g-leaf-dark)" /><path d="M52 34C58 20 66 12 74 10C72 22 62 32 52 36Z" fill="url(#g-leaf-dark)" />
		<path d="M34 6C38 16 42 26 48 34M74 10C66 18 58 28 54 36" stroke="#c0527f" stroke-width="2" fill="none" opacity=".8" />
		<path d="M26 54C32 46 42 44 50 44C60 44 70 48 76 56" stroke="#e08fb0" stroke-width="2" fill="none" opacity=".3" stroke-linecap="round" />
		<ellipse cx="28" cy="62" rx="4.5" ry="11" fill="#fff" opacity=".2" transform="rotate(14 28 62)" />
	{:else if kind === 'cherries'}
		<path d="M32 70C40 44 52 22 66 8M72 66C70 44 66 24 66 8" stroke="#5f7a45" stroke-width="3" fill="none" stroke-linecap="round" />
		<path d="M66 8C74 2 86 6 88 12C80 18 70 16 66 8Z" fill="url(#g-leaf-dark)" />
		<circle cx="32" cy="76" r="19" fill="url(#g-cherry)" /><circle cx="72" cy="72" r="19" fill="url(#g-cherry)" />
		<ellipse cx="25" cy="68" rx="4.5" ry="7" fill="#fff" opacity=".28" transform="rotate(24 25 68)" /><ellipse cx="65" cy="64" rx="4.5" ry="7" fill="#fff" opacity=".28" transform="rotate(24 65 64)" />
	{/if}
</g>
