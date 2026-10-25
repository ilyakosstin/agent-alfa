namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business extends $.$bog_agentalfa_alfa_web_business {

		authed() {
			return !!this.Client().company_id()
		}

		override sub() {
			if( this.authed() ) return super.sub()
			return [ this.$.$mol_state_arg.value( 'client_auth' ) === 'register' ? this.Register() : this.Login() ]
		}

		override logout() {
			this.Client().logout()
		}

		override user_initials() {
			return this.Client().role_title().split( /\s+/ ).map( w => w[ 0 ] ?? '' ).join( '' ).slice( 0, 2 ).toUpperCase() || 'АБ'
		}

		view() {
			const news = this.$.$mol_state_arg.value( 'client_news' )
			if( !news && this.section() ) return 'stub'
			if( news === 'item' && this.Client().item( this.item_index() ) ) return 'item'
			return news === 'feed' || news === 'item' ? 'feed' : 'home'
		}

		override section() {
			return this.$.$mol_state_arg.value( 'client_section' ) ?? ''
		}

		override news_current() {
			return this.view() === 'feed' || this.view() === 'item'
		}

		override item_index() {
			return Number( this.$.$mol_state_arg.value( 'client_item' ) ?? 0 )
		}

		override content() {
			const [ top, actions, hero, tabs, widgets ] = super.content()
			switch( this.view() ) {
				case 'feed': return [ top, this.Feed() ]
				case 'item': return [ top, this.Insight() ]
				case 'stub': return [ top, this.Stub() ]
				default: return [ top, actions, this.News(), hero, tabs, widgets ]
			}
		}

		override role( next?: string ) {
			return this.Client().role( next )
		}

		override role_options() {
			return Object.fromEntries( this.Client().roles().map( r => [ r.role, r.name ] ) )
		}

		override company_title() {
			return this.Client().company()?.name ?? 'Мои компании'
		}

		override news_badge() {
			const count = this.Client().entries().length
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
