namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business extends $.$bog_agentalfa_alfa_web_business {

		view() {
			if( this.$.$mol_state_arg.value( 'client_kbdoc' ) ) return 'kbdoc'
			if( this.$.$mol_state_arg.value( 'client_run' ) ) return 'run'
			const news = this.$.$mol_state_arg.value( 'client_news' )
			if( news === 'item' && this.Client().item( this.item_index() ) ) return 'item'
			return news === 'feed' || news === 'item' ? 'feed' : 'home'
		}

		override hint_page() {
			return this.view()
		}

		// заголовок вкладки браузера по текущему экрану клиента
		override page_title() {
			const base = 'Альфа-Бизнес'
			if( !this.Client().logged() ) return `Вход — ${ base }`
			switch( this.view() ) {
				case 'kbdoc': return `Материал Альфа-Банка — ${ base }`
				case 'run': return `Глубокий анализ — ${ base }`
				case 'feed': return `Новости для бизнеса — ${ base }`
				case 'item': {
					const item = this.Client().item( this.item_index() )
					return `${ item?.card?.headline || item?.title || 'Событие' } — ${ base }`
				}
				default: return `Главная — ${ base }`
			}
		}

		// карточка «Что важно для бизнеса сегодня» ведёт на страницу агента: пока agent run идёт — показывает ход, потом — готовность (30 минут)
		override story_arg() {
			const mine = this.Client().my_run()
			return { client_run: [ 'running', 'done' ].includes( mine.state ) ? mine.run_id ?? 'new' : 'new', client_news: null, client_item: null, client_section: null }
		}

		override story_sub() {
			const state = this.Client().my_run().state
			return [ this.Story_agent_badge(), this.Story_agent_title(), ... state === 'running' || state === 'done' ? [ this.Story_agent_status(), this.Story_agent_bar() ] : [], this.Story_agent_icon() ]
		}

		override story_status() {
			const mine = this.Client().my_run()
			return mine.state === 'running' ? `Агент работает · ${ mine.percent ?? 0 }%${ mine.stage ? ` · ${ mine.stage }` : '' }` : mine.state === 'done' ? 'Анализ готов — нажмите, чтобы открыть' : ''
		}

		override story_width() {
			return `${ this.Client().my_run().percent ?? 0 }%`
		}

		override news_current() {
			return this.view() === 'feed' || this.view() === 'item'
		}

		override item_index() {
			return Number( this.$.$mol_state_arg.value( 'client_item' ) ?? 0 )
		}

		override content() {
			const [ top, hero, tabs, widgets ] = super.content()
			switch( this.view() ) {
				case 'kbdoc': return [ top, this.Kbdoc() ]
				case 'run': return [ top, this.Hint(), this.Run() ]
				case 'feed': return [ top, this.Hint(), this.Feed() ]
				case 'item': return [ top, this.Hint(), this.Insight() ]
				default: return [ top, hero, this.Hint(), this.News(), tabs, widgets ]
			}
		}

		// заход на сайт учитывается один раз за загрузку страницы: активные компании обрабатываются первыми
		override auto() {
			if( this.Client().logged() && this.Client().company_id() ) this.Client().visit( this.Client().company_id() )
			return []
		}

		// без входа показывается только экран входа: компания и роль выбираются на нём
		override sub() {
			return this.Client().logged() ? super.sub() : [ this.$.$mol_state_arg.value( 'client_auth' ) === 'register' ? this.Register() : this.Login() ]
		}

		// окно «Моя компания» по клику на плашку компании в шапке
		override profile_click() {
			this.Client().profile_open( true )
		}

		override logout() {
			this.Client().logged( false )
		}

		override company_title() {
			return this.Client().company()?.name ?? 'Мои компании'
		}

		override company_role() {
			return this.Client().role_info().title
		}

		override news_badge() {
			const count = this.Client().items().length
			return count ? String( count ) : 'AI'
		}

		override tabs() {
			return $bog_agentalfa_alfa_web_business_tabs.map( ( _, index ) => this.Tab( index ) )
		}

		override tab_title( index: number ) {
			return $bog_agentalfa_alfa_web_business_tabs[ index ]
		}

		override tab_current( index: number ) {
			return index === 0
		}

		override tasks() {
			return [ this.Tasks_title(), ... $bog_agentalfa_alfa_web_business_tasks.map( ( _, index ) => this.Task( index ) ) ]
		}

		override task_title( index: number ) {
			return $bog_agentalfa_alfa_web_business_tasks[ index ].title
		}

		override task_count( index: number ) {
			return $bog_agentalfa_alfa_web_business_tasks[ index ].count
		}

		override task_tone( index: number ) {
			return $bog_agentalfa_alfa_web_business_tasks[ index ].tone
		}

		override requests_count() {
			return 9
		}

		override requests() {
			return $bog_agentalfa_alfa_web_business_requests.map( ( _, index ) => this.Request( index ) )
		}

		override request_title( index: number ) {
			return $bog_agentalfa_alfa_web_business_requests[ index ].title
		}

		override request_amount( index: number ) {
			return $bog_agentalfa_alfa_web_business_requests[ index ].amount
		}

		override request_status( index: number ) {
			return $bog_agentalfa_alfa_web_business_requests[ index ].status
		}

		override request_info( index: number ) {
			const row = $bog_agentalfa_alfa_web_business_requests[ index ]
			return `${ row.date } · ${ row.company }`
		}

		override request_step( index: number ) {
			const row = $bog_agentalfa_alfa_web_business_requests[ index ]
			return `${ row.step } из ${ row.steps }`
		}

		override rates() {
			return [ this.Rate_head(), ... $bog_agentalfa_alfa_web_business_rates.map( ( _, index ) => this.Rate( index ) ) ]
		}

		override rate_flag( index: number ) {
			return $bog_agentalfa_alfa_web_business_rates[ index ].flag
		}

		override rate_pair( index: number ) {
			return $bog_agentalfa_alfa_web_business_rates[ index ].pair
		}

		override rate_sell( index: number ) {
			return $bog_agentalfa_alfa_web_business_rates[ index ].sell
		}

		override rate_buy( index: number ) {
			return $bog_agentalfa_alfa_web_business_rates[ index ].buy
		}

	}

}
