namespace $.$$ {

	type Kind = 'bool' | 'num' | 'pick' | 'text'
	type Field = { label: string, hint: string, kind: Kind, step?: number, options?: Record< string, string > }

	const fields: Record< string, Field > = {
		enabled: { kind: 'bool', label: 'Разрешить фоновую обработку', hint: 'Главный выключатель. Выключено — плановые циклы не запускаются и текущий плановый цикл останавливается; ручной запуск кнопкой остаётся.' },
		interval_sec: { kind: 'num', label: 'Пауза между циклами, с', hint: 'Сколько ждать после окончания цикла до следующего.' },
		startup_delay_sec: { kind: 'num', label: 'Задержка первого цикла после старта сервера, с', hint: 'Нужна, чтобы news_parser успел поднять API.' },
		only_on_changes: { kind: 'bool', label: 'Пропускать цикл, если ничего не изменилось', hint: 'Сюжеты, профили и настройки те же, и нет сюжетов, ждущих анализа — цикл завершается сразу и не тратит токены.' },
		dataset: { kind: 'pick', label: 'Откуда брать сюжеты', hint: 'news_parser — готовые сюжеты сервиса парсера. Лента агента — сюжеты строятся здесь из ленты news.source (mock или api).', options: { parser: 'news_parser', agent: 'лента агента' } },
		companies: { kind: 'text', label: 'Компании', hint: 'Идентификаторы через запятую; пусто — все компании с анкетой рейтинга (rating_answers.json).' },
		max_companies_per_cycle: { kind: 'num', label: 'Максимум компаний за цикл', hint: '' },
		story_window_days: { kind: 'num', label: 'Окно сюжетов, дней', hint: 'Сюжеты, обновлявшиеся раньше, в ленту не попадают.' },
		stage_sync: { kind: 'bool', label: 'Этап «профили и сюжеты»', hint: 'Анкеты → профили компаний; для набора «лента агента» ещё склейка статей в сюжеты и анализ влияния (тратит токены).' },
		stage_triage: { kind: 'bool', label: 'Этап «оценка сюжет × компания»', hint: 'Теги, векторы факторов риска, инсайты → S для каждой пары. Результат — лента компании.' },
		stage_notify: { kind: 'bool', label: 'Этап «уведомления»', hint: 'Уведомлять о сюжетах с S выше порога уведомления.' },
		stage_quick: { kind: 'bool', label: 'Этап «быстрый анализ агентом»', hint: 'Один агент с базой знаний Альфы разбирает лучшие сюжеты каждой компании. Возможности и связи между новостями не выясняет.' },
		triage_llm: { kind: 'pick', label: 'ИИ-проверка пары в оценке', hint: 'auto — LLM, если есть ключ, иначе записанные ответы; replay — только записанные; off — без LLM (оценка по формуле, направление не определяется).', options: { auto: 'auto', live: 'LLM', replay: 'записанные', off: 'выкл' } },
		keep_threshold: { kind: 'num', step: 0.05, label: 'Порог попадания в ленту (S)', hint: 'Сюжеты с меньшей S для компании не хранятся.' },
		analyze_threshold: { kind: 'num', step: 0.05, label: 'Порог быстрого анализа (S)', hint: 'Сюжеты с S не ниже порога идут на быстрый анализ агентом. Стандартные границы news_rating: 0,65 — «показывать», 0,85 — «критично».' },
		notify_threshold: { kind: 'num', step: 0.05, label: 'Порог уведомления (S)', hint: 'Сюжет с S не ниже порога создаёт уведомление.' },
		quick_agent: { kind: 'pick', label: 'Кто делает быстрый анализ', hint: 'auto — LLM, если настроен ключ, иначе заглушка (шаблонные тексты, проверка конвейера без токенов).', options: { auto: 'auto', llm: 'LLM', stub: 'заглушка', off: 'выкл' } },
		max_agents: { kind: 'num', label: 'Фоновых агентов одновременно (1–3)', hint: 'Сколько агентов параллельно делают первичную обработку новостей для компаний, без просьбы пользователя. По умолчанию 1. Очередь — по числу заходов пользователей на сайт с момента запуска.' },
		max_total_agents: { kind: 'num', label: 'Всего агентов одновременно', hint: 'Потолок вместе с глубокими agent run пользователей (кнопка «Провести глубокий анализ»; у каждого пользователя не больше одного). По умолчанию 5.' },
		max_quick_per_company: { kind: 'num', label: 'Сюжетов на компанию за цикл', hint: 'Столько лучших сюжетов агент разбирает за один прогон.' },
		quick_tool_calls_per_story: { kind: 'num', label: 'Вызовов инструментов на сюжет', hint: 'Лимит вызовов за быстрый прогон = 8 + это число × число сюжетов. Не хватило — прогон останавливается, сюжеты повторяются.' },
		quick_max_requests: { kind: 'num', label: 'Макс. запросов к модели за прогон', hint: '' },
		quick_alfa_source: { kind: 'pick', label: 'База знаний Альфы', hint: 'inherit — как в config.yaml. rag_bm25 быстрее и дешевле, rag точнее (LLM-реранкинг).', options: { inherit: 'как в config', mock: 'mock', rag: 'RAG + LLM', rag_bm25: 'RAG без LLM' } },
		quick_web_search: { kind: 'bool', label: 'Разрешить поиск в интернете в быстром режиме', hint: 'По умолчанию выключен: быстрый режим работает только с лентой и базой Альфы.' },
		daily_budget_rub: { kind: 'num', step: 10, label: 'Суточный бюджет быстрого анализа, ₽', hint: 'Когда агент за сутки потратил больше, быстрые анализы останавливаются.' },
		reanalyze_on_update: { kind: 'bool', label: 'Повторять анализ при обновлении сюжета', hint: 'Появились новые статьи сюжета — оценка пересчитывается, быстрый анализ делается заново.' },
	}

