namespace $ {

	/** Компания из CSV кейса: признаки, контрагенты, группа и связи считает код, LLM — только формулировки. */
	export class $bog_agentalfa_panel_company_import extends $bog_agentalfa_panel_doc {

		api() {
			return null as any as $bog_agentalfa_panel_api
		}

		@ $mol_mem
		query( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		min_revenue( next?: number ) {
			return next ?? 15
		}

		@ $mol_mem
		use_llm( next?: boolean ) {
			return next ?? false
		}

		@ $mol_mem
		busy( next?: string | null ) {
			return next ?? null
		}

		@ $mol_mem
		error( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		dataset_rows() {
			const path = `/dataset/companies?min_revenue_bln=${ this.min_revenue() }&q=${ encodeURIComponent( this.query() ) }&limit=50`
			try {
				return { items: this.api().json< any[] >( path ), error: '' }
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				return { items: [] as any[], error: error.message as string }
			}
		}

		import( id: string ) {
			this.busy( id )
			this.error( '' )
			try {
				const res = this.api().post< { id: string } >( '/companies/import', { company_id: id, llm: this.use_llm() } )
				this.api().reload( '/companies' )
				this.$.$mol_state_arg.go( { form: null, company: res.id } )
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.error( error.message )
			} finally {
				this.busy( null )
			}
		}

		override blocks(): $bog_agentalfa_panel_doc_block[] {
			const { items, error } = this.dataset_rows()
			const llm = this.api().meta().llm_configured
			return [ { kind: 'section', title: 'Компания из данных кейса', blocks: [
				{ kind: 'p', style: 'muted', items: [ 'Профиль собирается из df_Uid_data_hack.csv, графа платежей и связей через физлиц (≈3–5 с).' ] },
				{ kind: 'p', items: [
					{ kind: 'string', value: this.query(), set: next => this.query( next ), hint: 'поиск: id, ОКВЭД, регион' },
					{ kind: 'text', text: 'выручка от, млрд ₽', style: 'small' },
					{ kind: 'number', value: this.min_revenue(), set: next => this.min_revenue( next ) },
					... llm ? [ { kind: 'check', text: 'описание формулирует LLM', checked: this.use_llm(), set: ( next: boolean ) => this.use_llm( next ) } as $bog_agentalfa_panel_doc_inline ] : [],
				] },
				... error || this.error() ? [ { kind: 'alert', text: this.error() || error } as $bog_agentalfa_panel_doc_block ] : [],
				{ kind: 'table', rows: items.map( r => ( { cells: [
					[ { kind: 'text', text: r.id, style: 'mono' } ],
					[ { kind: 'text', text: `${ r.okved } ${ r.okved_name }` }, { kind: 'text', text: `${ r.region } · ${ r.client_type }`, style: 'muted' } ],
					[ { kind: 'text', text: `${ r.revenue_bln_rub } млрд ₽` } ],
					[ r.imported
						? { kind: 'link', text: 'открыть', arg: { form: null, company: r.id } }
						: { kind: 'button', text: this.busy() === r.id ? 'собираю…' : 'добавить', enabled: !this.busy(), click: () => this.import( r.id ) } ],
				] } ) ) },
			] } ]
		}

	}

}
