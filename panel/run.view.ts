namespace $.$$ {

	export class $bog_agentalfa_panel_run extends $.$bog_agentalfa_panel_run {

		detail() {
			return this.api().run( this.id() )
		}

		run_meta() {
			return this.detail().run
		}

		override news_src() {
			return this.run_meta().settings?.news_source ?? 'mock'
		}

		override view( next?: string ) {
			return this.$.$mol_state_arg.value( 'view', next === 'digest' ? null : next ) || 'digest'
		}

		override host() {
			return this as any
		}

		override company_name() {
			return this.api().company_name( this.run_meta().company_id )
		}

		@ $mol_mem
		events( next?: $bog_agentalfa_panel_dto_event[] ): $bog_agentalfa_panel_dto_event[] {
			return next ?? []
		}

		@ $mol_mem
		session( next?: { from: number } ) {
			return next ?? { from: 0 }
		}

		@ $mol_mem
		live_status( next?: string | null ) {
			return next ?? null
		}

		@ $mol_mem
		pending( next?: { question: string, fragment?: string } | null ) {
			return next ?? null
		}

		@ $mol_mem
		stream() {
			const { from } = this.session()
			const id = this.id()
			return $bog_agentalfa_panel_stream.open( this.api().events_uri( id, from ), event => {
				const prev = this.events()
				if( !prev.some( e => e.i === event.i ) ) this.events( [ ... prev, event ] )
				if( event.kind === 'status' ) {
					this.live_status( event.data?.status ?? 'done' )
					this.pending( null )
					this.api().reload( `/runs/${ id }` )
					this.api().reload( '/runs' )
				}
			} )
		}

		override auto() {
			this.stream()
		}

		status() {
			const d = this.detail()
			return this.live_status() ?? ( d.busy ? 'running' : d.status )
		}

		override running() {
			return this.status() === 'running'
		}

		ask( question: string, stub?: boolean, max_tokens?: number, fragment?: string, context?: string ) {
			const res = this.api().post< { events_from: number } >( `/runs/${ this.id() }/ask`, {
				question, stub: stub ?? this.default_stub(), max_tokens, fragment, context,
			} )
			this.pending( { question, fragment } )
			this.live_status( 'running' )
			this.session( { from: res.events_from } )
		}

		thread( fragment: string ) {
			return this.detail().chat.filter( m => m.fragment === fragment )
		}

		default_stub() {
			return this.run_meta().stub ?? !this.api().meta().llm_configured
		}

		override llm_configured() {
			return this.api().meta().llm_configured
		}

		@ $mol_mem
		override chat_stub( next?: boolean ) {
			return next ?? this.default_stub()
		}

		override files() {
			const have = this.detail().files
			return [ 'digest.md', 'digest.json', 'trace.jsonl', 'agent.log' ].filter( f => have.includes( f ) ).map( f => this.File( f ) )
		}

		override file_uri( name: string ) {
			return this.api().file_uri( this.id(), name )
		}

		override file_title( name: string ) {
			return `⬇ ${ name }`
		}

		@ $mol_mem
		override badges() {
			const r = this.run_meta()
			const s = r.settings ?? {}
			const status = this.status()
			const list: [ string, string ][] = [
				[ r.role ? $bog_agentalfa_panel_roles[ r.role ] ?? r.role : 'роль не указана', '' ],
				[ r.view ?? '', '' ],
				[ `AI: ${ r.stub ? 'заглушка' : s.model_id || 'LLM' }`, r.stub ? 'warn' : 'ai' ],
				... s.alfa_source && s.alfa_source !== 'mock' ? [ [ `Альфа: ${ s.alfa_source }`, 'bank' ] as [ string, string ] ] : [],
				... s.news_source === 'api' ? [ [ 'новости: news_parser', 'news' ] as [ string, string ] ] : [],
				... !r.stub && s.max_tokens != null ? [ [ `max_tokens ${ s.max_tokens || '—' }`, '' ] as [ string, string ] ] : [],
				... s.max_tool_calls ? [ [ `вызовов ≤ ${ s.max_tool_calls }`, '' ] as [ string, string ] ] : [],
				[ status === 'running' ? 'работает…' : status, status === 'done' ? 'co' : status === 'error' ? 'warn' : 'ai' ],
				[ this.id(), 'id' ],
			]
			return list.filter( ( [ text ] ) => text ).map( ( [ text, tone ] ) => this.Badge( [ text, tone ] ) )
		}

		override badge_text( key: [ string, string ] ) {
			return key[ 0 ]
		}

		override badge_tone( key: [ string, string ] ) {
			return key[ 1 ]
		}

		override question_text() {
			return `Вопрос: ${ this.run_meta().question }`
		}

		rows_live() {
			return this.events().filter( e => e.kind !== 'status' && e.kind !== 'log' )
		}

		override now_title() {
			const last = this.rows_live().at( -1 )
			return last ? $bog_agentalfa_panel_event_title( last ) : 'Запуск агента…'
		}

		tool_events() {
			return this.rows_live().filter( e => e.kind === 'tool' )
		}

		override stat_steps() {
			return String( this.rows_live().filter( e => e.kind === 'step' ).length )
		}

		override stat_tools() {
			return String( this.tool_events().length )
		}

		override stat_refs() {
			return String( new Set( this.tool_events().flatMap( e => e.data.result_ids as string[] ) ).size )
		}

		override now_thought() {
			const t = [ ... this.rows_live() ].reverse().find( e => e.kind === 'thinking' || e.kind === 'model_text' )
			return t ? $bog_agentalfa_panel_clip( t.data.text, 420 ) : ''
		}

		override now_snips() {
			const snips: string[] = this.tool_events().at( -1 )?.data.snippets ?? []
			return snips.length ? [ 'Сейчас в работе:', '', ... snips.slice( 0, 3 ).map( s => `- ${ $bog_agentalfa_panel_clip( s.replace( /\n+/g, ' ' ), 160 ) }` ) ].join( '\n' ) : ''
		}

		partial() {
			return this.detail().partial!
		}

		override partial_error() {
			return this.partial().error
		}

		override partial_usage() {
			const u = this.partial().usage
			return `Вызовов инструментов: ${ u.tool_calls } · отказов самопроверки: ${ u.output_retries }.`
		}

		override retry_arg() {
			return { section: 'launch', preset: this.run_meta().company_id, run: null }
		}

		/** Без черновика и сырого ответа их блоки не показываются (прогон упал до первого ответа модели). */
		override partial_rows() {
			const p = this.partial()
			return super.partial_rows().filter( ( view: $mol_view ) => !(
				( !p.draft && ( view === this.Draft() || view === this.Draft_note() ) ) || ( !p.raw_output && view === this.Raw_output() )
			) )
		}

		override draft() {
			return this.partial().draft as any
		}

		override draft_note() {
			const p = this.partial()
			return [
				'### Черновик ответа модели — не прошёл проверку',
				'',
				'Цитаты и ссылки в нём не подтверждены, важность не рассчитана. Читайте как набросок.',
				... p.draft_errors.length ? [ '', `Замечания проверки (${ p.draft_errors.length }):`, '', ... p.draft_errors.map( e => `- ${ e }` ) ] : [],
			].join( '\n' )
		}

		override raw_output() {
			return this.partial().raw_output ?? ''
		}

		override thoughts() {
			const list = this.events().filter( e => e.kind === 'thinking' || e.kind === 'model_text' ).slice( -2 )
			return list.length ? [ '### Последние рассуждения модели', '', ... list.map( e => `> ${ e.data.text.replace( /\n/g, '\n> ' ) }` ) ].join( '\n\n' ) : ''
		}

		override sources() {
			return this.partial().sources.map( ( _, i ) => this.Source( i ) )
		}

		override source_ref( i: number ) {
			return this.partial().sources[ i ].ref
		}

		override source_title( i: number ) {
			const s = this.partial().sources[ i ]
			return `${ s.title } — ${ s.source } · ${ $bog_agentalfa_panel_date( s.published_at ) }`
		}

		override source_state( i: number ) {
			return this.partial().sources[ i ].read ? 'прочитано' : 'в подборке'
		}

		override source_tone( i: number ) {
			return this.partial().sources[ i ].read ? 'co' : ''
		}

		override chat_error() {
			const events = this.events()
			const last_error = [ ... events ].reverse().find( e => e.kind === 'error' )
			const last_question = [ ... events ].reverse().find( e => e.kind === 'question' )
			return last_error && last_question && last_error.i > last_question.i ? `Не удалось ответить на вопрос: ${ last_error.msg }` : ''
		}

		override digest() {
			return this.detail().digest as any
		}

		override usage() {
			const u = this.detail().usage
			if( !u ) return []
			return [ 'requests', 'tool_calls', 'tokens', 'cost', 'output_retries' ].map( key => this.Use( key ) )
		}

		override use_value( key: string ) {
			const u = this.detail().usage!
			if( key === 'tokens' ) return `${ u.input_tokens } / ${ u.output_tokens }`
			if( key === 'cost' ) return `${ u.cost_rub_estimate } ₽`
			return String( u[ key ] ?? '—' )
		}

		override use_title( key: string ) {
			return ( {
				requests: 'запросов к модели', tool_calls: 'вызовов инструментов', tokens: 'токены вх/исх',
				cost: '≈ стоимость', output_retries: 'повторов самопроверки',
			} as Record< string, string > )[ key ]
		}

		chat_entries() {
			return this.detail().chat.filter( m => !m.fragment )
		}

		override messages() {
			const pending = this.pending()
			return [
				... this.chat_entries().map( ( _, i ) => this.Message( i ) ),
				... pending && !pending.fragment ? [ this.Pending() ] : [],
			]
		}

		override message_question( i: number ) {
			return this.chat_entries()[ i ].question
		}

		override message_answer( i: number ) {
			return this.chat_entries()[ i ].answer as any
		}

		override pending_question() {
			return this.pending()?.question ?? ''
		}

		override chat_enabled() {
			return !this.running()
		}

		override chat_send_enabled() {
			return this.chat_enabled() && Boolean( this.chat_query().trim() )
		}

		override chat_submit() {
			const question = this.chat_query().trim()
			if( !question || !this.chat_enabled() ) return
			this.chat_fail( '' )
			$mol_wire_async( this ).chat_send( question )
		}

		chat_send( question: string ) {
			try {
				const tokens = this.chat_tokens()
				this.ask( question, this.chat_stub(), Number.isNaN( tokens ) ? undefined : tokens )
				this.chat_query( '' )
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.chat_fail( error.message )
			}
		}

		override main_body() {
			const d = this.detail()
			const running = this.running()
			const status = this.status()
			const show = new Set< $mol_view >( [
				this.Badges(),
				... this.run_meta().question ? [ this.Question() ] : [],
				... running ? [ this.Now() ] : [],
				... !d.digest && !running && d.partial ? [ this.Partial() ] : [],
				... !d.digest && !running && !d.partial && status === 'error' ? [ this.Failed() ] : [],
				... d.digest && !running && this.chat_error() ? [ this.Chat_error() ] : [],
				... d.digest ? [ this.View(), this.view() === 'paper' ? this.Paper() : this.Digest(), this.Usage(), this.Chat() ] : [],
			] )
			return super.main_body().filter( view => show.has( view ) )
		}

	}

}
