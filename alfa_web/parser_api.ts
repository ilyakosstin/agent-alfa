namespace $ {

	export class $bog_agentalfa_alfa_web_parser_api extends $mol_object {

		agent_base() {
			return ''
		}

		parser_up() {
			return false
		}

		base() {
			const arg = this.$.$mol_state_arg.value( 'parser' )
			return ( arg || this.agent_base() + '/parser' ).replace( /\/+$/, '' )
		}

		mode( next?: 'mock' | 'live' ) {
			const value = this.$.$mol_state_arg.value( 'pdata', next === undefined ? undefined : next )
			if( value === 'mock' ) return 'mock'
			if( value === 'live' ) return 'live'
			return this.parser_up() ? 'live' : 'mock'
		}

		@ $mol_mem
		now() {
			return Date.now()
		}

		@ $mol_mem
		mock_db() {
			return $bog_agentalfa_alfa_web_parser_mock_db( this.now() )
		}

		@ $mol_mem_key
		json< Result >( path: string ): Result {
			if( this.mode() === 'mock' ) return $bog_agentalfa_alfa_web_parser_mock_fetch( this.mock_db(), path ) as Result
			return this.$.$mol_fetch.json( this.base() + path ) as Result
		}

		stats( days = 7 ) {
			return this.json< $bog_agentalfa_alfa_web_parser_stats >( '/api/stats' + $bog_agentalfa_alfa_web_parser_query( { days } ) )
		}

		sources() {
			return this.json< $bog_agentalfa_alfa_web_parser_source[] >( '/api/sources' )
		}

		articles( filter: $bog_agentalfa_alfa_web_parser_filter ) {
			return this.json< $bog_agentalfa_alfa_web_parser_articles_page >( '/api/articles' + $bog_agentalfa_alfa_web_parser_query( filter ) )
		}

		article( id: number ) {
			return this.json< $bog_agentalfa_alfa_web_parser_article_full >( `/api/articles/${ id }` )
		}

		llm_usage( days = 7 ) {
			return this.json< $bog_agentalfa_alfa_web_parser_llm_usage >( '/api/llm-usage' + $bog_agentalfa_alfa_web_parser_query( { days } ) )
		}

		taxonomy() {
			return this.json< $bog_agentalfa_alfa_web_parser_taxonomy >( '/api/taxonomy' )
		}

		@ $mol_mem_key
		raw_uri( id: number ) {
			if( this.mode() === 'live' ) return `${ this.base() }/api/articles/${ id }/raw`
			const html = $bog_agentalfa_alfa_web_parser_mock_raw( this.mock_db(), id )
			return html ? URL.createObjectURL( new Blob( [ html ], { type: 'text/html;charset=utf-8' } ) ) : ''
		}

		@ $mol_mem_key
		axis( name: string ) {
			const axis = this.taxonomy()[ name ]
			if( !axis || typeof axis !== 'object' ) return {} as Record< string, string >
			const dict = {} as Record< string, string >
			for( const value of axis.values ?? [] ) {
				if( typeof value === 'string' ) dict[ value ] = value
				else dict[ value.code ] = value.description ?? value.code
			}
			return dict
		}

		label( axis: string, code: string ) {
			return $bog_agentalfa_alfa_web_parser_taxonomy_label( this.axis( axis )[ code ] ) || code
		}

	}

}
