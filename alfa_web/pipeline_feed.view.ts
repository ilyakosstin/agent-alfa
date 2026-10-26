namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_feed extends $.$bog_agentalfa_alfa_web_pipeline_feed {

		override company( next?: string ) {
			const stored = this.$.$mol_state_arg.value( 'pcompany', next === undefined ? undefined : next || null )
			const companies = this.api().pipeline_companies()
			return companies.some( c => c.id === stored ) ? stored! : ( companies.find( c => c.in_scope ) ?? companies[ 0 ] )?.id ?? ''
		}

		override mode( next?: string ) {
			return this.$.$mol_state_arg.value( 'pmode', next === undefined ? undefined : next === 'recommended' ? null : next ) || 'recommended'
		}

		override company_dict() {
			return Object.fromEntries( this.api().pipeline_companies().map( c => [ c.id, c.name + ( c.in_scope ? '' : ' (вне обработки)' ) ] ) )
		}

		keep() {
			return Number( this.api().pipeline_settings().settings.keep_threshold )
		}

		notify() {
			return Number( this.api().pipeline_settings().settings.notify_threshold )
		}

		@ $mol_mem
		all() {
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_item_row[] >( '/pipeline/items?limit=500' )
		}

		// рекомендуемые компании новости: оценка важности S не ниже порога показа, по убыванию S
		recommended( company: string ) {
			return this.all().filter( i => i.company_id === company && i.S >= this.keep() ).sort( ( a, b ) => b.S - a.S )
		}

		// новости, которые вызовут уведомление: S не ниже порога уведомления
		notifying( company: string ) {
			return this.recommended( company ).filter( i => i.S >= this.notify() )
		}

		list() {
			return this.mode() === 'notify' ? this.notifying( this.company() ) : this.recommended( this.company() )
		}

		override rows() {
			return super.rows().filter( view => this.deep_error() || view !== this.Deep_error() )
		}

		deep_candidates() {
			return this.recommended( this.company() ).filter( i => i.status === 'quick' || i.status === 'triaged' )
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
			const companies = this.api().pipeline_companies().filter( c => c.in_scope )
			if( !companies.length ) return 'Компаний для обработки нет: добавьте анкеты рейтинга (rating_answers.json) или включите набор данных.'
			return [ '| Компания | Рекомендуется новостей | Вызовет уведомление |', '|---|---|---|',
				... companies.map( c => `| ${ c.name } | ${ this.recommended( c.id ).length } | ${ this.notifying( c.id ).length } |` ) ].join( '\n' )
		}

		override intro() {
			return this.mode() === 'notify'
				? `Новости компании с оценкой важности S ≥ ${ this.notify() } (порог уведомления): по каждой пользователю придёт уведомление; обновлённая новость уведомляет повторно.`
				: `Новости, которые будут рекомендованы компании: оценка важности S ≥ ${ this.keep() } (порог показа), по убыванию важности.`
		}

		override empty_text() {
			return this.mode() === 'notify' ? 'Новостей, которые вызовут уведомление, пока нет.' : 'Рекомендуемых новостей пока нет: запустите цикл или дождитесь планового.'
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
				`S ${ i.S.toFixed( 2 ) }`,
				i.direction ? $bog_agentalfa_alfa_web_directions[ i.direction ] ?? i.direction : '',
				i.notified ? '🔔 уведомление отправлено' : '',
			].filter( Boolean ).join( ' · ' )
		}

	}

}
