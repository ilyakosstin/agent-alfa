namespace $.$$ {

	export class $bog_agentalfa_alfa_web_update extends $.$bog_agentalfa_alfa_web_update {

		status() {
			return this.api().pipeline_status()
		}

		running() {
			return this.status().state === 'running'
		}

		override run_title() {
			return this.running() ? '⏳ Идёт обновление…' : '⟳ Обновить новости'
		}

		override run_enabled() {
			return !this.running()
		}

		override cancel_enabled() {
			return this.running() && !this.status().cancel_requested
		}

		override run() {
			$mol_wire_async( this ).start()
		}

		start() {
			try {
				this.api().post( '/pipeline/run', {} )
				this.error( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
			this.api().refresh( '/pipeline/status' )
		}

		override cancel() {
			$mol_wire_async( this ).stop()
		}

		stop() {
			this.api().post( '/pipeline/cancel', {} )
			this.api().refresh( '/pipeline/status' )
		}

		override body() {
			return super.body().filter( view => this.error() || view !== this.Error() )
		}

		override updated_text() {
			const s = this.status()
			if( this.running() ) return `Обновление идёт с ${ s.cycle!.started.slice( 11, 19 ) }${ s.cancel_requested ? ' · остановка запрошена…' : '' }`
			const last = s.last_cycle
			return last?.finished ? `Последнее обновление: ${ $bog_agentalfa_alfa_web_date( last.finished ) } — ${ { done: 'готово', error: 'с ошибкой', cancelled: 'остановлено' }[ last.status ] ?? last.status }` : 'Новости ещё не обновлялись.'
		}

		stages() {
			return this.api().pipeline_settings().stages
		}

		step_index( stage: string ) {
			const at = this.stages().indexOf( this.status().cycle?.stage ?? '' )
			const index = this.stages().indexOf( stage )
			if( !this.running() ) return this.status().last_cycle?.status === 'done' ? 'done' : 'wait'
			return at < 0 ? 'wait' : index < at ? 'done' : index === at ? 'active' : 'wait'
		}

		override steps() {
			return this.stages().map( stage => this.Step( stage ) )
		}

		override step_state( stage: string ) {
			return this.step_index( stage )
		}

		override step_text( stage: string ) {
			const mark = { done: '✓', active: '⏳', wait: '○' }[ this.step_index( stage ) ]
			return `${ mark } ${ $bog_agentalfa_alfa_web_pipeline_stages[ stage ] ?? stage }`
		}

		override progress_text() {
			const s = this.status()
			const p = s.cycle?.progress
			if( !this.running() || !p?.total ) return ''
			const who = s.cycle!.company ? ` · сейчас: ${ s.cycle!.company.split( ', ' ).map( c => this.api().company_name( c ) ).join( ', ' ) }` : ''
			return `Готово компаний: ${ p.done ?? 0 } из ${ p.total }${ who }`
		}

		// события текущего (или последнего) цикла: одной строкой на шаг каждого агента
		@ $mol_mem
		log() {
			const s = this.status()
			const cycle = s.cycle?.id ?? s.last_cycle?.id
			if( !cycle ) return [] as $bog_agentalfa_alfa_web_dto_pipeline_event[]
			const q = new URLSearchParams( { tail: 'true', limit: '80', level: 'important', cycle: String( cycle ) } )
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_event[] >( '/pipeline/events?' + q ).slice().reverse()
		}

		@ $mol_mem
		override log_rows() {
			return this.log().map( event => this.Line( event.id ) )
		}

		entry( id: number ) {
			return this.log().find( event => event.id === id )!
		}

		override line_level( id: number ) {
			const e = this.entry( id )
			return e.level === 'error' || e.level === 'warning' ? e.level : e.kind === 'notify' ? 'notify' : 'info'
		}

		override line_time( id: number ) {
			return this.entry( id ).ts.slice( 11, 19 )
		}

		override line_text( id: number ) {
			const e = this.entry( id )
			return ( e.company_id ? `${ this.api().company_name( e.company_id ) }: ` : '' ) + e.msg
		}

	}

}
