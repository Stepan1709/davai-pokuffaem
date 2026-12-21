<script lang="ts">
	/** A labelled form control with its error under it. */
	let {
		label,
		name,
		type = 'text',
		value = '',
		error = '',
		hint = '',
		required = false,
		autocomplete,
		rows = 4,
		options,
		as = 'input',
		maxlength,
		placeholder,
		inputmode
	}: {
		label: string;
		name: string;
		type?: string;
		value?: string | number | null;
		error?: string;
		hint?: string;
		required?: boolean;
		autocomplete?: AutoFill;
		rows?: number;
		options?: [string, string][];
		as?: 'input' | 'textarea' | 'select';
		maxlength?: number;
		placeholder?: string;
		inputmode?: 'numeric' | 'decimal' | 'text' | 'email' | 'search';
	} = $props();
	const id = $derived(`f-${name}`);
</script>

<div class="field">
	<label for={id}>{label}</label>
	{#if as === 'textarea'}
		<textarea {id} {name} {rows} {required} {maxlength} {placeholder}>{value ?? ''}</textarea>
	{:else if as === 'select'}
		<select {id} {name} {required}>
			{#each options ?? [] as [optionValue, optionLabel] (optionValue)}
				<option value={optionValue} selected={optionValue === String(value ?? '')}>{optionLabel}</option>
			{/each}
		</select>
	{:else}
		<input {id} {name} {type} value={value ?? ''} {required} {autocomplete} {maxlength} {placeholder} {inputmode} />
	{/if}
	{#if hint}<small class="muted">{hint}</small>{/if}
	{#if error}<p class="field-error" role="alert">{error}</p>{/if}
</div>
