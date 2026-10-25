namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_cycles extends $.$bog_agentalfa_alfa_web_pipeline_cycles {

		@ $mol_mem
		list() {
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_cycle[] >( '/pipeline/cycles?limit=40' )
		}

		@ $mol_mem
		override list_rows() {
			return this.list().map( cycle => this.Row( cycle.id ) )
		}

		cycle( id: number ) {
			return this.list().find( cycle => cycle.id === id )!
		}

		override row_arg( id: number ) {
			return { ptab: 'progress', pcycle: String( id ) }
		}

		override row_title( id: number ) {
			const c = this.cycle( id )
			const status = { done: 'завершён', running: 'идёт…', error: 'ошибка', cancelled: 'остановлен' }[ c.status ] ?? c.status
			return `Цикл #${ c.id } — ${ status }`
		}

		override row_meta( id: number ) {
			const c = this.cycle( id )
			return [
				$bog_agentalfa_alfa_web_date( c.started ),
				c.trigger === 'schedule' ? 'по расписанию' : 'вручную',
				c.summary.duration_sec != null ? `${ c.summary.duration_sec } с` : '',
				c.summary.companies?.length ? `компаний: ${ c.summary.companies.length }` : '',
			].filter( Boolean ).join( ' · ' )
		}

		override row_text( id: number ) {
			const s = this.cycle( id ).summary
			const st = s.stages ?? {}
			const t = s.timings ?? {}
			const lines: string[] = []
			if( st.skipped ) lines.push( '- пропущен: сюжеты и профили не менялись' )
			if( st.sync ) lines.push( `- профили и сюжеты: новых профилей ${ st.sync.onboarded?.length ?? 0 }${ st.sync.ingest ? `, сюжетов в ленте агента ${ st.sync.ingest.stories }` : st.sync.stories != null ? `, сюжетов news_parser ${ st.sync.stories }` : '' } (${ t.sync ?? '—' } с)` )
			if( st.triage ) lines.push( `- оценка: новых сюжетов ${ st.triage.new }, обновлено ${ st.triage.updated }, уведомлений ${ st.triage.notified } (${ t.triage ?? '—' } с)` )
			if( st.quick ) lines.push( `- быстрый анализ (${ st.quick.agent }): проанализировано ${ st.quick.analyzed }, ошибок ${ st.quick.failed }${ st.quick.stopped ? ', остановлен: ' + st.quick.stopped : '' } (${ t.quick ?? '—' } с)` )
			if( s.error ) lines.push( `- ошибка: ${ s.error }` )
			return lines.join( '\n' )
		}

	}

}
