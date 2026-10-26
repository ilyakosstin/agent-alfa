namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_status extends $.$bog_agentalfa_alfa_web_pipeline_status {

		status() {
			return this.api().pipeline_status()
		}

		override rows() {
			const hide = new Set< $mol_view >( [
				... this.status().state === 'running' ? [] : [ this.Steps() ],
				... this.error() ? [] : [ this.Error() ],
				... this.progress_text() ? [] : [ this.Progress() ],
			] )
			return super.rows().filter( view => !hide.has( view ) )
		}

		override head() {
			const s = this.status()
			const state = s.state === 'running' ? [ 'цикл идёт…', 'ai' ] : s.state === 'idle' ? [ 'ждёт следующего цикла', 'co' ] : [ 'выключена', 'warn' ]
			return [
				this.Tag( [ `Фоновая обработка: ${ state[ 0 ] }`, state[ 1 ] ] ),
				this.Tag( [ `сюжеты: ${ s.dataset === 'parser' ? 'news_parser' : 'лента агента' }`, 'news' ] ),
				this.Tag( [ `оценка: ИИ-проверка ${ s.triage_llm === 'off' ? 'выкл' : s.triage_llm }`, '' ] ),
				this.Tag( [ `быстрый анализ: ${ { llm: 'LLM', stub: 'заглушка', off: 'выкл' }[ s.quick_agent ] ?? s.quick_agent }`, s.quick_agent === 'stub' ? 'warn' : 'ai' ] ),
			]
		}

		override tag_text( key: [ string, string ] ) {
			return key[ 0 ]
		}

		override tag_tone( key: [ string, string ] ) {
			return key[ 1 ]
		}

		override now_text() {
			const s = this.status()
			if( s.cycle ) {
				const stage = $bog_agentalfa_alfa_web_pipeline_stages[ s.cycle.stage ] ?? s.cycle.stage
				return `Цикл #${ s.cycle.id } (${ s.cycle.trigger === 'schedule' ? 'по расписанию' : 'вручную' }) с ${ s.cycle.started.slice( 11 ) }: этап «${ stage }»${ s.cycle.company ? ` · ${ this.api().company_name( s.cycle.company ) }` : '' }${ s.cancel_requested ? ' · остановка запрошена…' : '' }`
			}
			const last = s.last_cycle
			const next = s.next_run_at && s.enabled ? ` Следующий цикл: ${ $bog_agentalfa_alfa_web_date( s.next_run_at ) }.` : ''
			return last
				? `Последний цикл #${ last.id }: ${ last.status } (${ $bog_agentalfa_alfa_web_date( last.started ) }, ${ last.summary.duration_sec ?? '—' } с).${ next }`
				: `Циклов ещё не было.${ next }`
		}

		// время последнего обновления новостей (завершения цикла обработки) показывается только здесь, в консоли разработчика
		override updated_text() {
			const last = this.status().last_cycle
			if( this.status().state === 'running' ) return 'Идёт обновление новостей…'
			return last?.finished ? `Новости обновлены: ${ $bog_agentalfa_alfa_web_date( last.finished ) } (${ last.status })` : 'Новости ещё не обновлялись.'
		}

		stages() {
			return this.api().pipeline_settings().stages
		}

		// шаги цикла наглядно: выполнено, идёт сейчас (с прогрессом по компаниям), ожидает
		override steps() {
			return this.stages().map( stage => this.Step( stage ) )
		}

		step_index( stage: string ) {
			const current = this.status().cycle?.stage
			const at = this.stages().indexOf( current ?? '' )
			const index = this.stages().indexOf( stage )
			return at < 0 ? 'wait' : index < at ? 'done' : index === at ? 'active' : 'wait'
		}

		override step_state( stage: string ) {
			return this.step_index( stage )
		}

		override step_text( stage: string ) {
			const state = this.step_index( stage )
			const p = this.status().cycle?.progress
			const mark = { done: '✓', active: '⏳', wait: '○' }[ state ]
			const name = $bog_agentalfa_alfa_web_pipeline_stages[ stage ] ?? stage
			const progress = state === 'active' && p?.total ? ` ${ p.done ?? 0 } из ${ p.total }` : ''
			return `${ mark } ${ name }${ progress }`
		}

		override progress_text() {
			const p = this.status().cycle?.progress
			return p?.total ? `Прогресс этапа: ${ p.done ?? 0 } из ${ p.total } компаний` : ''
		}

		override stats() {
			return [ 'all', 'quick', 'deep', 'unread', 'spent' ].map( key => this.Stat( key ) )
		}

		override stat_value( key: string ) {
			const s = this.status()
			const n = ( k: string ) => s.items[ k ] ?? 0
			switch( key ) {
				case 'all': return String( Object.values( s.items ).reduce( ( a, b ) => a + b, 0 ) )
				case 'quick': return String( n( 'quick' ) )
				case 'deep': return String( n( 'deep' ) + n( 'deep_running' ) )
				case 'unread': return String( s.unread_notifications )
				default: return `${ s.spent_today_rub } ₽`
			}
		}

		override stat_title( key: string ) {
			return ( {
				all: 'сюжетов в лентах компаний', quick: 'с быстрым анализом', deep: 'с глубоким анализом',
				unread: 'новых уведомлений', spent: 'потрачено агентом за сутки',
			} as Record< string, string > )[ key ]
		}

		override enabled_title() {
			return this.status().enabled ? 'Фоновая обработка разрешена' : 'Фоновая обработка запрещена'
		}

		override enabled( next?: boolean ) {
			if( next !== undefined ) $mol_wire_async( this ).toggle( next )
			return this.status().enabled
		}

		toggle( value: boolean ) {
			try {
				this.api().send( 'PUT', '/pipeline/settings', { enabled: value } )
				this.error( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
			this.api().refresh( '/pipeline/status' )
		}

		override run_enabled() {
			return this.status().state !== 'running'
		}

		override cancel_enabled() {
			return this.status().state === 'running' && !this.status().cancel_requested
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

		override hint() {
			const s = this.status()
			if( !s.enabled ) return 'Автоматические циклы не запускаются. Цикл можно запустить вручную; включить обработку — флажком выше.'
			return 'Циклы идут по расписанию (интервал — во вкладке «Настройки»). Снятие флажка остановит текущий плановый цикл на ближайшей контрольной точке.'
		}

	}

}
