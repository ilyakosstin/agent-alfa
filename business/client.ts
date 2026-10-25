namespace $ {

	export type $bog_agentalfa_business_claim = {
		text: string
		origin: 'news_fact' | 'alfa_view' | 'company_data' | 'model_inference'
		quote: string | null
		reasoning: string | null
	}

	export type $bog_agentalfa_business_insight_dto = {
		title: string
		importance: number
		what_happened: $bog_agentalfa_business_claim[]
		why_it_matters: $bog_agentalfa_business_claim[]
		consequences: $bog_agentalfa_business_claim[]
		bank_view: $bog_agentalfa_business_claim[]
		no_bank_view: boolean
		actions: string[]
		sources: string[]
		basis: string[]
	}

	export type $bog_agentalfa_business_chat = {
		fragment: string | null
		question: string
		answer: { text: string, claims: $bog_agentalfa_business_claim[] }
	}

	export type $bog_agentalfa_business_latest = {
		run_id: string
		role: string | null
		stub: boolean | null
		news_source: string
		digest: {
			generated_at: string
			items: $bog_agentalfa_business_insight_dto[]
			data_gaps: string[]
			disclaimer: string
		}
		chat: $bog_agentalfa_business_chat[]
	}

	export type $bog_agentalfa_business_company = {
		id: string
		name: string
		okved: string
		products: string[]
		users: { role: string, name: string }[]
	}

	export type $bog_agentalfa_business_source = {
		ref: string
		title?: string
		source?: string
		source_type?: string
		url?: string
		published_at?: string
	}

	export const $bog_agentalfa_business_roles: Record< string, string > = {
		owner: 'Собственник',
		ceo: 'Генеральный директор',
		cfo: 'Финансовый директор',
		treasurer: 'Казначей',
		accountant: 'Главный бухгалтер',
		other: 'Сотрудник',
	}

	export const $bog_agentalfa_business_origins: Record< string, [ string, string ] > = {
		news_fact: [ 'Новость', 'news' ],
		alfa_view: [ 'Альфа-Банк', 'bank' ],
		company_data: [ 'Ваши данные', 'co' ],
		model_inference: [ 'Вывод AI', 'ai' ],
	}

	export function $bog_agentalfa_business_level( importance: number ): [ string, string ] {
		if( importance >= 0.7 ) return [ 'Высокая важность', 'hi' ]
		if( importance >= 0.5 ) return [ 'Средняя важность', 'mid' ]
		return [ 'Фон', 'lo' ]
	}

	/** Предложение банка по содержанию карточки — нативная реклама с явной пометкой. */
	export function $bog_agentalfa_business_offer( item: $bog_agentalfa_business_insight_dto ) {
		const text = [ item.title, ... item.actions, ... item.consequences.map( c => c.text ) ].join( ' ' ).toLowerCase()
		if( /ставк|кредит|лизинг|рефинанс/.test( text ) ) return { title: 'Кредит с фиксированной ставкой', text: 'Обсудить с менеджером фиксацию ставки или рефинансирование текущего долга.' }
		if( /курс|юан|доллар|валют|пошлин|импорт|экспорт|вэд/.test( text ) ) return { title: 'Валютный контроль и хеджирование', text: 'Подобрать инструменты защиты от колебаний курса и сопровождение ВЭД.' }
		if( /госзак|тендер|гарант|контракт/.test( text ) ) return { title: 'Банковская гарантия', text: 'Оформить гарантию для участия в торгах и исполнения контрактов.' }
		if( /депозит|ликвидн|остат/.test( text ) ) return { title: 'Депозит для бизнеса', text: 'Разместить временно свободные средства под фиксированную ставку.' }
		return { title: 'Персональный менеджер', text: 'Обсудить последствия события для компании с менеджером банка.' }
	}

	/** Клиент API агента для экрана клиента: компания, роль, подборка событий, отзывы, обновление и вопросы. */
	export class $bog_agentalfa_business_client extends $mol_object {

		base() {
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

		post< Result = any >( path: string, body: unknown ): Result {
			const response = this.$.$mol_fetch.response( this.base() + '/api' + path, {
				method: 'POST',
				headers: { 'content-type': 'application/json' },
				body: JSON.stringify( body ),
			} )
			if( !response.ok() ) {
				const detail = ( response.json() as any )?.detail
				throw new Error( typeof detail === 'string' ? detail : response.message() )
			}
			return response.json() as Result
		}

		/** Панель агента (консоль разработчика): на дев-сервере MAM — соседний модуль, на сервере — /panel/. */
		panel_uri() {
			return this.$.$mol_dom_context.location.port === '9080' ? '../../panel/-/index.html' : '/panel/'
		}

		meta() {
			return this.json< { llm_configured: boolean, news: { up: boolean } } >( '/meta' )
		}

		companies() {
			return this.json< $bog_agentalfa_business_company[] >( '/companies' )
		}

		/** Компания: из ссылки (`company`), иначе последняя выбранная, иначе первая. */
		@ $mol_mem
		company_id( next?: string ) {
			if( next !== undefined ) this.$.$mol_state_arg.value( 'company', null )
			const stored = this.$.$mol_state_local.value( 'bog_agentalfa_business_company', next ) as string | null
			const wanted = this.$.$mol_state_arg.value( 'company' ) ?? stored
			const list = this.companies()
			return list.some( c => c.id === wanted ) ? wanted! : list[ 0 ]?.id ?? ''
		}

		company() {
			return this.companies().find( c => c.id === this.company_id() ) ?? null
		}

		roles() {
			return this.company()?.users.map( user => user.role ) ?? []
		}

		@ $mol_mem
		role( next?: string ) {
			const stored = this.$.$mol_state_local.value( 'bog_agentalfa_business_role', next ) as string | null
			const roles = this.roles()
			return roles.includes( stored! ) ? stored! : roles.includes( 'cfo' ) ? 'cfo' : roles[ 0 ] ?? 'cfo'
		}

		latest_path() {
			return `/client/${ encodeURIComponent( this.company_id() ) }/latest?role=${ this.role() }`
		}

		@ $mol_mem
		latest() {
			if( !this.company_id() ) return null
			try {
				return this.json< $bog_agentalfa_business_latest >( this.latest_path() )
			} catch( error ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				return null
			}
		}

		feedback_path() {
			return `/feedback?company_id=${ encodeURIComponent( this.company_id() ) }`
		}

		hidden() {
			const items = this.json< { items: { kind: string, item_title: string }[] } >( this.feedback_path() ).items
			return new Set( items.filter( x => x.kind === 'hide' ).map( x => x.item_title ) )
		}

		@ $mol_mem
		items() {
			const hidden = this.hidden()
			return ( this.latest()?.digest.items ?? [] ).filter( item => !hidden.has( item.title ) )
		}

		item( index: number ) {
			return this.items()[ index ] ?? null
		}

		@ $mol_mem_key
		sources( index: number ) {
			const item = this.item( index )
			const latest = this.latest()
			if( !item || !latest ) return [] as $bog_agentalfa_business_source[]
			const refs = encodeURIComponent( item.sources.join( ',' ) )
			return this.json< $bog_agentalfa_business_source[] >( `/client/sources?refs=${ refs }&src=${ latest.news_source }` )
		}

		thread( index: number ) {
			return ( this.latest()?.chat ?? [] ).filter( entry => entry.fragment === `client:${ index }` )
		}

		feedback( index: number, kind: string ) {
			const item = this.item( index )!
			const latest = this.latest()
			this.post( '/feedback', {
				company_id: this.company_id(), kind, item_title: item.title,
				run_id: latest?.run_id ?? null, user_role: this.role(), sources: item.sources,
			} )
			this.json( this.feedback_path(), null )
		}

		/** Прогон агента, которого ждёт экран: обновление подборки или ответ на вопрос. */
		@ $mol_mem
		pending( next?: { run: string, kind: 'refresh' | 'ask' } | null ) {
			return next ?? null
		}

		@ $mol_mem
		pending_error( next?: string ) {
			return next ?? ''
		}

		/** Опрос прогона раз в 3 секунды; по завершении — перечитать подборку. */
		@ $mol_mem
		pending_watch() {
			const pending = this.pending()
			if( !pending ) return null
			this.$.$mol_state_time.now( 3000 )
			const state = this.fresh< { busy: boolean, status: string } >( `/runs/${ pending.run }` )
			if( state.busy ) return state
			$mol_wire_async( this ).pending_done( pending.kind, state.status )
			return state
		}

		pending_done( kind: string, status: string ) {
			this.pending( null )
			if( status !== 'done' ) this.pending_error( 'Анализ завершился ошибкой — подробности в консоли разработчика.' )
			this.json( this.latest_path(), null )
		}

		busy( kind: 'refresh' | 'ask' ) {
			return this.pending()?.kind === kind
		}

		refresh() {
			this.pending_error( '' )
			try {
				const meta = this.meta()
				const run = this.post< { run_id: string } >( '/runs', {
					company_id: this.company_id(), role: this.role(),
					stub: !meta.llm_configured, news_source: meta.news.up ? 'api' : 'mock',
				} )
				this.pending( { run: run.run_id, kind: 'refresh' } )
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.pending_error( error.message )
			}
		}

		ask( index: number, question: string ) {
			const item = this.item( index )!
			const latest = this.latest()!
			const context = [ item.title, ... item.what_happened, ... item.consequences, ... item.bank_view ]
				.map( c => typeof c === 'string' ? c : c.text ).join( '\n' )
			this.pending_error( '' )
			try {
				this.post( `/runs/${ latest.run_id }/ask`, { question, stub: !!latest.stub, fragment: `client:${ index }`, context } )
				this.pending( { run: latest.run_id, kind: 'ask' } )
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.pending_error( error.message )
			}
		}

	}

}