	const groups: [ string, string[] ][] = [
		[ 'Запуск', [ 'enabled', 'interval_sec', 'startup_delay_sec', 'only_on_changes' ] ],
		[ 'Что обрабатывать', [ 'dataset', 'companies', 'max_companies_per_cycle', 'story_window_days' ] ],
		[ 'Этапы цикла', [ 'stage_sync', 'stage_triage', 'stage_notify', 'stage_quick' ] ],
		[ 'Оценка и пороги', [ 'triage_llm', 'keep_threshold', 'analyze_threshold', 'notify_threshold' ] ],
		[ 'Быстрый анализ агентом', [ 'quick_agent', 'max_agents', 'max_total_agents', 'max_quick_per_company', 'quick_tool_calls_per_story', 'quick_max_requests', 'quick_alfa_source', 'quick_web_search', 'daily_budget_rub', 'reanalyze_on_update' ] ],
	]

	export class $bog_agentalfa_alfa_web_pipeline_settings extends $.$bog_agentalfa_alfa_web_pipeline_settings {

		override intro() {
			const s = this.api().pipeline_settings()
			return `Настройки применяются сразу и сохраняются на сервере (${ s.overridden ? 'отличаются от config.yaml' : 'совпадают с config.yaml' }). Следующий цикл возьмёт их все.`
		}

		override form_rows() {
			return [
				this.Intro(),
				... groups.flatMap( ( [ name ] ) => [ this.Group_title( name ), this.Group( name ) ] ),
				... this.error() ? [ this.Error() ] : [],
				this.Footer(),
			]
		}

		override group_title( name: string ) {
			return name
		}

		override group_rows( name: string ) {
			return groups.find( g => g[ 0 ] === name )![ 1 ].map( key => this.Row( key ) )
		}

		override field_name( key: string ) {
			return fields[ key ].label
		}

		override field_hint( key: string ) {
			const f = fields[ key ]
			const def = this.api().pipeline_settings().defaults[ key ]
			return f.hint ? `${ f.hint } (по умолчанию: ${ f.kind === 'bool' ? ( def ? 'да' : 'нет' ) : Array.isArray( def ) ? def.join( ', ' ) || 'все' : def })` : ''
		}

		override field_control( key: string ) {
			switch( fields[ key ].kind ) {
				case 'bool': return this.Bool( key )
				case 'num': return this.Num( key )
				case 'pick': return this.Pick( key )
				default: return this.Text( key )
			}
		}

		@ $mol_mem_key
		setting( key: string, next?: any ) {
			if( next === undefined || next === null ) return this.api().pipeline_settings().settings[ key ]
			$mol_wire_async( this ).save( key, next )
			return next
		}

		save( key: string, value: unknown ) {
			try {
				this.api().send( 'PUT', '/pipeline/settings', { [ key ]: value } )
				this.error( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( `${ fields[ key ].label }: ${ error.message }` )
			}
			this.api().refresh( '/pipeline/status' )
		}

		override bool_value( key: string, next?: boolean ) {
			return Boolean( this.setting( key, next ) )
		}

		override num_value( key: string, next?: number ) {
			if( next !== undefined && Number.isNaN( next ) ) return this.setting( key )
			return Number( this.setting( key, next === undefined ? undefined : fields[ key ].step ? next : Math.round( next ) ) )
		}

		override num_step( key: string ) {
			return fields[ key ].step ?? 1
		}

		override pick_value( key: string, next?: string ) {
			return String( this.setting( key, next ) )
		}

		override pick_options( key: string ) {
			return fields[ key ].options!
		}

		override text_value( key: string, next?: string ) {
			if( next === undefined ) return ( this.setting( key ) as string[] ).join( ', ' )
			this.setting( key, next.split( /[\s,;]+/ ).filter( Boolean ) )
			return next
		}

		override reset() {
			$mol_wire_async( this ).restore()
		}

		restore() {
			this.api().send( 'DELETE', '/pipeline/settings' )
			this.api().reload( '/pipeline/settings' )
			for( const key of Object.keys( fields ) ) this.setting( key, null )
			this.error( '' )
			this.api().refresh( '/pipeline/status' )
		}

		override clear() {
			if( !this.$.$mol_dom_context.confirm( 'Удалить сюжеты компаний, события, циклы и уведомления конвейера? Прогоны агента и сюжеты news_parser останутся.' ) ) return
			$mol_wire_async( this ).wipe()
		}

		wipe() {
			try {
				this.api().post( '/pipeline/reset', {} )
				this.error( '' )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
			this.api().refresh( '/pipeline/status' )
		}

	}

}
