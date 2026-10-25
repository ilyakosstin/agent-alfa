namespace $.$$ {

	export class $bog_agentalfa_alfa_web_company extends $.$bog_agentalfa_alfa_web_company {

		data() {
			return this.api().company( this.id() )
		}

		override name() {
			return this.data().name
		}

		override launch_arg() {
			return { section: 'launch', preset: this.id(), company: null }
		}

		override users() {
			return this.data().users.map( user => this.User( user.user_id ) )
		}

		override user_text( id: string ) {
			const user = this.data().users.find( user => user.user_id === id )!
			return `${ $bog_agentalfa_alfa_web_roles[ user.role ] ?? user.role }: ${ user.name }`
		}

		override content() {
			switch( this.tab() ) {
				case 'facts': return [ this.Facts() ]
				case 'tags': return [ this.Tags_new() ]
				case 'tags_old': return [ this.Tags_json() ]
				case 'cp': return [ this.Cp_json() ]
				case 'raw': return [ this.Raw() ]
				default: return [ this.Narrative() ]
			}
		}

		override narrative() {
			return this.data().narrative
		}

		override facts() {
			return this.data().facts.map( fact => this.Fact( fact.id ) )
		}

		fact( id: string ) {
			return this.data().facts.find( fact => fact.id === id )!
		}

		override fact_id( id: string ) {
			return id.split( ':' )[ 1 ] ?? id
		}

		override fact_statement( id: string ) {
			return this.fact( id ).statement
		}

		override fact_note( id: string ) {
			const fact = this.fact( id )
			return [ fact.kind, `уверенность ${ fact.confidence }`, ... fact.basis.length ? [ fact.basis.join( ', ' ) ] : [], fact.reasoning ?? '' ]
				.filter( Boolean ).join( ' · ' )
		}

		override tags_json() {
			return JSON.stringify( this.data().tags, null, '\t' )
		}

		override cp_json() {
			return JSON.stringify( this.data().counterparties, null, '\t' )
		}

		override raw_rows() {
			return Object.keys( this.data().raw.row ).map( key => this.Raw_row( key ) )
		}

		override raw_key( key: string ) {
			return key
		}

		override raw_value( key: string ) {
			return String( this.data().raw.row[ key ] ?? '—' )
		}

		override raw_hint( key: string ) {
			return this.data().raw.dictionary?.[ key ] ?? ''
		}

	}

}
