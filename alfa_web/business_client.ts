namespace $ {

	export type $bog_agentalfa_alfa_web_business_claim = {
		text: string
		origin: 'news_fact' | 'alfa_view' | 'company_data' | 'model_inference'
		refs?: string[]
		quote?: string | null
		reasoning?: string | null
		applies?: string
		bank_facts?: { ref: string }[]
		details?: $bog_agentalfa_alfa_web_business_claim[]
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
		story_id?: string
		run_id?: string | null
		card?: { icon: string, headline: string, hint: string } | null
	}

	export type $bog_agentalfa_alfa_web_business_notification = {
		id: number
		story_id: string
		ts: string
		icon: string
		title: string
		text: string
	}

	export type $bog_agentalfa_alfa_web_business_run_state = {
		state: 'none' | 'running' | 'done' | 'error' | 'expired'
		run_id?: string
		company_id?: string
		at?: string
		story_ids?: string[]
		percent?: number
		stage?: string
		actions?: { emoji: string, text: string, detail?: string, count: number }[]
		thought?: string
		findings?: string[]
		overall?: $bog_agentalfa_alfa_web_business_claim[]
		sources?: string[]
		items?: number
		chat?: $bog_agentalfa_alfa_web_business_chat[]
	}

	export type $bog_agentalfa_alfa_web_business_chat = {
		fragment: string | null
		question: string
		answer: { text: string, claims: $bog_agentalfa_alfa_web_business_claim[] }
	}

	export type $bog_agentalfa_alfa_web_business_latest = {
		run_id: string
		role: string | null
		stub: boolean | null
		news_source: string
		digest: {
			generated_at: string
			items: $bog_agentalfa_alfa_web_business_insight_dto[]
			data_gaps: string[]
			disclaimer: string
		}
		chat: $bog_agentalfa_alfa_web_business_chat[]
	}

	export type $bog_agentalfa_alfa_web_business_company = {
		id: string
		name: string
		okved: string
		products: string[]
	}

	export type $bog_agentalfa_alfa_web_business_source = {
		ref: string
		title?: string
		source?: string
		source_type?: string
		url?: string
		published_at?: string
	}

	export type $bog_agentalfa_alfa_web_business_role = { id: string, title: string, for: string, hint: string }

	// значки происхождения: цвет + простая иконка, без текста (расшифровка — в легенде над статьёй)
	export const $bog_agentalfa_alfa_web_business_kind_titles: Record< string, string > = {
		news: 'Новость', bank: 'Позиция Альфа-Банка', company: 'Ваши данные', ai: 'Вывод AI', source: 'Ссылка на источник новости',
	}

	// какие источники использованы в утверждении: по ссылкам (в том числе в шагах вывода) и фактам банка; нет ссылок — вывод ИИ
	export function $bog_agentalfa_alfa_web_business_kinds( claim: $bog_agentalfa_alfa_web_business_claim ): string[] {
		const refs = [ ... claim.refs ?? [], ... ( claim.bank_facts ?? [] ).map( f => f.ref ), ... ( claim.details ?? [] ).flatMap( d => d.refs ?? [] ) ]
		const kinds = new Set< string >()
		if( claim.origin === 'alfa_view' ) kinds.add( 'bank' )
		if( claim.origin === 'company_data' ) kinds.add( 'company' )
		if( claim.origin === 'news_fact' ) kinds.add( 'news' )
		for( const ref of refs ) {
			if( ref.startsWith( 'article:' ) || ref.startsWith( 'web:' ) ) kinds.add( 'news' )
			else if( ref.startsWith( 'alfa:' ) ) kinds.add( 'bank' )
			else if( ref.startsWith( 'company:' ) ) kinds.add( 'company' )
		}
		return kinds.size ? [ ... kinds ] : [ 'ai' ]
	}

	// пользователю не показываем технические обозначения источников (article:12#chunk:3 и т. п.)
	export function $bog_agentalfa_alfa_web_business_clean( text: string ): string {
		return text.replace( /\s*\(?\s*\b(?:article|web|alfa|company|macro):[^\s,;)\]]+\s*\)?/g, '' ).replace( /\s+([.,;:!?])/g, '$1' ).trim()
	}

	// источники утверждения для чипов: новость (ссылка на страницу, если известна) и материал Альфа-Банка (всплывающее окно) — по одному на документ
	export function $bog_agentalfa_alfa_web_business_ref_keys( sources: { ref: string, url?: string }[], refs: readonly string[] = [] ): string[] {
		const keys: string[] = []
		const docs = new Set< string >()
		for( const ref of refs ) {
			const base = ref.split( '#' )[ 0 ]
			if( ref.startsWith( 'alfa:' ) ) {
				if( docs.has( base ) ) continue
				docs.add( base )
				keys.push( `a:${ ref }` )
			} else if( ( ref.startsWith( 'article:' ) || ref.startsWith( 'web:' ) ) && sources.some( s => s.ref === base && s.url ) && !keys.includes( `n:${ base }` ) ) {
				keys.push( `n:${ base }` )
			}
		}
		return keys
	}

	// ответы модели приходят с разметкой: $mol_text понимает **жирный**, //курсив// и списки; приводим к его синтаксису привычные __жирный__ и *курсив*
	export function $bog_agentalfa_alfa_web_business_md( text: string ): string {
		return $bog_agentalfa_alfa_web_business_clean( text )
			.replace( /__(.+?)__/g, '**$1**' )
			.replace( /(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)/g, '//$1//' )
	}

	// все источники, использованные в анализе: основные, ссылки утверждений, шагов вывода и фактов банка (без #фрагмента)
	export function $bog_agentalfa_alfa_web_business_item_refs( item: $bog_agentalfa_alfa_web_business_insight_dto ): string[] {
		const claims = [ ... item.what_happened, ... item.why_it_matters, ... item.consequences, ... item.consequences.flatMap( c => c.details ?? [] ) ]
		const refs = [ ... item.sources, ... item.basis, ... claims.flatMap( c => [ ... c.refs ?? [], ... ( c.bank_facts ?? [] ).map( f => f.ref ) ] ) ]
		return [ ... new Set( refs.map( ref => ref.split( '#' )[ 0 ] ) ) ]
	}

	// ссылка на страницу первоисточника новости по ссылкам утверждения (article:12#chunk:3 → article:12)
	export function $bog_agentalfa_alfa_web_business_url( sources: { ref: string, url?: string }[], refs: string[] = [] ): string {
		for( const ref of refs ) {
			const found = sources.find( source => source.ref === ref.split( '#' )[ 0 ] && source.url )
			if( found ) return found.url!
		}
		return ''
	}

	export const $bog_agentalfa_alfa_web_business_origins: Record< string, [ string, string ] > = {
		news_fact: [ 'Новость', 'news' ],
		alfa_view: [ 'Альфа-Банк', 'bank' ],
		company_data: [ 'Ваши данные', 'co' ],
		model_inference: [ 'Вывод AI', 'ai' ],
	}

	// пользователю показывается только «Очень важно» (без числа и других градаций)
	export function $bog_agentalfa_alfa_web_business_level( importance: number ): [ string, string ] {
		if( importance >= 0.7 ) return [ 'Очень важно', 'hi' ]
		if( importance >= 0.5 ) return [ '', 'mid' ]
		return [ '', 'lo' ]
	}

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
		company_id( next?: string ) {
			if( next !== undefined ) this.$.$mol_state_arg.value( 'client_company', null )
			const stored = this.$.$mol_state_local.value( 'bog_agentalfa_alfa_web_business_company', next ) as string | null
			const wanted = this.$.$mol_state_arg.value( 'client_company' ) ?? stored
			const list = this.companies()
			return list.some( c => c.id === wanted ) ? wanted! : list[ 0 ]?.id ?? ''
		}

		company() {
			return this.companies().find( c => c.id === this.company_id() ) ?? null
		}

		// фиксированный набор ролей одинаков для всех компаний (GET /roles)
		roles() {
			return this.json< $bog_agentalfa_alfa_web_business_role[] >( '/roles' )
		}

		role_info( id = this.role() ) {
			return this.roles().find( r => r.id === id ) ?? this.roles().find( r => r.id === 'other' )!
		}

		// уведомления компании о самых важных сюжетах; «прочитанные» хранятся в браузере пользователя
		@ $mol_mem
		notifications() {
			if( !this.company_id() ) return [] as $bog_agentalfa_alfa_web_business_notification[]
			try {
				return this.api().live< $bog_agentalfa_alfa_web_business_notification[] >( `/client/${ encodeURIComponent( this.company_id() ) }/notifications` )
			} catch( error ) {
				$mol_fail_catch( error )
				return [] as $bog_agentalfa_alfa_web_business_notification[]
			}
		}

		@ $mol_mem
		seen( next?: number[] ) {
			const key = `bog_agentalfa_alfa_web_business_seen_${ this.company_id() }`
			if( next !== undefined ) try { this.$.$mol_dom_context.localStorage.setItem( key, JSON.stringify( next ) ) } catch {}
			try { return JSON.parse( this.$.$mol_dom_context.localStorage.getItem( key ) ?? '[]' ) as number[] } catch { return next ?? [] }
		}

		unread() {
			const seen = new Set( this.seen() )
			return this.notifications().filter( n => !seen.has( n.id ) ).length
		}

		// подсказки-туториал: «больше не показывать» отключает их везде
		@ $mol_mem
		hints_off( next?: boolean ) {
			const key = 'bog_agentalfa_alfa_web_business_hints_off'
			if( next !== undefined ) try { this.$.$mol_dom_context.localStorage.setItem( key, next ? '1' : '' ) } catch {}
			try { return !!this.$.$mol_dom_context.localStorage.getItem( key ) } catch { return !!next }
		}

		// вход после регистрации новой компании: роль — «Другая роль» (общая аналитика), её можно сменить кнопкой «Сменить роль»
		enter( company: string ) {
			this.api().reload( '/companies' )
			this.company_id( company )
			this.role( 'other' )
			this.logged( true )
			this.$.$mol_state_arg.go( { client_auth: null } )
		}

		// окно «Моя компания»
		@ $mol_mem
		profile_open( next?: boolean ) {
			return next ?? false
		}

		// открытый во всплывающем окне материал Альфа-Банка (alfa:<документ>#<абзац>)
		@ $mol_mem
		kb_ref( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		logged( next?: boolean ) {
			return this.$.$mol_state_local.value( 'bog_agentalfa_alfa_web_business_logged', next === undefined ? undefined : next ? '1' : null ) === '1'
		}

		@ $mol_mem
		role( next?: string ) {
			const stored = this.$.$mol_state_local.value( 'bog_agentalfa_alfa_web_business_role', next ) as string | null
			return this.roles().some( r => r.id === stored ) ? stored! : 'other'
		}

		latest_path() {
			return `/client/${ encodeURIComponent( this.company_id() ) }/latest`
		}

		// подборку готовит фоновая обработка: пока её нет (404), пользователь ждёт; страница перечитывает её сама, не мигая (живые данные меняются только при изменении ответа)
		@ $mol_mem
		latest() {
			if( !this.company_id() ) return null
			try {
				return this.api().live< $bog_agentalfa_alfa_web_business_latest >( this.latest_path() )
			} catch( error ) {
				$mol_fail_catch( error )
				return null
			}
		}

		// заход на сайт: чем активнее пользователи компании, тем раньше фоновая обработка готовит её новости
		@ $mol_mem_key
		visit( company: string ) {
			try {
				this.post( '/pipeline/visit', { company_id: company } )
			} catch( error ) {
				$mol_fail_catch( error )
			}
			return true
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

		// анонимный идентификатор пользователя в этом браузере: по нему действует правило «один agent run на пользователя»
		user_id() {
			const key = 'bog_agentalfa_alfa_web_business_user'
			try {
				const storage = this.$.$mol_dom_context.localStorage
				let id = storage.getItem( key )
				if( !id ) storage.setItem( key, id = Math.random().toString( 36 ).slice( 2 ) + Date.now().toString( 36 ) )
				return id
			} catch {
				return 'anonymous-' + this.company_id()
			}
		}

		my_run_path() {
			return `/client/user/${ encodeURIComponent( this.user_id() ) }/run`
		}

		// последний agent run пользователя (живые данные: без мигания)
		@ $mol_mem
		my_run() {
			try {
				return this.api().live< $bog_agentalfa_alfa_web_business_run_state >( this.my_run_path() )
			} catch( error ) {
				$mol_fail_catch( error )
				return { state: 'none' } as $bog_agentalfa_alfa_web_business_run_state
			}
		}

		// открытый agent run (страница #!client_run=<id>)
		run_id() {
			return this.$.$mol_state_arg.value( 'client_run' ) ?? ''
		}

		run( id: string ) {
			try {
				return this.api().live< $bog_agentalfa_alfa_web_business_run_state >( `/client/run/${ encodeURIComponent( id ) }` )
			} catch( error ) {
				$mol_fail_catch( error )
				return { state: 'none' } as $bog_agentalfa_alfa_web_business_run_state
			}
		}

		// глубокий анализ: запускает agent run (один на пользователя; потолок агентов проверяет сервер)
		// старт agent run (после подтверждения на странице агента); переходит на страницу прогона с постоянной ссылкой
		deep_start() {
			this.pending_error( '' )
			try {
				const res = this.post< { run_id: string } >( `/client/${ encodeURIComponent( this.company_id() ) }/deep`, { role: this.role(), user_id: this.user_id() } )
				this.api().refresh( this.my_run_path() )
				this.$.$mol_state_arg.go( { client_run: res.run_id, client_news: null } )
				return
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.pending_error( error.message )
			}
			this.api().refresh( this.my_run_path() )
		}

		ask_deep( question: string ) {
			const run = this.run( this.run_id() )
			const context = ( run.overall ?? [] ).map( c => c.text ).join( '\n' )
			this.pending_error( '' )
			try {
				this.post( `/runs/${ run.run_id }/ask`, { question, stub: !this.meta().llm_configured, fragment: 'client:deep', context, role: this.role() } )
				this.pending( { run: run.run_id!, kind: 'ask', question, fragment: 'client:deep' } )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.pending_error( error.message )
			}
		}

		@ $mol_mem_key
		sources( index: number ) {
			if( index < 0 ) {                                           // совокупный анализ глубокого дайджеста
				const refs = this.run( this.run_id() ).sources ?? []
				if( !refs.length ) return [] as $bog_agentalfa_alfa_web_business_source[]
				return this.json< $bog_agentalfa_alfa_web_business_source[] >( `/client/sources?refs=${ encodeURIComponent( refs.join( ',' ) ) }&src=api` )
			}
			const item = this.item( index )
			const latest = this.latest()
			if( !item || !latest ) return [] as $bog_agentalfa_alfa_web_business_source[]
			const refs = encodeURIComponent( $bog_agentalfa_alfa_web_business_item_refs( item ).filter( ref => ref.startsWith( 'article:' ) || ref.startsWith( 'web:' ) ).join( ',' ) )
			return this.json< $bog_agentalfa_alfa_web_business_source[] >( `/client/sources?refs=${ refs }&src=${ latest.news_source }` )
		}

		fragment( index: number ) {
			return `client:${ this.item( index )?.story_id ?? index }`
		}

		thread( index: number ) {
			return ( this.latest()?.chat ?? [] ).filter( entry => entry.fragment === this.fragment( index ) )
		}

		feedback( index: number, kind: string ) {
			const item = this.item( index )!
			const latest = this.latest()
			this.post( '/feedback', {
				company_id: this.company_id(), kind, item_title: item.title,
				run_id: item.run_id ?? latest?.run_id ?? null, user_role: this.role(), sources: item.sources,
			} )
			this.api().reload( this.feedback_path() )
		}

		@ $mol_mem
		pending( next?: { run: string, kind: 'ask', question: string, fragment: string } | null ) {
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
			$mol_wire_async( this ).pending_done( pending.kind, state.status )
			return state
		}

		pending_done( kind: string, status: string ) {
			this.pending( null )
			if( status !== 'done' ) this.pending_error( 'Анализ завершился ошибкой — подробности в консоли разработчика.' )
			this.api().refresh( this.latest_path() )
			const run = this.run_id()
			if( run && run !== 'new' ) this.api().refresh( `/client/run/${ encodeURIComponent( run ) }` )
		}

		busy( kind: 'ask' ) {
			return this.pending()?.kind === kind
		}

		ask( index: number, question: string ) {
			const item = this.item( index )!
			const run = item.run_id ?? this.latest()!.run_id
			const context = [ item.title, ... item.what_happened, ... item.consequences, ... item.bank_view ]
				.map( c => typeof c === 'string' ? c : c.text ).join( '\n' )
			this.pending_error( '' )
			try {
				this.post( `/runs/${ run }/ask`, { question, stub: !this.meta().llm_configured, fragment: this.fragment( index ), context, role: this.role() } )
				this.pending( { run, kind: 'ask', question, fragment: this.fragment( index ) } )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.pending_error( error.message )
			}
		}

	}

}
