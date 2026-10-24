namespace $ {

	export class $bog_agentalfa_panel_api extends $mol_object {

		base() {
			const arg = this.$.$mol_state_arg.value( 'api' )
			if( arg ) return arg.replace( /\/+$/, '' )
			const meta = this.$.$mol_dom_context.document?.querySelector( 'meta[name="bog_agentalfa_api"]' )?.getAttribute( 'content' )
			if( meta ) return meta.replace( /\/+$/, '' )
			const location = this.$.$mol_dom_context.location
			return location.port === '9080' ? 'http://127.0.0.1:8080' : location.origin
		}

		@ $mol_mem_key
		json< Result = any >( path: string, reset?: null ): Result {
			return this.$.$mol_fetch.json( this.base() + '/api' + path ) as Result
		}

		reload( path: string ) {
			this.json( path, null )
		}

		post< Result = any >( path: string, body: unknown ): Result {
			const response = this.$.$mol_fetch.response( this.base() + '/api' + path, {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify( body ),
			} )
			if( !response.ok() ) throw new Error( this.detail( response ) )
			return response.json() as Result
		}

		detail( response: $mol_fetch_response ) {
			try {
				const detail = ( response.json() as any ).detail
				if( typeof detail === 'string' ) return detail
				if( Array.isArray( detail ) ) return detail.map( ( d: any ) => `${ ( d.loc ?? [] ).slice( 1 ).join( '.' ) }: ${ d.msg }` ).join( '; ' )
				return JSON.stringify( detail )
			} catch {
				return response.message()
			}
		}

		events_uri( run: string, after: number ) {
			return `${ this.base() }/api/runs/${ run }/events?after=${ after }`
		}

		file_uri( run: string, name: string ) {
			return `${ this.base() }/api/runs/${ run }/file/${ name }`
		}

		meta() {
			return this.json< $bog_agentalfa_panel_dto_meta >( '/meta' )
		}

		companies() {
			return this.json< $bog_agentalfa_panel_dto_company_row[] >( '/companies' )
		}

		company( id: string ) {
			return this.json< $bog_agentalfa_panel_dto_company >( `/companies/${ encodeURIComponent( id ) }` )
		}

		company_name( id: string ) {
			return this.companies().find( company => company.id === id )?.name ?? id
		}

		runs() {
			return this.json< $bog_agentalfa_panel_dto_run_meta[] >( '/runs' )
		}

		run( id: string ) {
			return this.json< $bog_agentalfa_panel_dto_run_detail >( `/runs/${ id }` )
		}

	}

}
