namespace $.$$ {

	// страница agent run: постоянная ссылка #!client_run=<id>; «new» — описание режима и подтверждение запуска (агент стартует только после «Продолжить»)
	export class $bog_agentalfa_alfa_web_business_run extends $.$bog_agentalfa_alfa_web_business_run {

		arg_id() {
			return this.client().run_id()
		}

		is_new() {
			return this.arg_id() === 'new'
		}

		run() {
			return this.client().run( this.arg_id() )
		}

		mine() {
			return this.client().my_run()
		}

		override state_name() {
			return this.is_new() ? 'new' : this.run().state
		}

		override parts() {
			if( this.is_new() ) return [ this.Back(), this.Title(), this.Intro() ]
			switch( this.run().state ) {
				case 'running': return [ this.Back(), this.Title(), this.Status(), this.Timeline(), this.Progress(), ... this.has_findings() ? [ this.Findings() ] : [], this.Loader() ]
				case 'done': return [ this.Back(), this.Title(), this.Timeline(), this.Progress(), this.Layout() ]
				default: return [ this.Back(), this.Title(), this.Status() ]
			}
		}

		override status_text() {
			switch( this.run().state ) {
				case 'running': return 'Агент работает. Это занимает несколько минут — можно закрыть страницу: ссылка сохранится, а ход анализа виден и на главной.'
				case 'expired': return 'Срок хранения этого анализа истёк (30 минут после завершения). Запустите новый — он займёт несколько минут.'
				case 'error': return 'Не удалось завершить глубокий анализ. Попробуйте запустить его заново.'
				default: return 'Такого анализа нет — возможно, он уже очищен.'
			}
		}

		override intro_text() {
			return `**Глубокий анализ новостей** — агент подробно разберёт самые релевантные вашей компании сюжеты: как они влияют на бизнес вместе, какие риски и возможности создают, что говорит об этом Альфа-Банк. \n\nОн читает материалы, сверяет их с профилем вашей компании и аналитикой банка, поэтому работает **несколько минут**. Весь ход будет виден на странице, а по готовности можно задавать агенту вопросы в чате. Одновременно у вас может идти только один анализ; результат хранится 30 минут.\n\nЗапустить анализ?`
		}

		override current_id() {
			return [ 'running', 'done' ].includes( this.mine().state ) ? this.mine().run_id ?? '' : ''
		}

		override go_enabled() {
			return this.mine().state !== 'running' && !this.client().pending_error()
		}

		override intro_error() {
			return this.client().pending_error()
		}

		override go() {
			$mol_wire_async( this.client() ).deep_start()
		}

		override actions() {
			return ( this.run().actions ?? [] ).map( ( _, index ) => this.Action( index ) ).reverse()
		}

		override action_emoji( index: number ) {
			return this.run().actions![ index ].emoji
		}

		override action_text( index: number ) {
			const action = this.run().actions![ index ]
			return action.count > 1 ? `${ action.text } ×${ action.count }` : action.text
		}

		override action_last( index: number ) {
			return index === ( this.run().actions?.length ?? 0 ) - 1
		}

		has_findings() {
			return ( this.run().findings ?? [] ).length > 0
		}

		// промежуточные результаты агента — то, что он уже установил, пока анализ идёт
		override finding_rows() {
			return ( this.run().findings ?? [] ).map( ( _, index ) => this.Finding( index ) )
		}

		override finding_text( index: number ) {
			return '✓ ' + $bog_agentalfa_alfa_web_business_md( this.run().findings![ index ] )
		}

		override action_detail( index: number ) {
			return this.run().actions![ index ].detail ?? ''
		}

		// пока агент работает, рядом с анимацией — его собственные рассуждения; до первого — честное объяснение, почему долго
		override thought_text() {
			return this.run().thought || 'Агент читает материалы целиком и сверяет факты с профилем вашей компании и аналитикой банка — так выводы получаются обоснованными, а не пересказом заголовков. Это занимает несколько минут.'
		}

		override bar_width() {
			return `${ this.run().percent ?? 0 }%`
		}

		override progress_text() {
			const run = this.run()
			return `${ run.percent ?? 0 }%${ run.stage ? ` · ${ run.stage }` : '' }`
		}

		override overall() {
			return ( this.run().overall ?? [] ) as any
		}

		@ $mol_mem
		indexes() {
			const ids = new Set( this.run().story_ids ?? [] )
			return this.client().items().map( ( item, index ) => ( { item, index } ) ).filter( x => ids.has( x.item.story_id ?? '' ) ).map( x => x.index )
		}

		override cards() {
			return this.indexes().map( index => this.Card( index ) )
		}

		override card_index( index: number ) {
			return index
		}

		entries() {
			return this.run().chat ?? []
		}

		override thread() {
			return [ ... this.entries().map( ( _, index ) => this.Message( index ) ), ... this.client().pending()?.fragment === 'client:deep' ? [ this.Pending() ] : [] ]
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

		override ask_submit() {
			const question = this.question().trim()
			if( !question ) return
			$mol_wire_async( this.client() ).ask_deep( question )
			this.question( '' )
		}

	}

}
