namespace $.$$ {

	const quick = [
		'Покажи влияние в разрезе поставщиков и покупателей',
		'Как это скажется на финансах компании?',
		'Что об этом думает Альфа-Банк?',
	]

	const feedback: Record< string, string > = {
		useful: 'Спасибо! Учтём при подборе.',
		not_relevant: 'Понятно, будем показывать такое реже.',
		wrong_profile: 'Спасибо — уточним профиль компании.',
		offer_click: 'Заявка передана персональному менеджеру (в прототипе — запись в журнал).',
		hide: 'Скрыто.',
	}

	export class $bog_agentalfa_alfa_web_business_insight extends $.$bog_agentalfa_alfa_web_business_insight {

		item() {
			return this.client().item( this.index() )!
		}

		entry() {
			return this.client().entry( this.index() )!
		}

		override rows() {
			const item = this.item()
			return super.rows().filter( view => {
				if( view === this.Depth() ) return !!this.depth()
				if( view === this.Actions() ) return item.actions.length > 0
				return true
			} )
		}

		override badges() {
			return this.direction_title() ? [ this.Level(), this.Direction() ] : [ this.Level() ]
		}

		override direction() {
			return this.entry().direction ?? ''
		}

		override direction_title() {
			return $bog_agentalfa_alfa_web_business_directions[ this.direction() ] ?? ''
		}

		/** quick — быстрый разбор фоновой обработки (можно доработать), running — агент дорабатывает, '' — разбор полный. */
		override depth() {
			const entry = this.entry()
			if( entry.status === 'deep_running' ) return 'running'
			return entry.deep || entry.item_id === null ? '' : 'quick'
		}

		override depth_text() {
			if( this.depth() === 'running' ) return 'Агент дорабатывает анализ: ищет возможности и связи с другими новостями. Обычно 1–3 минуты, страница обновится сама.'
			const missing = this.entry().missing
			return `Быстрый анализ. ${ missing.length ? 'Ещё не выяснено: ' + missing.join( '; ' ) + '.' : '' }`
		}

		override depth_sub() {
			return this.depth() === 'running' ? [ this.Depth_text() ] : [ this.Depth_text(), this.Deep_button() ]
		}

		override deep() {
			$mol_wire_async( this.client() ).deep( this.index() )
		}

		override level() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 0 ]
		}

		override tone() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 1 ]
		}

		override title() {
			return this.item().title
		}

		override what() {
			return this.item().what_happened as any
		}

		override why() {
			return this.item().why_it_matters as any
		}

		override consequences() {
			return this.item().consequences as any
		}

		override bank() {
			return this.item().bank_view as any
		}

		override bank_content() {
			const item = this.item()
			return item.no_bank_view || !item.bank_view.length ? [ this.No_bank() ] : [ this.Bank_claims() ]
		}

		override actions() {
			return this.item().actions.map( ( _, index ) => this.Action( index ) )
		}

		override action( index: number ) {
			return this.item().actions[ index ]
		}

		override offer_title() {
			return $bog_agentalfa_alfa_web_business_offer( this.item() ).title
		}

		override offer_text() {
			return $bog_agentalfa_alfa_web_business_offer( this.item() ).text
		}

		source_list() {
			const loaded = this.client().sources( this.index() )
			return loaded.length ? loaded : this.item().sources.map( ref => ( { ref } as $bog_agentalfa_alfa_web_business_source ) )
		}

		override sources() {
			return this.source_list().map( ( _, index ) => this.Source( index ) )
		}

		override source_uri( index: number ) {
			return this.source_list()[ index ].url ?? ''
		}

		override source_title( index: number ) {
			const source = this.source_list()[ index ]
			return source.title ?? source.ref
		}

		override source_meta( index: number ) {
			const source = this.source_list()[ index ]
			return [
				source.source ?? source.ref,
				... source.published_at ? [ source.published_at.slice( 0, 10 ) ] : [],
				... source.source_type === 'regulator' ? [ 'первоисточник' ] : [],
			].join( ' · ' )
		}

		override basis_title() {
			return `все основания (${ this.item().basis.length })`
		}

		override basis() {
			return this.item().basis.join( ', ' )
		}

		entries() {
			return this.client().thread( this.index() )
		}

		override thread() {
			return this.entries().map( ( _, index ) => this.Message( index ) )
		}

		override message_question( index: number ) {
			return this.entries()[ index ].question
		}

		override message_answer( index: number ) {
			return this.entries()[ index ].answer.text
		}

		override message_claims( index: number ) {
			return this.entries()[ index ].answer.claims as any
		}

		override quick() {
			return quick.map( ( _, index ) => this.Quick_ask( index ) )
		}

		override quick_title( index: number ) {
			return quick[ index ]
		}

		override ask_enabled() {
			return !this.client().pending()
		}

		override ask_title() {
			return this.client().busy( 'ask' ) ? 'Агент думает…' : 'Спросить'
		}

		override ask_error() {
			this.client().pending_watch()
			return this.client().pending_error()
		}

		ask( question: string ) {
			if( !question.trim() ) return
			$mol_wire_async( this.client() ).ask( this.index(), question )
			this.question( '' )
		}

		override ask_submit() {
			this.ask( this.question() )
		}

		override quick_ask( index: number ) {
			this.ask( quick[ index ] )
		}

		send( kind: string ) {
			$mol_wire_async( this.client() ).feedback( this.index(), kind )
			this.feedback_done( feedback[ kind ] )
			if( kind === 'hide' ) this.$.$mol_state_arg.go( { client_news: 'feed', client_item: null } )
		}

		override offer_click() {
			this.send( 'offer_click' )
		}

		override useful() {
			this.send( 'useful' )
		}

		override not_relevant() {
			this.send( 'not_relevant' )
		}

		override wrong_profile() {
			this.send( 'wrong_profile' )
		}

		override hide() {
			this.send( 'hide' )
		}

	}

}
