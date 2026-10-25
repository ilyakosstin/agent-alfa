namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_feed extends $.$bog_agentalfa_alfa_web_pipeline_feed {

		override company( next?: string ) {
			return this.$.$mol_state_arg.value( 'pcompany', next === undefined ? undefined : next || null ) ?? ''
		}

		override state( next?: string ) {
			return this.$.$mol_state_arg.value( 'pstate', next === undefined ? undefined : next || null ) ?? ''
		}

		override company_dict() {
			return {
				'': 'Все компании',
				... Object.fromEntries( this.api().pipeline_companies().map( c => [ c.id, c.name + ( c.in_scope ? '' : ' (вне обработки)' ) ] ) ),
			}
		}

		override state_dict() {
			return { '': 'Любое состояние', ... $bog_agentalfa_alfa_web_item_states }
		}

		@ $mol_mem
		list() {
			const q = new URLSearchParams( { limit: '200' } )
			if( this.company() ) q.set( 'company', this.company() )
			if( this.state() ) q.set( 'status', this.state() )
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_item_row[] >( '/pipeline/items?' + q )
		}

		override rows() {
			const hide = new Set< $mol_view >( [
				... this.company() ? [] : [ this.Deep_box() ],
				... this.deep_error() ? [] : [ this.Deep_error() ],
			] )
			return super.rows().filter( view => !hide.has( view ) )
		}

		deep_candidates() {
			return this.list().filter( i => i.company_id === this.company() && ( i.status === 'quick' || i.status === 'triaged' ) )
		}

		override deep_all_title() {
			return `Провести глубокий анализ новостей · ${ this.api().company_name( this.company() ) }`
		}

		override deep_all_enabled() {
			return this.deep_candidates().length > 0
		}

		override deep_hint() {
			return 'Полный агент доработает до 5 лучших сюжетов компании с готовым быстрым анализом: возможности и действия, связи между новостями, позиция банка. Ход — в «Прогонах».'
		}

		override deep_all() {
			$mol_wire_async( this ).launch_deep()
		}

		launch_deep() {
			try {
				this.api().post( '/pipeline/deep', { company_id: this.company(), stub: !this.api().meta().llm_configured } )
				this.deep_error( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.deep_error( error.message )
			}
			this.api().refresh( '/pipeline/status' )
		}

		override summary() {
			const companies = this.api().pipeline_companies().filter( c => !this.company() || c.id === this.company() )
			if( !companies.length ) return 'Компаний для обработки нет: добавьте анкеты рейтинга (rating_answers.json) или включите набор данных.'
			return companies.map( c => {
				const n = ( k: string ) => c.items[ k ] ?? 0
				const total = Object.values( c.items ).reduce( ( a, b ) => a + b, 0 )
				return `- **${ c.name }**: сюжетов ${ total }, быстрый анализ — ${ n( 'quick' ) }, глубокий — ${ n( 'deep' ) + n( 'deep_running' ) }${ c.unread ? `, новых уведомлений ${ c.unread }` : '' }`
			} ).join( '\n' )
		}

		override empty_text() {
			return 'Сюжетов пока нет. Запустите цикл (кнопка выше) или дождитесь планового: сюжеты появятся после оценки.'
		}

		@ $mol_mem
		override list_rows() {
			return this.list().map( item => this.Row( item.id ) )
		}

		item( id: number ) {
			return this.list().find( item => item.id === id )!
		}

		override row_arg( id: number ) {
			return { pitem: String( id ) }
		}

		override row_title( id: number ) {
			return this.item( id ).title
		}

		override row_meta( id: number ) {
			const i = this.item( id )
			return [
				this.api().company_name( i.company_id ),
				`S ${ i.S.toFixed( 2 ) }`,
				i.direction ? $bog_agentalfa_alfa_web_directions[ i.direction ] ?? i.direction : '',
				$bog_agentalfa_alfa_web_date( i.story_updated ),
			].filter( Boolean ).join( ' · ' )
		}

		override row_tags( id: number ) {
			const i = this.item( id )
			const tone = i.status.endsWith( 'failed' ) ? 'warn' : i.status === 'quick_skipped' ? '' : i.status === 'deep' ? 'co' : i.status === 'quick' ? 'ai' : ''
			return [
				this.Tag( [ id, $bog_agentalfa_alfa_web_item_states[ i.status ] ?? i.status, tone ] ),
				... i.notified ? [ this.Tag( [ id, '🔔 уведомление', 'warn' ] ) ] : [],
				... i.status === 'quick' ? [ this.Tag( [ id, 'без: ' + i.missing_titles.join(', '), '' ] ) ] : [],
			]
		}

		override tag_text( key: [ number, string, string ] ) {
			return key[ 1 ]
		}

		override tag_tone( key: [ number, string, string ] ) {
			return key[ 2 ]
		}

	}

}
