namespace $ {

	/** Элемент строки документа: текст, тег, ссылка, шкала, уровни, кнопка, поле ввода, показатель. */
	export type $bog_agentalfa_panel_doc_inline =
		| string
		| { kind: 'text', text: string, style?: 'muted' | 'mono' | 'b' | 'small' | 'ok' | 'warn' | 'bad' }
		| { kind: 'tag', text: string, tone?: string, hint?: string }
		| { kind: 'link', text: string, arg?: Record< string, string | null >, uri?: string }
		| { kind: 'bar', value: number, max?: number, tone?: string, marks?: number[], label?: string, width?: number }
		| { kind: 'levels', level: number, max?: number }
		| { kind: 'button', text: string, click: () => void, enabled?: boolean, major?: boolean }
		| { kind: 'string', value: string, set: ( next: string ) => void, hint?: string }
		| { kind: 'number', value: number, set: ( next: number ) => void, hint?: string }
		| { kind: 'textarea', value: string, set: ( next: string ) => void }
		| { kind: 'select', value: string, options: Record< string, string >, set: ( next: string ) => void }
		| { kind: 'check', text: string, checked: boolean, set: ( next: boolean ) => void }
		| { kind: 'stat', text: string, value: string, hint?: string }
		| { kind: 'spin' }

	/** Блок документа: заголовок, строка, код, таблица (со строками-раскрывашками), секция, спойлер, JSON. */
	export type $bog_agentalfa_panel_doc_block =
		| { kind: 'h', text: string }
		| { kind: 'p', items: $bog_agentalfa_panel_doc_inline[], style?: 'muted' | 'stats' | 'quote' | 'claim' | 'between' }
		| { kind: 'pre', text: string }
		| { kind: 'alert', text: string }
		| { kind: 'table', head?: string[], rows: $bog_agentalfa_panel_doc_row[] }
		| { kind: 'section', title: string, tools?: $bog_agentalfa_panel_doc_inline[], blocks: $bog_agentalfa_panel_doc_block[] }
		| { kind: 'expander', title: string, blocks: $bog_agentalfa_panel_doc_block[] }
		| { kind: 'json', title: string, value: unknown }
		| { kind: 'view', view: $mol_view }

	export type $bog_agentalfa_panel_doc_row = {
		cells: $bog_agentalfa_panel_doc_inline[][]
		click?: () => void
		open?: boolean
		dim?: boolean
		detail?: $bog_agentalfa_panel_doc_block[]
	}

	export function $bog_agentalfa_panel_doc_json( value: unknown ) {
		return JSON.stringify( value, null, 2 )
	}

}
