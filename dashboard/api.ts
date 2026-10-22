namespace $ {

	export class $bog_agentalfa_dashboard_api extends $mol_object {

		static base_default = 'http://localhost:8000'

		base() {
			return ( this.$.$mol_state_arg.value( 'api' ) || $bog_agentalfa_dashboard_api.base_default ).replace( /\/+$/, '' )
		}

		mode( next?: 'mock' | 'live' ) {
			const value = this.$.$mol_state_arg.value( 'data', next === undefined ? undefined : next === 'mock' ? null : next )
			return value === 'live' ? 'live' : 'mock'
		}

		@ $mol_mem
		now() {
			return Date.now()
		}

		@ $mol_mem
		mock_db() {
			return $bog_agentalfa_dashboard_mock_db( this.now() )
		}

		@ $mol_mem_key
		json< Result >( path: string ): Result {
			if( this.mode() === 'mock' ) return $bog_agentalfa_dashboard_mock_fetch( this.mock_db(), path ) as Result
			return this.$.$mol_fetch.json( this.base() + path ) as Result
		}

		stats( days = 7 ) {
			return this.json< $bog_agentalfa_dashboard_stats >( '/api/stats' + $bog_agentalfa_dashboard_query( { days } ) )
		}

		sources() {
			return this.json< $bog_agentalfa_dashboard_source[] >( '/api/sources' )
		}

		articles( filter: $bog_agentalfa_dashboard_filter ) {
			return this.json< $bog_agentalfa_dashboard_articles_page >( '/api/articles' + $bog_agentalfa_dashboard_query( filter ) )
		}

		article( id: number ) {
			return this.json< $bog_agentalfa_dashboard_article_full >( `/api/articles/${ id }` )
		}

		llm_usage( days = 7 ) {
			return this.json< $bog_agentalfa_dashboard_llm_usage >( '/api/llm-usage' + $bog_agentalfa_dashboard_query( { days } ) )
		}

		taxonomy() {
			return this.json< $bog_agentalfa_dashboard_taxonomy >( '/api/taxonomy' )
		}

		@ $mol_mem_key
		raw_uri( id: number ) {
			if( this.mode() === 'live' ) return `${ this.base() }/api/articles/${ id }/raw`
			const html = $bog_agentalfa_dashboard_mock_raw( this.mock_db(), id )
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
			return $bog_agentalfa_dashboard_taxonomy_label( this.axis( axis )[ code ] ) || code
		}

	}

}
