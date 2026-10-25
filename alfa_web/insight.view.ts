namespace $.$$ {

	export class $bog_agentalfa_alfa_web_insight extends $.$bog_agentalfa_alfa_web_insight {

		data() {
			return this.insight() as unknown as $bog_agentalfa_alfa_web_dto_insight
		}

		run() {
			return this.host() as unknown as $bog_agentalfa_alfa_web_run | null
		}

		override title() {
			return this.data().title
		}

		override importance_text() {
			return `важность ${ this.data().importance.toFixed( 2 ) }`
		}

		override breakdown() {
			return Object.keys( this.data().importance_breakdown ?? {} ).map( key => this.Part( key ) )
		}

		override part_name( key: string ) {
			return key
		}

		override part_value( key: string ) {
			return this.data().importance_breakdown[ key ].toFixed( 2 )
		}

		override happened() {
			return this.data().what_happened
		}

		override consequences() {
			return this.data().consequences
		}

		override why() {
			return this.data().why_it_matters
		}

		override actions() {
			return this.data().actions.map( action => `- ${ action }` ).join( '\n' )
		}

		@ $mol_mem
		sources() {
			const found = this.data().sources.map( ref => {
				const [ kind, id ] = [ ref.split( ':' )[ 0 ], ref.split( ':' ).slice( 1 ).join( ':' ).split( '#' )[ 0 ] ]
				const path = `/data/${ kind === 'web' ? 'web' : 'news' }/${ encodeURIComponent( id ) }?src=${ this.news_src() }`
				let info: any = null
				try {
					info = this.api().json< any >( path )
				} catch( error: any ) {
					$mol_fail_catch( error )
				}
				return { ref, title: info?.title ?? ref, source: info?.source ?? info?.domain ?? '', url: info?.url ?? '', trust: Number( info?.trust ?? 0 ) }
			} )
			return found.sort( ( a, b ) => b.trust - a.trust )
		}

		override source_links() {
			return this.sources().map( ( source, index ) => source.url ? this.Source( index ) : this.Source_plain( index ) )
		}

		override source_uri( index: number ) {
			return this.sources()[ index ].url
		}

		override source_title( index: number ) {
			const s = this.sources()[ index ]
			return [ s.source, s.title ].filter( Boolean ).join( ' — ' )
		}

		override source_hint( index: number ) {
			const s = this.sources()[ index ]
			return s.trust ? `авторитетность источника ${ s.trust }` : ''
		}

		@ $mol_mem
		asking( next?: boolean ) {
			return next ?? false
		}

		override ask_open() {
			this.asking( true )
		}

		override ask_close() {
			this.asking( false )
		}

		override rows() {
			const d = this.data()
			const run = this.run()
			const hide = new Set< $mol_view >( [
				... d.importance > 0 ? [] : [ this.Importance() ],
				... this.breakdown_shown() ? [] : [ this.Breakdown() ],
				... d.what_happened.length ? [] : [ this.Happened_title(), this.Happened() ],
				... d.consequences.length ? [] : [ this.Consequences_title(), this.Consequences() ],
				... d.why_it_matters.length ? [] : [ this.Why() ],
				... this.source_links().length ? [] : [ this.Sources() ],
				... d.actions.length ? [] : [ this.Actions_title(), this.Actions() ],
				... run && this.thread().length ? [] : [ this.Thread() ],
				... run && !this.asking() ? [] : [ this.Ask_open() ],
				... run && this.asking() ? [] : [ this.Ask() ],
				... this.ask_error() ? [] : [ this.Ask_error() ],
			] )
			return super.rows().filter( view => !hide.has( view ) )
		}

		entries() {
			return this.run()?.thread( this.key() ) ?? []
		}

		override thread() {
			const pending = this.run()?.pending()
			return [
				... this.entries().map( ( _, index ) => this.Message( index ) ),
				... pending?.fragment === this.key() ? [ this.Pending() ] : [],
			]
		}

		override message_question( index: number ) {
			return this.entries()[ index ].question
		}

		override message_answer( index: number ) {
			return this.entries()[ index ].answer as any
		}

		override pending_question() {
			return this.run()?.pending()?.question ?? ''
		}

		override ask_enabled() {
			return !this.run()?.running()
		}

		override ask_send_enabled() {
			return this.ask_enabled() && Boolean( this.query().trim() )
		}

		context() {
			const d = this.data()
			const text = $bog_agentalfa_alfa_web_claims_text
			return [
				`Новость: «${ d.title }»`,
				`Что произошло:\n${ text( d.what_happened ) }`,
				`Последствия:\n${ text( d.consequences ) }`,
				`Действия:\n${ d.actions.map( a => `- ${ a }` ).join( '\n' ) }`,
				`Почему важно компании:\n${ text( d.why_it_matters ) }`,
			].join( '\n\n' )
		}

		override ask_submit() {
			const question = this.query().trim()
			if( !question || !this.ask_enabled() ) return
			this.ask_error( '' )
			$mol_wire_async( this ).send( question )
		}

		send( question: string ) {
			try {
				this.run()!.ask( question, undefined, undefined, this.key(), this.context() )
				this.query( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.ask_error( error.message )
			}
		}

	}

}
