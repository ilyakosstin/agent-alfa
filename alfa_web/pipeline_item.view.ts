namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline_item extends $.$bog_agentalfa_alfa_web_pipeline_item {

		item() {
			return this.api().live< $bog_agentalfa_alfa_web_dto_pipeline_item >( `/pipeline/items/${ this.id() }` )
		}

		override news_src() {
			return this.api().meta().news.default
		}

		override page_title() {
			return this.item().title
		}

		override badges() {
			const i = this.item()
			const state = $bog_agentalfa_alfa_web_item_states[ i.status ] ?? i.status
			const list: [ string, string ][] = [
				[ this.api().company_name( i.company_id ), '' ],
				[ `S ${ i.S.toFixed( 2 ) }`, i.tier === 'critical' ? 'warn' : 'ai' ],
				[ { critical: 'критично', shown: 'показывать', below_floor: 'ниже порога', below_pre: 'слабая связь' }[ i.tier ] ?? i.tier, '' ],
				... i.direction ? [ [ $bog_agentalfa_alfa_web_directions[ i.direction ] ?? i.direction, i.direction === 'threat' ? 'warn' : i.direction === 'opportunity' ? 'co' : '' ] as [ string, string ] ] : [],
				[ state, i.status === 'deep' ? 'co' : i.status.endsWith( 'failed' ) ? 'warn' : 'ai' ],
				... i.notified ? [ [ '🔔 было уведомление', 'warn' ] as [ string, string ] ] : [],
				[ `обновлён ${ $bog_agentalfa_alfa_web_date( i.story_updated ) }`, '' ],
			]
			return list.map( ( [ text, tone ] ) => this.Badge( [ text, tone ] ) )
		}

		override badge_text( key: [ string, string ] ) {
			return key[ 0 ]
		}

		override badge_tone( key: [ string, string ] ) {
			return key[ 1 ]
		}

		override lead() {
			const v = this.item().view
			return [ v.lead, v.n_outlets > 1 ? `\nИсточников: ${ v.n_outlets }. Достоверность: ${ v.certainty ?? '—' }.` : '' ].join( '' )
		}

		override why() {
			const v = this.item().view
			const lines: string[] = []
			for( const d of v.drivers ) {
				lines.push( `- **${ d.name }** — сила влияния ${ d.shock_level }, зависимость компании ${ d.dep_level }${ d.direction ? `, ${ $bog_agentalfa_alfa_web_directions[ d.direction ] ?? d.direction }` : '' }. ${ d.why }${ d.company_basis.length ? ` (по профилю: ${ d.company_basis.join( '; ' ) })` : '' }` )
			}
			if( v.tags_matched.length ) lines.push( `- Совпавшие теги-адресаты: ${ v.tags_matched.join( ', ' ) }` )
			for( const ins of v.insights ) lines.push( `- Инсайт (${ ins.grade ?? '—' }): ${ ins.content }${ ins.action ? ` Действие: ${ ins.action }` : '' }` )
			if( this.item().view.direction_note ) lines.push( `\n${ v.direction_note }` )
			const ch = Object.entries( v.channels ?? {} ).map( ( [ k, x ] ) => `${ k } ${ Number( x ).toFixed( 2 ) }` ).join( ' · ' )
			if( ch ) lines.push( `\nКаналы оценки: ${ ch }. ИИ-проверка пары: ${ v.llm_checked ? 'да' : 'нет (оценка по формуле)' }.` )
			return lines.join( '\n' ) || 'Причины не записаны.'
		}

		override quick() {
			return this.item().quick as any
		}

		override quick_note() {
			const i = this.item()
			if( i.quick ) {
				return `Выполнен ${ $bog_agentalfa_alfa_web_date( i.quick_at ) } ${ i.missing_titles.length ? `. **Не выяснялось в быстром режиме:** ${ i.missing_titles.join( '; ' ) }.` : '' }`
			}
			return i.note ? `Быстрого анализа нет: ${ i.note }` : 'Быстрого анализа ещё нет: сюжет ждёт своей очереди в следующем цикле (или оценка ниже порога быстрого анализа).'
		}

		override deep_text() {
			const i = this.item()
			if( i.status === 'deep_running' ) return 'Глубокий анализ выполняется: полный агент дорабатывает быстрый анализ — ищет возможности, связи с другими новостями, проверяет позицию банка. Ход виден в «Прогонах».'
			if( i.status === 'deep' ) return 'Глубокий анализ готов (ниже). Можно запустить ещё раз.'
			return 'Кнопка запускает полного агента: он берёт сохранённый быстрый анализ и доводит его — какие возможности и действия даёт событие, как сюжет связан с другими новостями, что говорит банк.'
		}

		override deep_enabled() {
			const i = this.item()
			return i.status !== 'deep_running'
		}

		override deep_rows() {
			return super.deep_rows().filter( view => view !== this.Deep_error() || this.deep_error() )
		}

		override deep_title() {
			return this.item().status === 'deep' ? 'Повторить глубокий анализ' : 'Более подробный анализ'
		}

		override deep() {
			$mol_wire_async( this ).launch()
		}

		launch() {
			try {
				this.api().post( '/pipeline/deep', {
					company_id: this.item().company_id,
					item_ids: [ this.id() ],
					stub: !this.api().meta().llm_configured,
				} )
				this.deep_error( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.deep_error( error.message )
			}
			this.api().refresh( `/pipeline/items/${ this.id() }` )
			this.api().refresh( '/pipeline/status' )
		}

		override runs() {
			const i = this.item()
			return [
				... i.quick_run_id ? [ this.Run_link( [ 'quick', i.quick_run_id ] ) ] : [],
				... i.deep_run_id ? [ this.Run_link( [ 'deep', i.deep_run_id ] ) ] : [],
			]
		}

		override run_arg( key: [ string, string ] ) {
			return { section: 'runs', run: key[ 1 ], pitem: null, ptab: null, pcycle: null }
		}

		override run_title( key: [ string, string ] ) {
			return `${ key[ 0 ] === 'quick' ? 'Прогон быстрого анализа' : 'Прогон глубокого анализа' } → ${ key[ 1 ] }`
		}

		override deep_result() {
			return this.item().deep as any
		}

		override sources() {
			return this.item().view.article_refs.map( ref => this.Source( ref ) )
		}

		override source_ref( ref: string ) {
			return ref
		}

		override main_body() {
			const i = this.item()
			const show = new Set< $mol_view >( [
				this.Badges(), this.Lead(), this.Why_title(), this.Why(), this.Quick_title(), this.Quick_note(),
				... i.quick ? [ this.Quick() ] : [],
				this.Deep_box(),
				... i.quick_run_id || i.deep_run_id ? [ this.Runs() ] : [],
				... i.deep ? [ this.Deep_result_title(), this.Deep_result() ] : [],
				this.Sources_title(), this.Sources(),
			] )
			return super.main_body().filter( view => show.has( view ) )
		}

	}

}
