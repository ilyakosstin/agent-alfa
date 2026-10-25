namespace $.$$ {

	export class $bog_agentalfa_alfa_web_parser_sources extends $.$bog_agentalfa_alfa_web_parser_sources {

		@ $mol_mem
		list() {
			return this.api().sources()
		}

		source( id: string ) {
			return this.list().find( source => source.id === id )!
		}

		@ $mol_mem
		override rows() {
			return [ this.Head(), ... this.list().map( source => this.Row( source.id ) ) ]
		}

		override summary() {
			const stale = this.list().filter( source => source.stale ).length
			return `${ this.list().length } источников, без успеха: ${ stale }`
		}

		override row_stale( id: string ) {
			return this.source( id ).stale
		}

		override row_homepage( id: string ) {
			return this.source( id ).homepage
		}

		override row_description( id: string ) {
			return this.source( id ).description
		}

		override row_name( id: string ) {
			return this.source( id ).name
		}

		override row_type( id: string ) {
			return this.source( id ).type
		}

		override row_method( id: string ) {
			return this.source( id ).discovery_method ?? '—'
		}

		override row_ok( id: string ) {
			return $bog_agentalfa_alfa_web_parser_format_ago( this.source( id ).last_ok_at, this.api().now() )
		}

		override row_ok_exact( id: string ) {
			return $bog_agentalfa_alfa_web_parser_format_datetime( this.source( id ).last_ok_at )
		}

		override row_error( id: string ) {
			return this.source( id ).last_error ?? ''
		}

		override row_count( id: string ) {
			return $bog_agentalfa_alfa_web_parser_format_int( this.source( id ).articles_24h )
		}

	}

}
