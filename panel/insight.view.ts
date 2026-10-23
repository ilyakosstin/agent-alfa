namespace $.$$ {

	export class $bog_agentalfa_panel_insight extends $.$bog_agentalfa_panel_insight {

		data() {
			return this.insight() as unknown as $bog_agentalfa_panel_dto_insight
		}

		run() {
			return this.host() as unknown as $bog_agentalfa_panel_run | null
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

		override bank() {
			return this.data().bank_view
		}

		override why() {
			return this.data().why_it_matters
		}

		override actions() {
			return this.data().actions.map( action => `- ${ action }` ).join( '\n' )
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
				... d.bank_view.length ? [ this.Bank_none() ] : [ this.Bank() ],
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
			const text = $bog_agentalfa_panel_claims_text
			return [
				`Новость: «${ d.title }»`,
				`Что произошло:\n${ text( d.what_happened ) }`,
				`Последствия:\n${ text( d.consequences ) }`,
				`Позиция банка:\n${ text( d.bank_view ) || 'нет' }`,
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
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.ask_error( error.message )
			}
		}

	}

}
