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
		hide: 'Скрыто.',
	}

	export class $bog_agentalfa_alfa_web_business_insight extends $.$bog_agentalfa_alfa_web_business_insight {

		item() {
			return this.client().item( this.index() )!
		}

		override level() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 0 ]
		}

		override tone() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 1 ]
		}

		// значок важности — в конце заголовка и только для «Очень важно»
		override head_sub() {
			return [ this.Title(), ... this.level() ? [ this.Level() ] : [] ]
		}

		override title() {
			return this.item().title
		}

		// легенда значков: у каждого источника своя иконка и цвет
		override legend() {
			return Object.keys( $bog_agentalfa_alfa_web_business_kind_titles ).map( kind => this.Legend_item( kind ) )
		}

		override legend_kind( kind: string ) {
			return kind
		}

		override legend_label( kind: string ) {
			return $bog_agentalfa_alfa_web_business_kind_titles[ kind ]
		}

		override what() {
			return this.item().what_happened as any
		}

		override consequences() {
			return this.item().consequences as any
		}

		// раздел «Что можно сделать» скрыт, если идей нет
		override rows() {
			return super.rows().filter( view => view !== this.Actions() || this.item().actions.length > 0 )
		}

		override actions() {
			return this.item().actions.map( ( _, index ) => this.Action( index ) )
		}

		override action( index: number ) {
			return $bog_agentalfa_alfa_web_business_md( this.item().actions[ index ] )
		}

		entries() {
			return this.client().thread( this.index() )
		}

		// вопрос отправлен: сразу показываем его и ожидание ответа, чтобы было видно, что клик сработал
		override thread() {
			return [ ... this.entries().map( ( _, index ) => this.Message( index ) ), ... this.waiting() ? [ this.Pending() ] : [] ]
		}

		waiting() {
			return this.client().pending()?.fragment === this.client().fragment( this.index() )
		}

		override pending_question() {
			return this.client().pending()?.question ?? ''
		}

		override message_question( index: number ) {
			return this.entries()[ index ].question
		}

		override message_answer( index: number ) {
			return $bog_agentalfa_alfa_web_business_md( this.entries()[ index ].answer.text )
		}

		override message_materials_title( index: number ) {
			return `Использованные материалы (${ this.entries()[ index ].answer.claims.length })`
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
