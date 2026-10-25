namespace $.$$ {

	export class $bog_agentalfa_alfa_web_companies extends $.$bog_agentalfa_alfa_web_companies {

		override reseed() {
			$mol_wire_async( this ).reseed_run()
		}

		reseed_run() {
			this.api().post( '/companies/seed', { overwrite: true } )
			this.api().reload( '/companies' )
		}


		form_open() {
			return this.$.$mol_state_arg.value( 'form' ) === 'company'
		}

		import_open() {
			return this.$.$mol_state_arg.value( 'form' ) === 'import'
		}

		override import_arg() {
			return { form: this.import_open() ? null : 'import' }
		}

		override import_title() {
			return this.import_open() ? 'Закрыть' : 'Из данных кейса'
		}

		override add_arg() {
			return { form: this.form_open() ? null : 'company' }
		}

		override add_title() {
			return this.form_open() ? 'Закрыть форму' : '+ Добавить компанию'
		}

		override company_id() {
			return this.$.$mol_state_arg.value( 'company' ) ?? ''
		}

		override pages() {
			return [
				this.List(),
				... this.company_id() ? [ this.Company() ] : [],
			]
		}

		override list_body() {
			return [
				... this.import_open() ? [ this.Import() ] : [],
				... this.form_open() ? [ this.Form() ] : [],
				this.Cards(),
			]
		}

		@ $mol_mem
		override cards() {
			return this.api().companies().map( company => this.Card( company.id ) )
		}

		row( id: string ) {
			return this.api().companies().find( company => company.id === id )!
		}

		override card_arg( id: string ) {
			return { company: id }
		}

		override card_title( id: string ) {
			return this.row( id ).name
		}

		override card_meta( id: string ) {
			const row = this.row( id )
			return `${ row.id } · ${ row.okved }`
		}

		override card_tags( id: string ) {
			const row = this.row( id )
			const client = row.client_type === 'CLIENT'
			return [
				this.Tag( [ id, row.size, '' ] ),
				this.Tag( [ id, client ? 'клиент' : 'потенциальный', client ? 'co' : '' ] ),
				this.Tag( [ id, `${ ( row.revenue_mln_rub / 1000 ).toFixed( 1 ) } млрд ₽`, '' ] ),
			]
		}

		override card_products( id: string ) {
			return this.row( id ).products.map( product => this.Tag( [ id, product, 'bank' ] ) )
		}

		override tag_text( key: [ string, string, string ] ) {
			return key[ 1 ]
		}

		override tag_tone( key: [ string, string, string ] ) {
			return key[ 2 ]
		}

	}

}
