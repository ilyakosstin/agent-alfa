namespace $ {

	export class $bog_agentalfa_alfa_web_api extends $mol_object {

		base() {
			const arg = this.$.$mol_state_arg.value( 'api' )
			if( arg ) return arg.replace( /\/+$/, '' )
			const location = this.$.$mol_dom_context.location
			return location.port === '9080' ? 'http://127.0.0.1:8080' : location.origin
		}

		@ $mol_mem_key
		json< Result = any >( path: string, reset?: null ): Result {
			return this.$.$mol_fetch.json( this.base() + '/api' + path ) as Result
		}

		fresh< Result = any >( path: string ): Result {
			return this.$.$mol_fetch.json( this.base() + '/api' + path ) as Result
		}

		reload( path: string ) {
			this.json( path, null )
		}

		@ $mol_mem_key
		live_data< Result = any >( path: string, next?: Result | null ): Result | null {
			return next ?? null
		}

		// как часто перечитывать: подборка тяжёлая и меняется редко, состояние agent run — чаще
		live_interval( path: string ) {
			return path.includes( '/latest' ) ? 15000 : path.includes( '/client/' ) ? 3000 : 2000
		}

		@ $mol_mem_key
		live_tick( path: string ) {
			this.$.$mol_state_time.now( this.live_interval( path ) )
			$mol_wire_async( this ).refresh( path ).catch( () => {} )
			return 0
		}

		refresh< Result = any >( path: string ): Result {
			const data = this.$.$mol_fetch.json( this.base() + '/api' + path ) as Result
			if( JSON.stringify( this.live_data( path ) ) !== JSON.stringify( data ) ) this.live_data( path, data )
			return data
		}

		live< Result = any >( path: string ): Result {
			this.live_tick( path )
			const known = this.live_data< Result >( path )
			return known !== null ? known : this.live_first< Result >( path )
		}

		@ $mol_mem_key
		live_first< Result = any >( path: string ): Result {
			return this.$.$mol_fetch.json( this.base() + '/api' + path ) as Result
		}

		send< Result = any >( method: 'PUT' | 'DELETE', path: string, body?: unknown ): Result {
			const response = this.$.$mol_fetch.response( this.base() + '/api' + path, {
				method,
				headers: { 'content-type': 'application/json' },
				body: body === undefined ? undefined : JSON.stringify( body ),
			} )
			if( !response.ok() ) throw new Error( this.detail( response ) )
			return response.json() as Result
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
			return this.json< $bog_agentalfa_alfa_web_dto_meta >( '/meta' )
		}

		companies() {
			return this.json< $bog_agentalfa_alfa_web_dto_company_row[] >( '/companies' )
		}

		company( id: string ) {
			return this.json< $bog_agentalfa_alfa_web_dto_company >( `/companies/${ encodeURIComponent( id ) }` )
		}

		company_name( id: string ) {
			return this.companies().find( company => company.id === id )?.name ?? id
		}

		runs() {
			return this.json< $bog_agentalfa_alfa_web_dto_run_meta[] >( '/runs' )
		}

		pipeline_status() {
			return this.live< $bog_agentalfa_alfa_web_dto_pipeline_status >( '/pipeline/status' )
		}

		pipeline_settings() {
			return this.json< $bog_agentalfa_alfa_web_dto_pipeline_settings >( '/pipeline/settings' )
		}

		pipeline_companies() {
			return this.live< $bog_agentalfa_alfa_web_dto_pipeline_company[] >( '/pipeline/companies' )
		}

		run( id: string ) {
			return this.json< $bog_agentalfa_alfa_web_dto_run_detail >( `/runs/${ id }` )
		}

	}

}
