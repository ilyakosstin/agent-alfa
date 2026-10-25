namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_progress extends $.$bog_agentalfa_alfa_web_pipeline_progress {

		override verbose( next?: boolean ) {
			return this.$.$mol_state_local.value( 'bog_agentalfa_alfa_web_pipeline_verbose', next ) ?? false
		}

		cycle() {
			return this.$.$mol_state_arg.value( 'pcycle' ) ?? ''
		}

		@ $mol_mem
		list() {
			const q = new URLSearchParams( { tail: 'true', limit: '400', level: this.verbose() ? 'all' : 'important' } )
			if( this.cycle() ) q.set( 'cycle', this.cycle() )
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_event[] >( '/pipeline/events?' + q ).slice().reverse()
		}

		override caption() {
			return this.cycle() ? `События цикла #${ this.cycle() }` : 'Последние события (новые сверху)'
		}

		override all_title() {
			return this.cycle() ? 'показать все циклы' : ''
		}

		@ $mol_mem
		override list_rows() {
			return this.list().map( event => this.Row( event.id ) )
		}

		log_event( id: number ) {
			return this.list().find( event => event.id === id )!
		}

		override row_sub( id: number ) {
			return super.row_sub( id ).filter( view => view !== this.Row_run( id ) || this.log_event( id ).data?.run_id )
		}

		override row_level( id: number ) {
			const e = this.log_event( id )
			return e.level === 'error' || e.level === 'warning' || e.level === 'debug' ? e.level : e.kind === 'notify' ? 'notify' : 'info'
		}

		override row_time( id: number ) {
			return this.log_event( id ).ts.slice( 11, 19 )
		}

		override row_stage( id: number ) {
			const e = this.log_event( id )
			return $bog_agentalfa_alfa_web_pipeline_stages[ e.stage ] ?? e.stage
		}

		override row_tone( id: number ) {
			const e = this.log_event( id )
			return e.level === 'error' || e.level === 'warning' ? 'warn' : e.stage === 'quick' || e.stage === 'deep' ? 'ai' : e.stage === 'notify' ? 'co' : ''
		}

		override row_text( id: number ) {
			const e = this.log_event( id )
			return ( e.company_id ? `${ this.api().company_name( e.company_id ) }: ` : '' ) + e.msg
		}

		override row_run_arg( id: number ) {
			const run = this.log_event( id ).data?.run_id
			return run ? { section: 'runs', run, pitem: null, ptab: null, pcycle: null } : {}
		}

		override row_run_title( id: number ) {
			return this.log_event( id ).data?.run_id ? 'прогон агента →' : ''
		}

	}

}
