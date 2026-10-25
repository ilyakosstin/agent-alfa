namespace $ {

	export type $bog_agentalfa_alfa_web_business_claim = {
		text: string
		origin: 'news_fact' | 'alfa_view' | 'company_data' | 'model_inference'
		quote: string | null
		reasoning: string | null
	}

	export type $bog_agentalfa_alfa_web_business_insight_dto = {
		title: string
		importance: number
		what_happened: $bog_agentalfa_alfa_web_business_claim[]
		why_it_matters: $bog_agentalfa_alfa_web_business_claim[]
		consequences: $bog_agentalfa_alfa_web_business_claim[]
		bank_view: $bog_agentalfa_alfa_web_business_claim[]
		no_bank_view: boolean
		actions: string[]
		sources: string[]
		basis: string[]
	}

	export type $bog_agentalfa_alfa_web_business_chat = {
		fragment: string | null
		question: string
		answer: { text: string, claims: $bog_agentalfa_alfa_web_business_claim[] }
	}

	export type $bog_agentalfa_alfa_web_business_entry = {
		key: string
		item_id: number | null
		title: string
		importance: number
		level: 'high' | 'mid' | 'low'
		direction: string | null
		status: string
		deep: boolean
		missing: string[]
		insight: $bog_agentalfa_alfa_web_business_insight_dto
		run_id: string | null
		updated: string | null
		notified: boolean
	}

	export type $bog_agentalfa_alfa_web_business_feed_dto = {
		source: 'pipeline' | 'digest' | 'empty'
		items: $bog_agentalfa_alfa_web_business_entry[]
		chat: ( $bog_agentalfa_alfa_web_business_chat & { run_id: string } )[]
		notifications: { id: number, title: string, reason: string, ts: string }[]
		news_source: string
		pipeline: { enabled: boolean, state: string, last_cycle: { finished: string | null, started: string } | null }
	}

	export type $bog_agentalfa_alfa_web_business_role = {
		role: string
		name: string
		description: string
		preset: string
	}

	export type $bog_agentalfa_alfa_web_business_company = {
		id: string
		login: string
		name: string
		description: string
		okved: string
		products: string[]
		users: $bog_agentalfa_alfa_web_business_role[]
	}

	export type $bog_agentalfa_alfa_web_business_session = {
		login: string
		company_id: string
		role: string
	}

	export type $bog_agentalfa_alfa_web_business_source = {
		ref: string
		title?: string
		source?: string
		source_type?: string
		url?: string
		published_at?: string
	}

	export const $bog_agentalfa_alfa_web_business_roles: Record< string, string > = {
		owner: 'Собственник',
		ceo: 'Генеральный директор',
		cfo: 'Финансовый директор',
		treasurer: 'Казначей',
		accountant: 'Главный бухгалтер',
		other: 'Сотрудник',
	}

	export const $bog_agentalfa_alfa_web_business_origins: Record< string, [ string, string ] > = {
		news_fact: [ 'Новость', 'news' ],
		alfa_view: [ 'Альфа-Банк', 'bank' ],
		company_data: [ 'Ваши данные', 'co' ],
		model_inference: [ 'Вывод AI', 'ai' ],
	}

	export function $bog_agentalfa_alfa_web_business_level( importance: number ): [ string, string ] {
		if( importance >= 0.7 ) return [ 'Высокая важность', 'hi' ]
		if( importance >= 0.5 ) return [ 'Средняя важность', 'mid' ]
		return [ 'Фон', 'lo' ]
	}

	/** «сегодня в 14:05», «24.10 в 09:30» — без секунд и года. */
	export function $bog_agentalfa_alfa_web_business_when( iso: string ) {
		const d = new Date( iso )
		if( Number.isNaN( d.getTime() ) ) return iso
		const time = d.toLocaleTimeString( 'ru-RU', { hour: '2-digit', minute: '2-digit' } )
		const today = new Date().toDateString() === d.toDateString()
		return today ? `сегодня в ${ time }` : `${ d.toLocaleDateString( 'ru-RU', { day: '2-digit', month: '2-digit' } ) } в ${ time }`
	}

	export function $bog_agentalfa_alfa_web_business_offer( item: $bog_agentalfa_alfa_web_business_insight_dto ) {
		const text = [ item.title, ... item.actions, ... item.consequences.map( c => c.text ) ].join( ' ' ).toLowerCase()
		if( /ставк|кредит|лизинг|рефинанс/.test( text ) ) return { title: 'Кредит с фиксированной ставкой', text: 'Обсудить с менеджером фиксацию ставки или рефинансирование текущего долга.' }
		if( /курс|юан|доллар|валют|пошлин|импорт|экспорт|вэд/.test( text ) ) return { title: 'Валютный контроль и хеджирование', text: 'Подобрать инструменты защиты от колебаний курса и сопровождение ВЭД.' }
		if( /госзак|тендер|гарант|контракт/.test( text ) ) return { title: 'Банковская гарантия', text: 'Оформить гарантию для участия в торгах и исполнения контрактов.' }
		if( /депозит|ликвидн|остат/.test( text ) ) return { title: 'Депозит для бизнеса', text: 'Разместить временно свободные средства под фиксированную ставку.' }
		return { title: 'Персональный менеджер', text: 'Обсудить последствия события для компании с менеджером банка.' }
	}

	/** Клиент экрана «Альфа-Бизнес»: сессия (логин компании + роль, без пароля), лента из фоновой обработки, глубокий анализ, вопросы, отзывы. */
	export class $bog_agentalfa_alfa_web_business_client extends $mol_object {

		api() {
			return null as any as $bog_agentalfa_alfa_web_api
		}

		json< Result = any >( path: string ): Result {
			return this.api().json< Result >( path )
		}

		fresh< Result = any >( path: string ): Result {
			return this.api().fresh< Result >( path )
		}

		post< Result = any >( path: string, body: unknown ): Result {
			return this.api().post< Result >( path, body )
		}

		meta() {
			return this.json< { llm_configured: boolean, news: { up: boolean } } >( '/meta' )
		}

		companies() {
			return this.json< $bog_agentalfa_alfa_web_business_company[] >( '/companies' )
		}

		@ $mol_mem
		session( next?: $bog_agentalfa_alfa_web_business_session | null ) {
			return this.$.$mol_state_local.value( 'bog_agentalfa_alfa_web_business_session', next ) as $bog_agentalfa_alfa_web_business_session | null
		}

		/** Вход: логин → компания и её роли; роль выбирается вторым шагом (`enter`). */
		login( login: string ) {
			return this.post< { id: string, login: string, name: string, roles: { key: string, title: string, description: string }[] } >( '/auth/login', { login } )
		}

		enter( login: string, company_id: string, role: string ) {
			this.api().reload( '/companies' )
			this.session( { login, company_id, role } )
			this.$.$mol_state_arg.go( {} )
		}

		logout() {
			this.session( null )
			this.$.$mol_state_arg.go( {} )
		}

		company_id() {
			const id = this.session()?.company_id ?? ''
			return this.companies().some( c => c.id === id ) ? id : ''
		}

		company() {
			return this.companies().find( c => c.id === this.company_id() ) ?? null
		}

		roles() {
			return this.company()?.users ?? []
		}

		role( next?: string ) {
			const session = this.session()
			if( next !== undefined && session ) this.session( { ... session, role: next } )
			const roles = this.roles().map( r => r.role )
			const role = this.session()?.role ?? ''
			return roles.includes( role ) ? role : roles[ 0 ] ?? ''
		}

		role_title() {
			return this.roles().find( r => r.role === this.role() )?.name ?? ''
		}

		feed_path() {
			return `/client/${ encodeURIComponent( this.company_id() ) }/feed?role=${ encodeURIComponent( this.role() ) }`
		}

		/** Лента из фоновой обработки; обновляется сама (глубокий анализ и новые циклы приходят без перезагрузки). */
		feed() {
			if( !this.company_id() ) return null
			try {
				return this.api().live< $bog_agentalfa_alfa_web_business_feed_dto >( this.feed_path() )
			} catch( error ) {
				$mol_fail_catch( error )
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
		entries() {
			const hidden = this.hidden()
			return ( this.feed()?.items ?? [] ).filter( entry => !hidden.has( entry.insight.title ) )
		}

		entry( index: number ) {
			return this.entries()[ index ] ?? null
		}

		items() {
			return this.entries().map( entry => ( { ... entry.insight, importance: entry.importance } ) )
		}

		item( index: number ) {
			return this.items()[ index ] ?? null
		}

		@ $mol_mem_key
		sources( index: number ) {
			const item = this.item( index )
			if( !item?.sources.length ) return [] as $bog_agentalfa_alfa_web_business_source[]
			const refs = encodeURIComponent( item.sources.join( ',' ) )
			return this.json< $bog_agentalfa_alfa_web_business_source[] >( `/client/sources?refs=${ refs }&src=${ this.feed()?.news_source ?? 'api' }` )
		}

		thread( index: number ) {
			const entry = this.entry( index )
			if( !entry ) return []
			return ( this.feed()?.chat ?? [] ).filter( c => c.run_id === entry.run_id && c.fragment === `client:${ entry.key }` )
		}

		feedback( index: number, kind: string ) {
			const entry = this.entry( index )!
			this.post( '/feedback', {
				company_id: this.company_id(), kind, item_title: entry.insight.title,
				run_id: entry.run_id, user_role: this.role(), sources: entry.insight.sources,
			} )
			this.api().reload( this.feedback_path() )
		}

		/** Фоновая обработка сейчас идёт (новый цикл или глубокий анализ какого-то сюжета). */
		working() {
			const feed = this.feed()
			return feed?.pipeline.state === 'running' || !!feed?.items.some( entry => entry.status === 'deep_running' )
		}

		deep_running( index?: number ) {
			if( index === undefined ) return !!this.feed()?.items.some( entry => entry.status === 'deep_running' )
			return this.entry( index )?.status === 'deep_running'
		}

		@ $mol_mem
		pending( next?: { run: string, kind: 'ask' } | null ) {
			return next ?? null
		}

		@ $mol_mem
		pending_error( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		pending_watch() {
			const pending = this.pending()
			if( !pending ) return null
			this.$.$mol_state_time.now( 3000 )
			const state = this.fresh< { busy: boolean, status: string } >( `/runs/${ pending.run }` )
			if( state.busy ) return state
			$mol_wire_async( this ).pending_done( state.status )
			return state
		}

		pending_done( status: string ) {
			this.pending( null )
			if( status !== 'done' ) this.pending_error( 'Не удалось получить ответ — подробности в консоли разработчика.' )
			this.api().refresh( this.feed_path() )
		}

		busy( kind: 'ask' ) {
			return this.pending()?.kind === kind
		}

		guard( action: () => void ) {
			this.pending_error( '' )
			try {
				action()
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.pending_error( error.message )
			}
		}

		/** Новые события: внеочередной цикл фоновой обработки для этой компании. */
		refresh() {
			this.guard( () => {
				this.post( '/pipeline/run', { companies: [ this.company_id() ] } )
				this.api().refresh( this.feed_path() )
			} )
		}

		/** Глубокий анализ: готовый быстрый разбор дорабатывает полный агент (возможности, связи с другими новостями). index не задан — по всем. */
		deep( index?: number ) {
			this.guard( () => {
				const ids = index === undefined
					? this.entries().filter( e => e.item_id !== null && !e.deep ).map( e => e.item_id! ).slice( 0, 5 )
					: [ this.entry( index )!.item_id! ]
				if( !ids.length ) throw new Error( 'Все события уже разобраны подробно.' )
				this.post( '/pipeline/deep', { company_id: this.company_id(), item_ids: ids, role: this.role(), stub: !this.meta().llm_configured } )
				this.api().refresh( this.feed_path() )
			} )
		}

		ask( index: number, question: string ) {
			const entry = this.entry( index )!
			const item = entry.insight
			const context = [ item.title, ... item.what_happened, ... item.consequences, ... item.bank_view ]
				.map( c => typeof c === 'string' ? c : c.text ).join( '\n' )
			this.guard( () => {
				this.post( `/runs/${ entry.run_id }/ask`, { question, stub: !this.meta().llm_configured, fragment: `client:${ entry.key }`, context } )
				this.pending( { run: entry.run_id!, kind: 'ask' } )
			} )
		}

	}

}
