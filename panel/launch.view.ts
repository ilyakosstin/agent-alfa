namespace $.$$ {

	export class $bog_agentalfa_panel_launch extends $.$bog_agentalfa_panel_launch {

		meta() {
			return this.api().meta()
		}

		@ $mol_mem
		override company_dict() {
			return Object.fromEntries( this.api().companies().map( c => [ c.id, `${ c.name } (${ c.id })` ] ) )
		}

		@ $mol_mem
		override company( next?: string ) {
			const preset = this.$.$mol_state_arg.value( 'preset' )
			return next ?? preset ?? this.api().companies()[ 0 ]?.id ?? ''
		}

		override role_dict() {
			const users = this.api().companies().find( c => c.id === this.company() )?.users ?? []
			return {
				'': 'Не указана',
				... Object.fromEntries( this.meta().roles.map( role => [
					role, `${ $bog_agentalfa_panel_roles[ role ] ?? role }${ users.some( u => u.role === role ) ? ' — есть в компании' : '' }`,
				] ) ),
			}
		}

		override view_dict() {
			return Object.fromEntries( this.meta().views.map( view => [ view, $bog_agentalfa_panel_views[ view ] ?? view ] ) )
		}

		@ $mol_mem
		override view( next?: string ) {
			return next ?? this.meta().default_view
		}

		@ $mol_mem
		override ai( next?: string ) {
			return next ?? ( this.meta().llm_configured ? 'llm' : 'stub' )
		}

		override ai_enabled( id: string ) {
			return id === 'stub' || this.meta().llm_configured
		}

		stub() {
			return this.ai() === 'stub'
		}

		@ $mol_mem
		override news( next?: string ) {
			return next ?? this.meta().news.default
		}

		override news_enabled( id: string ) {
			return id === 'mock' || this.meta().news.up
		}

		override news_hint() {
			const n = this.meta().news
			const where = `${ n.host }:${ n.port }`
			const state = n.up ? `news_parser доступен: ${ where }` : `news_parser недоступен по ${ where } (адрес — news.api в config.yaml)`
			return this.news() === 'api' ? `${ state }. «Сейчас» = системное время, окно — news.api.window_days.` : state
		}

		@ $mol_mem
		override alfa( next?: string ) {
			return next ?? this.meta().settings.alfa_source
		}

		override alfa_enabled( id: string ) {
			const meta = this.meta()
			if( id.startsWith( 'rag' ) ) return meta.rag_available
			if( id === 'real' || id === 'both' ) return meta.real_alfa_available
			return true
		}

		override alfa_hint() {
			if( !this.meta().rag_available ) return 'RAG недоступен: нет индекса ../rag/index или не установлен alfa-rag'
			if( this.alfa() === 'rag' ) return 'Поиск по базе тоже использует LLM: переформулировка и реранкинг, ~14 с и ~0,07 ₽ за запрос.'
			if( this.alfa() === 'rag_bm25' ) return 'BM25 + векторы, без LLM: ~20 мс на запрос.'
			return ''
		}

		override model_default() {
			return this.meta().settings.model_id
		}

		@ $mol_mem
		override max_tokens( next?: number ) {
			return next ?? this.meta().settings.max_tokens ?? 0
		}

		@ $mol_mem
		override max_calls( next?: number ) {
			return next ?? this.meta().settings.max_tool_calls
		}

		@ $mol_mem
		override max_requests( next?: number ) {
			return next ?? this.meta().settings.max_requests
		}

		override form_rows() {
			const hide = new Set< $mol_view >( [
				... this.stub() ? [ this.Model_field(), this.Tokens_field() ] : [],
				... this.alfa_hint() ? [] : [ this.Alfa_hint() ],
				... this.error() ? [] : [ this.Error() ],
			] )
			return super.form_rows().filter( view => !hide.has( view ) )
		}

		@ $mol_mem
		busy( next?: boolean ) {
			return next ?? false
		}

		override start_title() {
			return this.busy() ? 'Запуск…' : 'Запустить'
		}

		override start_enabled() {
			return !this.busy() && Boolean( this.company() ) && ( this.stub() || this.meta().llm_configured )
		}

		override start() {
			this.error( '' )
			this.busy( true )
			$mol_wire_async( this ).launch()
		}

		launch() {
			try {
				const res = this.api().post< { run_id: string } >( '/runs', {
					company_id: this.company(),
					role: this.role() || null,
					question: this.question().trim() || null,
					view: this.view(),
					stub: this.stub(),
					max_tokens: this.max_tokens() || 0,
					max_tool_calls: this.max_calls() || null,
					max_requests: this.max_requests() || null,
					alfa_source: this.alfa(),
					news_source: this.news(),
					model_id: this.model().trim() || null,
				} )
				this.api().reload( '/runs' )
				this.busy( false )
				this.$.$mol_state_arg.go( { section: 'runs', run: res.run_id, preset: null } )
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.busy( false )
				this.error( error.message )
			}
		}

	}

}
