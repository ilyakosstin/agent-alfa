namespace $ {

	type Inline = $bog_agentalfa_alfa_web_doc_inline
	type Block = $bog_agentalfa_alfa_web_doc_block

	const text = ( value: unknown, style?: 'muted' | 'mono' | 'b' | 'small' | 'ok' | 'warn' | 'bad' ): Inline => ( { kind: 'text', text: String( value ?? '—' ), style } )
	const tag = ( value: string, tone = '', hint?: string ): Inline => ( { kind: 'tag', text: value, tone, hint } )
	const link = ( value: string, arg: Record< string, string | null > ): Inline => ( { kind: 'link', text: value, arg } )
	const stat = ( title: string, value: unknown, hint?: string ): Inline => ( { kind: 'stat', text: title, value: String( value ), hint } )
	const date = ( iso?: string | null ) => iso ? iso.slice( 0, 16 ).replace( 'T', ' ' ) : '…'

	export const $bog_agentalfa_alfa_web_rating_nav = ( tab: string, extra: Record< string, string | null > = {} ) => ( {
		rtab: tab, rprofile: null, rstory: null, rjob: null, ronboard: null, ... extra,
	} )

	export class $bog_agentalfa_alfa_web_rating_doc extends $bog_agentalfa_alfa_web_doc {

		store() {
			return null as any as $bog_agentalfa_alfa_web_rating_store
		}

		@ $mol_mem
		error( next?: string ) {
			return next ?? ''
		}

		guard( action: () => void ) {
			this.error( '' )
			try {
				action()
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
		}

		error_blocks(): Block[] {
			return this.error() ? [ { kind: 'alert', text: this.error() } ] : []
		}

		job_log( id: string ): Block {
			const store = this.store()
			store.job_stream( id )
			const events = store.job_events( id )
			const finished = store.poll< any >( `/rating/jobs/${ id }` ).status
			const status = finished && finished !== 'running' ? finished : store.job_status( id )
			const llm = events.filter( e => e.kind === 'llm' )
			const cost = llm.reduce( ( sum, e ) => sum + ( e.data?.cost_rub ?? 0 ), 0 )
			const tokens = llm.reduce( ( sum, e ) => sum + ( e.data?.tokens_in ?? 0 ) + ( e.data?.tokens_out ?? 0 ), 0 )
			const shown = events.filter( e => this.show_llm() || e.kind !== 'llm' )
			const detail = ( e: $bog_agentalfa_alfa_web_dto_event ) => {
				if( e.kind === 'story' && e.data?.candidates?.length ) return 'кандидаты: ' + e.data.candidates.map( ( c: any ) => `${ c.story_id } ${ c.cand }` ).join( ' · ' )
				if( e.kind === 'impact' && e.data?.impact ) return Object.entries( e.data.impact ).map( ( [ f, l ] ) => `${ f }=${ l }` ).join( ' · ' )
				if( e.kind === 'onboard' && e.data?.top ) return e.data.top.map( ( t: any ) => `${ t.factor }=${ t.level }` ).join( ' · ' )
				return ''
			}
			return {
				kind: 'section', title: 'Ход работы',
				tools: [
					... status === 'running' ? [ { kind: 'spin' } as Inline ] : [],
					{ kind: 'check', text: 'вызовы LLM', checked: this.show_llm(), set: next => this.show_llm( next ) },
				],
				blocks: [
					{ kind: 'p', style: 'stats', items: [
						stat( 'событий', events.length ), stat( 'вызовов LLM', llm.length ),
						stat( 'из кэша', llm.filter( e => e.data?.cached ).length ),
						stat( 'токенов', tokens.toLocaleString( 'ru' ) ), stat( '₽ по API', cost.toFixed( 2 ) ),
					] },
					shown.length ? { kind: 'table', rows: shown.map( e => ( {
						dim: e.kind === 'llm',
						cells: [
							[ text( e.ts.slice( 11, 19 ), 'mono' ) ],
							[ tag( $bog_agentalfa_alfa_web_rating_event_kinds[ e.kind ] ?? e.kind, e.level === 'error' ? 'warn' : '' ) ],
							[ text( e.msg ), ... detail( e ) ? [ text( detail( e ), 'muted' ) ] : [] ],
						],
					} ) ) } : { kind: 'p', style: 'muted', items: [ 'Событий пока нет.' ] },
				],
			}
		}

		@ $mol_mem
		show_llm( next?: boolean ) {
			return next ?? false
		}

	}

	export class $bog_agentalfa_alfa_web_rating_overview extends $bog_agentalfa_alfa_web_rating_doc {

		@ $mol_mem
		llm( next?: string ) {
			return next ?? 'auto'
		}

		@ $mol_mem
		force( next?: boolean ) {
			return next ?? false
		}

		@ $mol_mem
		confirm_reset( next?: boolean ) {
			return next ?? false
		}

		run( kind: string, extra: Record< string, unknown > = {} ) {
			this.guard( () => {
				const llm = this.llm()
				this.store().start( { kind, force: this.force(), llm: llm === 'auto' ? null : llm, ... extra } )
				this.confirm_reset( false )
			} )
		}

		override blocks(): Block[] {
			const store = this.store()
			const list = store.datasets()
			const d = store.dataset()
			const job = store.last_job( store.ds() )
			const busy = !!d?.busy_job
			const res = store.resources()
			const blocks: Block[] = [
				{ kind: 'table', head: [ 'Набор данных', 'Сюжетов', 'Профилей', 'Оценок', 'Парсер' ], rows: list.datasets.map( ( x: any ) => ( {
					open: x.id === store.ds(),
					click: () => store.ds( x.id ),
					cells: [
						[ text( x.title, 'b' ), text( x.description, 'muted' ), ... x.busy_job ? [ { kind: 'spin' } as Inline ] : [] ],
						[ text( x.counts.stories ?? '—' ) ], [ text( x.counts.profiles ) ],
						[ text( Object.values( x.counts.results as Record< string, number > ).reduce( ( a, b ) => a + b, 0 ) ) ],
						[ x.mode === 'parser' ? text( x.up ? 'доступен' : 'недоступен', x.up ? 'ok' : 'warn' ) : text( '—', 'muted' ) ],
					],
				} ) ) },
				... this.error_blocks(),
			]
			if( d ) {
				const c = d.counts
				const rated = Object.values( c.results as Record< string, number > ).reduce( ( a, b ) => a + b, 0 )
				const step = ( n: string, title: string, state: string, done: boolean, hint: string, kind?: string ) => ( {
					dim: !done,
					cells: [
						[ text( `${ n }. ${ title }`, 'b' ), text( state ), text( hint, 'muted' ) ],
						kind ? [ { kind: 'button', text: 'Запустить', enabled: !busy, click: () => this.run( kind ) } as Inline ] : [],
					],
				} )
				const steps = [
					step( '1', 'Анкеты → профили', `${ c.profiles } профилей`, c.profiles > 0, 'Профиль: теги (фасеты+деревья), SPECIAL и вектор зависимости от факторов риска (правила → приор → ИИ)', 'onboard' ),
					... d.mode === 'builder' ? [
						step( '2', 'Статьи → сюжеты', `${ c.stories ?? 0 } сюжетов из ${ c.articles ?? '?' } статей`, ( c.stories ?? 0 ) > 0, 'Склейка статей об одном событии: близость + LLM-судья в серой зоне; карточка сюжета (факты с цитатами)', 'ingest' ),
						step( '3', 'Анализ влияния', `${ c.analyzed ?? 0 } из ${ c.stories ?? 0 }`, ( c.analyzed ?? 0 ) > 0 && c.analyzed === c.stories, 'Вектор сюжета по факторам риска (сила влияния, без знака), теги-адресат, инсайты', 'analyze' ),
					] : [
						step( '2–3', 'Сюжеты строит news_parser', d.up ? `${ c.stories ?? 0 } сюжетов по API` : 'news_parser недоступен', !!d.up && ( c.stories ?? 0 ) > 0, 'Склейка, карточка и анализ влияния выполнены в парсере (стадия stories)' ),
					],
					step( '4', 'Оценка «сюжет × компания»', `${ rated } оценок`, rated > 0, 'R_tag, R_factor, R_ins → S_pre; если выше порога — ИИ-проверка пары → S', 'rate' ),
				]
				blocks.push( {
					kind: 'section', title: `Конвейер: ${ d.title }`,
					tools: [
						{ kind: 'select', value: this.llm(), set: next => this.llm( next ), options: {
							auto: `LLM: авто (${ list.llm_configured ? 'настоящая модель' : 'записанные ответы' })`,
							... list.llm_configured ? { live: 'LLM: настоящая модель' } : {},
							replay: 'LLM: записанные ответы (без токенов)',
							off: 'без LLM',
						} },
						{ kind: 'check', text: 'пересчитать заново', checked: this.force(), set: next => this.force( next ) },
					],
					blocks: [
						{ kind: 'table', rows: steps },
						{ kind: 'p', items: [
							{ kind: 'button', major: true, text: busy ? 'Выполняется…' : 'Запустить весь конвейер', enabled: !busy, click: () => this.run( 'pipeline' ) },
							this.confirm_reset()
								? { kind: 'button', text: 'Точно удалить сюжеты, профили и оценки набора?', enabled: !busy, click: () => this.run( 'reset', { scope: 'all' } ) }
								: { kind: 'button', text: 'Очистить набор', enabled: !busy, click: () => this.confirm_reset( true ) },
							link( 'Новая компания (анкета) →', $bog_agentalfa_alfa_web_rating_nav( 'profiles', { ronboard: 'new' } ) ),
						] },
						... d.mode === 'builder' ? [ { kind: 'p', style: 'muted', items: [ 'Склейка статей и анализ влияния используют LLM; в режиме «записанные ответы» повторяется прогон мок-данных без расхода токенов.' ] } as Block ] : [],
					],
				} )
			}
			if( job ) blocks.push( this.job_log( job ) )
			const s = res.scoring
			blocks.push( { kind: 'section', title: 'Как считается релевантность сюжета', blocks: [ { kind: 'pre', text: [
				'S = 1 − (1 − w_f·R_factor) · (1 − w_i·R_ins) · (1 − w_t·R_tag)',
				`w_f = ${ s.channels.w_factor }  w_i = ${ s.channels.w_insight }  w_t = ${ s.channels.w_tag }`,
				'',
				`R_factor: m_k = √(сила влияния сюжета_k × зависимость компании_k), без знака; свёртка по факторам — затухающий noisy-OR (β = ${ s.factor_channel.beta })`,
				'R_tag:    теги-адресат сюжета (клаузы «ИЛИ из И») против тегов компании: сходство по дереву (Ву–Палмер) × редкость; SPECIAL — эмбеддинги',
				'R_ins:    инсайты сюжета, отобранные по тегам и оценённые ИИ по шкале 0–3 (затухающий noisy-OR)',
				'',
				`S_pre < ${ s.thresholds.t_pre } → пара отсеивается без LLM;  иначе ИИ-проверка пары (применимость факторов, инсайтов, угроза/возможность) → S`,
				`S ≥ ${ s.thresholds.t_crit } — критично;  S ≥ ${ s.thresholds.t_floor } — показывать`,
			].join( '\n' ) } ] } )
			return blocks
		}

	}

	export class $bog_agentalfa_alfa_web_rating_profiles extends $bog_agentalfa_alfa_web_rating_doc {

		build( id: string ) {
			this.guard( () => {
				this.store().start( { kind: 'onboard', company_ids: [ id ], force: true } )
				this.$.$mol_state_arg.go( $bog_agentalfa_alfa_web_rating_nav( 'overview' ) )
			} )
		}

		override blocks(): Block[] {
			const rows = this.store().companies()
			return [
				{ kind: 'p', style: 'between', items: [ text( 'Профили компаний', 'b' ), link( '+ Новая компания (анкета)', $bog_agentalfa_alfa_web_rating_nav( 'profiles', { ronboard: 'new' } ) ) ] },
				... this.error_blocks(),
				{ kind: 'table', head: [ 'Компания', 'Полнота анкеты', 'Теги', 'Факторов', 'SPECIAL', 'Оценок', 'Флаги', '' ], rows: rows.map( c => ( {
					cells: [
						[ c.has_profile ? link( c.name || c.id, $bog_agentalfa_alfa_web_rating_nav( 'profiles', { rprofile: c.id } ) ) : text( c.name || c.id, 'b' ),
							text( `${ c.id }${ c.profile_version ? ` · v${ c.profile_version }` : '' }`, 'muted' ) ],
						[ c.completeness != null ? { kind: 'bar', value: c.completeness, width: 90, tone: 'ok', label: `${ Math.round( c.completeness * 100 ) }%` } : text( '—' ) ],
						[ text( c.tags ?? '—' ) ], [ text( c.dependency ?? '—' ) ], [ text( c.special ?? '—' ) ],
						[ c.has_profile ? link( String( c.results ), $bog_agentalfa_alfa_web_rating_nav( 'rank', { rcompany: c.id } ) ) : text( '—' ) ],
						( c.flags ?? [] ).map( ( f: string ) => tag( f, 'warn' ) ),
						c.has_answers ? [ { kind: 'button', text: c.has_profile ? 'Пересобрать' : 'Построить профиль', click: () => this.build( c.id ) } as Inline ] : [],
					],
				} ) ) },
				... rows.length ? [] : [ { kind: 'p', style: 'muted', items: [ 'Нет анкет в этом наборе. Заполните анкету новой компании.' ] } as Block ],
			]
		}

	}

	const event_types: Record< string, string > = {
		monetary_policy: 'ДКП', fiscal_policy: 'бюджет и поддержка', tax: 'налоги', regulation: 'регулирование', sanctions: 'санкции',
		foreign_trade: 'внешняя торговля', fx: 'курсы', prices_commodities: 'цены на сырьё', inflation_consumer: 'инфляция и спрос', labor_market: 'рынок труда',
		macro_statistics: 'макростатистика', financial_markets: 'финрынки', real_estate_construction: 'недвижимость и стройка', logistics_infrastructure: 'логистика',
		technology: 'технологии', m_and_a: 'M&A', company_report: 'отчётность компаний', bankruptcy_court: 'банкротства и суды', industry_trend: 'отраслевой тренд', other: 'прочее',
	}
	const story_states: Record< string, string > = { new: 'новый', developing: 'развивается', closed: 'закрыт' }

	export class $bog_agentalfa_alfa_web_rating_stories extends $bog_agentalfa_alfa_web_rating_doc {

		@ $mol_mem
		query( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		state( next?: string ) {
			return next ?? ''
		}

		override blocks(): Block[] {
			const all = this.store().poll< any[] >( `/rating/${ this.store().ds() }/stories` )
			const query = this.query().toLowerCase()
			const rows = all.filter( x => ( !query || ( x.title + x.lead ).toLowerCase().includes( query ) ) && ( !this.state() || x.status === this.state() ) )
			return [
				{ kind: 'p', style: 'between', items: [
					text( `Сюжеты (${ all.length })`, 'b' ),
					{ kind: 'string', value: this.query(), set: next => this.query( next ), hint: 'Поиск…' },
					{ kind: 'select', value: this.state(), set: next => this.state( next ), options: { '': 'все статусы', ... story_states } },
				] },
				{ kind: 'p', style: 'muted', items: [ 'Сюжет — одно событие, о котором написали разные издания (плюс продолжения). Релевантность считается для сюжета целиком; статьи служат доказательствами.' ] },
				{ kind: 'table', head: [ 'Сюжет', 'Тип', 'Статей / изданий', 'Ведущие факторы риска', 'Адресат', 'Обновлён' ], rows: rows.map( x => ( {
					cells: [
						[ link( x.title, $bog_agentalfa_alfa_web_rating_nav( 'stories', { rstory: x.story_id } ) ),
							text( `${ x.story_id } · ${ story_states[ x.status ] ?? x.status } · карточка v${ x.card_version }${ x.analyzed ? '' : ' · анализ не готов' }`, 'muted' ),
							... x.flags.map( ( f: string ) => tag( f, 'warn' ) ) ],
						[ text( event_types[ x.event_type ] ?? x.event_type, 'small' ) ],
						[ text( `${ x.n_articles } / ${ x.n_outlets }` ) ],
						x.top_factors.flatMap( ( f: any ) => [ { kind: 'levels', level: f.level } as Inline, text( f.name, 'small' ) ] ),
						[ text( `${ x.audience_scope === 'universal' ? 'все компании' : 'целевой' } · инсайтов ${ x.n_insights }`, 'small' ) ],
						[ text( date( x.last_updated ), 'small' ) ],
					],
				} ) ) },
				... rows.length ? [] : [ { kind: 'p', style: 'muted', items: [ 'Сюжетов нет — запустите конвейер (Обзор).' ] } as Block ],
			]
		}

	}

	const rating_matches = ( tags: any ): Block[] => {
		const basis: Record< string, string > = {
			fixed: 'тег есть у компании', special_implied: 'следует из SPECIAL компании', no_tag: 'у компании нет такого тега', special_id: 'то же свойство (SPECIAL)',
			premise: 'следует из описания компании (NLI)', contradiction: 'противоречит описанию компании', no_premise: 'в описании нет подтверждения', no_implied_required: 'вывод SPECIAL не требуется',
		}
		return [
			... tags.matched.length ? [ { kind: 'table', head: [ 'Тег сюжета', 'Совпадение', 'Основание' ], rows: tags.matched.map( ( m: any ) => {
				const it = m.items[ 0 ]
				return { cells: [
					[ tag( it.news_tag, it.kind === 'special' ? 'ai' : 'news' ), ... it.kind === 'special' ? [ text( 'SPECIAL', 'muted' ) ] : [] ],
					[ { kind: 'bar', value: m.clause_score, width: 80 } as Inline, text( m.clause_score.toFixed( 2 ), 'small' ) ],
					[ text( basis[ it.basis ] ?? it.basis, 'small' ), ... it.detail ? [ text( it.detail, 'muted' ) ] : [], ... it.premise ? [ text( `«${ it.premise }»`, 'muted' ) ] : [] ],
				] }
			} ) } as Block ] : [ { kind: 'p', style: 'muted', items: [ 'У сюжета нет тегов, которые можно сравнить.' ] } as Block ],
			... ( tags.rejected_specials ?? [] ).map( ( x: any ) => ( { kind: 'p', items: [ tag( x.reason_text ?? x.reason, 'warn' ), text( x.text, 'muted' ) ] } as Block ) ),
		]
	}


	const applicability = [ 'не применимо', 'слабо', 'заметно', 'прямо и сильно' ]

	export function $bog_agentalfa_alfa_web_rating_result_blocks( r: any, company: string, story: string ): Block[] {
		const w = r.weights
		const term = ( wt: number, v: number ) => `(1 − ${ wt }·${ v.toFixed( 2 ) })`
		return [
			{ kind: 'section', title: 'Как получена оценка', tools: [
				$bog_agentalfa_alfa_web_rating_tier( r.tier ), $bog_agentalfa_alfa_web_rating_direction( r.direction ),
				link( 'сюжет →', $bog_agentalfa_alfa_web_rating_nav( 'stories', { rstory: story } ) ),
				link( 'профиль →', $bog_agentalfa_alfa_web_rating_nav( 'profiles', { rprofile: company } ) ),
			], blocks: [
				{ kind: 'pre', text: [
					`S = 1 − ${ term( w.w_factor, r.channels.R_factor ) } · ${ term( w.w_insight, r.channels.R_ins ) } · ${ term( w.w_tag, r.channels.R_tag ) } = ${ r.S.toFixed( 3 ) }`,
					`каналы: R_factor = ${ r.channels.R_factor.toFixed( 3 ) } · R_ins = ${ r.channels.R_ins.toFixed( 3 ) } · R_tag = ${ r.channels.R_tag.toFixed( 3 ) }   (достоверность ×${ r.certainty_mult })`,
					`до ИИ-проверки: S_pre = ${ r.S_pre.toFixed( 3 ) } ${ r.llm.called ? `(порог t_pre = ${ r.formulas.thresholds.t_pre } пройден → вызов LLM)` : '(LLM не вызывался)' }`,
					`свежесть ${ r.freshness } → ранг ${ r.rank.toFixed( 3 ) }`,
				].join( '\n' ) },
				... r.direction_note ? [ { kind: 'p', items: [ tag( 'ИИ', 'ai' ), r.direction_note ] } as Block ] : [],
				... r.trace.flags.length ? [ { kind: 'p', items: r.trace.flags.map( ( f: string ) => tag( f, 'warn' ) ) } as Block ] : [],
				... r.llm.called ? [ { kind: 'p', style: 'muted', items: [ `LLM: вызовов ${ r.llm.calls }, токенов ${ r.llm.tokens }, ${ r.llm.cost_rub } ₽${ r.llm.cached ? ' (из кэша)' : '' }` ] } as Block ] : [],
			] },
			{ kind: 'section', title: 'Канал факторов риска: сила влияния сюжета × зависимость компании', blocks: [
				{ kind: 'p', style: 'muted', items: [ 'm = √(сила × зависимость), знака нет; затем множитель применимости от ИИ (шкала factor_applicability), свёртка по факторам — затухающий noisy-OR.' ] },
				r.drivers.length ? { kind: 'table', head: [ 'Фактор', 'Сила сюжета', 'Зависимость компании', 'm', 'Применимость (ИИ)', 'm итог', 'Угроза / возможность', 'Пояснение' ], rows: r.drivers.map( ( d: any ) => ( {
					dim: d.applicability_mult === 0,
					cells: [
						[ text( d.factor_name, 'b' ), text( d.factor, 'mono' ) ],
						[ { kind: 'levels', level: d.shock_level }, text( d.shock ) ],
						[ { kind: 'levels', level: d.dep_level }, text( d.dep ), tag( d.dep_confidence, $bog_agentalfa_alfa_web_rating_confidence[ d.dep_confidence ]?.[ 1 ] ?? '' ) ],
						[ text( d.m.toFixed( 2 ) ) ],
						[ text( d.applicability == null ? '—' : `${ applicability[ d.applicability ] } ×${ d.applicability_mult }` ) ],
						[ text( d.m_final.toFixed( 2 ), 'b' ) ],
						[ $bog_agentalfa_alfa_web_rating_direction( d.direction ) ],
						[
							... d.llm_why ? [ tag( 'ИИ', 'ai' ), text( d.llm_why, 'small' ) ] : [],
							... d.dep_why.slice( 0, 2 ).flatMap( ( x: string ) => [ tag( 'профиль', 'co' ), text( x, 'muted' ) ] ),
							... d.shock_quote ? [ text( `«${ d.shock_quote }»`, 'muted' ) ] : [],
						],
					],
				} ) ) } : { kind: 'p', style: 'muted', items: [ 'Сюжет не затрагивает факторов риска.' ] },
			] },
			{ kind: 'section', title: 'Канал тегов: актуальна ли тематика сюжета бизнесу', blocks: [
				... r.tags.audience_scope === 'universal'
					? [ { kind: 'p', style: 'muted', items: [ 'Сюжет адресован всем (макрособытие): канал тегов даёт 0 и не фильтрует — оценку определяют факторы.' ] } as Block ]
					: r.tags.engine === 'tags_spec' ? rating_matches( r.tags ) : r.tags.matched.map( ( m: any ) => ( { kind: 'section', title: `клауза: ${ m.items.map( ( it: any ) => it.audience_tag.split( '.' ).slice( 1 ).join( '.' ) ).join( ' И ' ) } — ${ m.clause_score.toFixed( 2 ) }`, blocks: [
						{ kind: 'table', rows: m.items.map( ( it: any ) => ( { cells: [ [ text( it.audience_tag, 'mono' ) ], [ text( `→ ${ it.company_tag ?? 'нет у компании' }` ) ], [ text( `сходство ${ it.sim }` ) ], [ text( `редкость ${ it.idf }` ) ] ] } ) ) },
					] } as Block ) ),
				... r.tags.special?.length ? [
					{ kind: 'h', text: 'SPECIAL (эмбеддинги)' } as Block,
					... r.tags.special.map( ( s: any ) => ( { kind: 'p', items: [
						tag( s.kind === 'story_special' ? 'адресат сюжета' : 'SPECIAL компании', 'ai' ),
						`${ s.text } — ${ s.score }${ s.cos != null ? ` (cos ${ s.cos })` : '' }${ s.why ? ` · ${ s.why }` : '' }`,
					] } as Block ) ),
				] : [],
			] },
			{ kind: 'section', title: 'Канал инсайтов', blocks: r.insights.length ? r.insights.map( ( i: any ) => ( { kind: 'p', style: 'claim', items: [
				text( i.content, 'b' ),
				text( `совпадение по тегам ${ i.tag_rel }${ i.grade != null ? ` · оценка ИИ ${ i.grade }/3` : '' }`, 'muted' ),
				... i.action ? [ tag( 'действие', 'ai' ), i.action ] : [],
				... i.conditions ? [ text( `условия: ${ i.conditions }`, 'muted' ) ] : [],
			] } as Block ) ) : [ { kind: 'p', style: 'muted', items: [ 'Подходящих инсайтов нет.' ] } ] },
		]
	}

	export class $bog_agentalfa_alfa_web_rating_rank extends $bog_agentalfa_alfa_web_rating_doc {

		company() {
			const list = this.store().companies().filter( c => c.has_profile )
			const wanted = this.$.$mol_state_arg.value( 'rcompany' )
			return list.some( c => c.id === wanted ) ? wanted! : list[ 0 ]?.id ?? ''
		}

		@ $mol_mem
		filter( next?: string ) {
			return next ?? 'shown'
		}

		@ $mol_mem
		open( next?: string | null ) {
			return next ?? null
		}

		recalc( force: boolean ) {
			this.guard( () => {
				this.store().start( { kind: 'rate', company_ids: [ this.company() ], force } )
				this.$.$mol_state_arg.go( $bog_agentalfa_alfa_web_rating_nav( 'overview' ) )
			} )
		}

		override blocks(): Block[] {
			const store = this.store()
			const list = store.companies().filter( c => c.has_profile )
			const id = this.company()
			const head: Block = { kind: 'p', style: 'between', items: [
				text( 'Рейтинг сюжетов под компанию', 'b' ),
				{ kind: 'select', value: id, set: next => this.$.$mol_state_arg.value( 'rcompany', next ), options: Object.fromEntries( list.map( c => [ c.id, c.name || c.id ] ) ) },
				{ kind: 'button', text: 'Досчитать', enabled: !!id, click: () => this.recalc( false ) },
				{ kind: 'button', text: 'Пересчитать всё', enabled: !!id, click: () => this.recalc( true ) },
			] }
			if( !id ) return [ head, { kind: 'alert', text: 'В этом наборе нет профилей — постройте их на странице «Обзор».' } ]
			const d = store.poll< any >( `/rating/${ store.ds() }/ranking/${ id }` )
			const th = d.thresholds
			const filter = this.filter()
			const rows = ( d.items as any[] ).filter( x => filter === 'all' || ( filter === 'shown' ? [ 'critical', 'shown' ].includes( x.tier ) : x.tier === filter ) )
			return [
				head,
				... this.error_blocks(),
				{ kind: 'p', style: 'stats', items: [
					stat( 'критично', d.tiers.critical ), stat( 'показывать', d.tiers.shown ),
					stat( 'ниже порога', d.tiers.below_floor ), stat( 'отсеяно до ИИ', d.tiers.below_pre ),
					stat( 'пар с ИИ-проверкой', `${ d.llm.pairs_with_llm } из ${ d.llm.pairs }`, 'LLM вызывается только для пар, у которых S_pre выше порога t_pre' ),
					stat( 'порог показа / критичности', `${ th.t_floor } / ${ th.t_crit }` ),
					{ kind: 'select', value: filter, set: next => this.filter( next ), options: { shown: 'показываемые', critical: 'критичные', below_floor: 'ниже порога', all: 'все' } },
				] },
				{ kind: 'table', head: [ '#', 'S', 'Уровень', 'Угроза / возможность', 'Каналы', 'Сюжет' ], rows: rows.map( ( x, i ) => ( {
					open: this.open() === x.story_id,
					click: () => this.open( this.open() === x.story_id ? null : x.story_id ),
					detail: this.open() === x.story_id
						? $bog_agentalfa_alfa_web_rating_result_blocks( store.json( `/rating/${ store.ds() }/result/${ id }/${ x.story_id }` ), id, x.story_id )
						: [],
					cells: [
						[ text( i + 1, 'muted' ) ],
						[ { kind: 'bar', value: x.S, marks: [ th.t_floor, th.t_crit ], tone: $bog_agentalfa_alfa_web_rating_bar_tone( x.tier ) }, text( x.llm_called ? 'ИИ' : 'без ИИ', 'muted' ) ],
						[ $bog_agentalfa_alfa_web_rating_tier( x.tier ), ... x.needs_review ? [ tag( 'проверить', 'warn' ) ] : [] ],
						[ $bog_agentalfa_alfa_web_rating_direction( x.direction ) ],
						( [ 'R_factor', 'R_ins', 'R_tag' ] as const ).flatMap( k => [ text( $bog_agentalfa_alfa_web_rating_channels[ k ], 'muted' ), { kind: 'bar', value: x.channels[ k ], width: 80, tone: 'mini' } as Inline ] ),
						[ text( x.title, 'b' ), text( `${ x.story_id } · изданий ${ x.n_outlets } · свежесть ${ x.freshness.toFixed( 2 ) }`, 'muted' ) ],
					],
				} ) ) },
				... rows.length ? [] : [ { kind: 'p', style: 'muted', items: [ 'Нет оценок в этой категории.' ] } as Block ],
			]
		}

	}

	const labels = [ 'не важно', 'фон', 'стоит прочитать', 'важно' ]

	export class $bog_agentalfa_alfa_web_rating_quality extends $bog_agentalfa_alfa_web_rating_doc {

		@ $mol_mem
		k( next?: string ) {
			return next ?? '5'
		}

		@ $mol_mem
		data() {
			try {
				return this.store().json< any >( `/rating/${ this.store().ds() }/eval?k=${ this.k() }` )
			} catch( error: any ) {
				$mol_fail_catch( error )
				return { error: error.message }
			}
		}

		override blocks(): Block[] {
			const d = this.data()
			const head: Block = { kind: 'p', style: 'between', items: [
				text( 'Качество рейтинга на эталонной разметке', 'b' ),
				{ kind: 'select', value: this.k(), set: next => this.k( next ), options: { '3': 'Precision@3', '5': 'Precision@5', '7': 'Precision@7', '10': 'Precision@10' } },
			] }
			if( d.error ) return [ head, { kind: 'alert', text: d.error }, { kind: 'p', style: 'muted', items: [ 'Эталонная разметка есть у набора «Мок-данные news_rating»; оценки появляются после запуска конвейера.' ] } ]
			const m = d.metrics
			const k = this.k()
			return [
				head,
				{ kind: 'p', style: 'muted', items: [ `${ d.note } Критерии: сюжеты с меткой «важно» не должны пропадать, шум (метка 0) не должен попадать в показ, верно определять угрозу/возможность.` ] },
				{ kind: 'p', style: 'stats', items: [
					stat( `Precision@${ k }`, m.mean_precision_at_k.toFixed( 2 ), 'доля важных (метка ≥ 2) среди первых K показываемых' ),
					stat( 'nDCG@10', m.mean_ndcg_10.toFixed( 2 ) ),
					stat( 'Recall «важно» (метка 3)', m.recall_label3 ?? '—' ),
					stat( 'утечки шума', `${ m.noise_leaks } из ${ m.noise_total }`, 'сюжеты с меткой 0, попавшие в показ' ),
					stat( 'угроза/возможность верно', d.direction_accuracy == null ? '—' : `${ Math.round( d.direction_accuracy * 100 ) }%`, `по ${ d.direction_n } размеченным парам` ),
					stat( 'пар с ИИ-проверкой', `${ Math.round( m.llm_pairs_share * 100 ) }%` ),
				] },
				{ kind: 'section', title: 'По компаниям', blocks: [ { kind: 'table', head: [ 'Компания', 'Precision@K', 'nDCG@10', 'Recall метки 3', 'Утечки шума', 'Показывается', 'Критично' ],
					rows: Object.entries( m.per_company as Record< string, any > ).map( ( [ c, v ] ) => ( { cells: [
						[ link( c, $bog_agentalfa_alfa_web_rating_nav( 'rank', { rcompany: c } ) ) ], [ text( v.precision_at_k ) ], [ text( v.ndcg_10 ) ],
						[ text( v.recall_label3 ?? '—' ) ], [ text( `${ v.noise_leaks } / ${ v.noise_total }` ) ], [ text( v.n_shown ) ], [ text( v.n_critical ) ],
					] } ) ) } ] },
				{ kind: 'section', title: 'Матрица: метка эксперта против итогового уровня', blocks: [
					{ kind: 'p', style: 'muted', items: [ 'Ячейка: метка эксперта 0–3, ● — критично, ○ — показывать, S — оценка. Красным — расхождение (важное не показано / шум показан).' ] },
					{ kind: 'table', head: [ 'Сюжет', ... d.companies ], rows: d.matrix.map( ( r: any ) => ( { cells: [
						[ r.story_id ? link( r.key, $bog_agentalfa_alfa_web_rating_nav( 'stories', { rstory: r.story_id } ) ) : text( r.key ), text( r.title.slice( 0, 54 ), 'muted' ) ],
						... d.companies.map( ( c: string ) => {
							const x = r.cells[ c ]
							const shown = x.tier === 'critical' || x.tier === 'shown'
							const bad = ( x.label >= 2 && !shown ) || ( x.label === 0 && shown )
							const mark = x.tier === 'critical' ? '●' : x.tier === 'shown' ? '○' : ''
							return [ { kind: 'tag', text: `${ x.label }${ mark }`, tone: bad ? 'warn' : shown ? 'co' : '', hint: labels[ x.label ] } as Inline, text( x.S == null ? '' : x.S.toFixed( 2 ), 'muted' ) ]
						} ),
					] } ) ) },
				] },
			]
		}

	}

	export class $bog_agentalfa_alfa_web_rating_resources extends $bog_agentalfa_alfa_web_rating_doc {

		@ $mol_mem
		tab( next?: string ) {
			return next ?? 'factors'
		}

		@ $mol_mem
		facet( next?: string ) {
			return next ?? 'PROPERTY'
		}

		override blocks(): Block[] {
			const r = this.store().resources()
			const tabs = {
				factors: `Факторы риска (${ r.factors.factors.length }/${ r.factors.max_factors })`,
				tags_spec: 'Теги (новая система, SPEC_tags)',
				tags: `Теги (старая система, ${ r.tags.tags.length }/${ r.tags.max_tags })`,
				scales: 'Шкалы оценок ИИ', questionnaire: 'Анкета', scoring: 'Параметры', priors: 'Приоры и подсказки',
			}
			const blocks: Block[] = [
				{ kind: 'p', style: 'between', items: [
					text( 'Справочники (JSON)', 'b' ),
					text( r.validation.length ? `ошибок валидации: ${ r.validation.length }` : 'справочники валидны', r.validation.length ? 'warn' : 'ok' ),
					{ kind: 'select', value: this.tab(), set: next => this.tab( next ), options: tabs },
				] },
				{ kind: 'p', style: 'muted', items: [ `Вся «семантика» лежит в файлах ${ r.root }; код её не содержит. Текущие списки — временные (placeholder): их заменят командой словарей без правок кода.` ] },
				... r.validation.map( ( e: string ) => ( { kind: 'alert', text: e } as Block ) ),
			]
			switch( this.tab() ) {
				case 'factors':
					return [ ... blocks, ... r.factors.categories.map( ( c: any ) => {
						const fs = r.factors.factors.filter( ( f: any ) => f.category === c.id )
						return { kind: 'section', title: `${ c.name } (${ c.steeple }) · ${ fs.length }`, blocks: [ { kind: 'table', rows: fs.map( ( f: any ) => ( { cells: [
							[ text( f.name, 'b' ), text( f.id, 'mono' ) ],
							[ ... f.kind === 'category_residual' ? [ tag( 'остаток категории', 'ai' ) ] : [], text( f.description, 'small' ),
								... f.examples?.length ? [ text( `Примеры: ${ f.examples.join( '; ' ) }`, 'muted' ) ] : [] ],
						] } ) ) } ] } as Block
					} ) ]
				case 'tags_spec': {
					const d = this.store().json< any >( '/rating/tags_spec' )
					const facets = $bog_agentalfa_alfa_web_tags_facets
					return [ ... blocks, { kind: 'p', style: 'muted', items: [ `Словарь фиксированных тегов новой системы (${ d.tags.length }): теги компании и «группы, которую затрагивает новость». Предки (·) добавляются только компании.` ] },
						... d.facets.map( ( id: string ) => ( { kind: 'section', title: facets[ id ] ?? id, blocks: [ { kind: 'table', rows: d.tags.filter( ( t: any ) => t.facet === id ).map( ( t: any ) => ( { cells: [
							[ text( `${ t.parent ? '· ' : '' }${ t.code }`, 'mono' ) ], [ text( t.description ) ], [ ... t.exclusive_group ? [ tag( `взаимоисключающие: ${ t.exclusive_group }`, '' ) ] : [] ],
						] } ) ) } ] } as Block ) ) ]
				}
				case 'tags': {
					const facet = r.tags.facets.find( ( x: any ) => x.id === this.facet() ) ?? r.tags.facets[ 0 ]
					const counts: Record< string, number > = {}
					r.tags.tags.forEach( ( t: any ) => counts[ t.facet ] = ( counts[ t.facet ] || 0 ) + 1 )
					return [ ... blocks, { kind: 'section', title: 'Фасеты + деревья + SPECIAL', tools: [
						{ kind: 'select', value: facet.id, set: next => this.facet( next ), options: Object.fromEntries( r.tags.facets.map( ( x: any ) => [ x.id, `${ $bog_agentalfa_alfa_web_rating_facets[ x.id ] ?? x.id } ${ counts[ x.id ] ?? 0 }/${ x.budget }` ] ) ) },
					], blocks: [
						{ kind: 'p', style: 'muted', items: [ `${ facet.source }${ facet.roles ? ` · роли: ${ facet.roles.join( ', ' ) }` : '' }. Сходство тегов одного фасета — по дереву (Ву–Палмер); SPECIAL(text) — свободный текст ≤ ${ r.tags.special.max_per_company } на компанию, сравнивается эмбеддингами.` ] },
						{ kind: 'table', rows: r.tags.tags.filter( ( t: any ) => t.facet === facet.id ).map( ( t: any ) => ( { cells: [
							[ text( `${ '· '.repeat( Math.max( 0, t.depth - 1 ) ) }${ t.id.split( '.' ).slice( 1 ).join( '.' ) }`, 'mono' ) ],
							[ text( t.name ), ... t.aliases.length ? [ text( t.aliases.join( ', ' ), 'muted' ) ] : [] ],
						] } ) ) },
					] } ]
				}
				case 'scales':
					return [ ... blocks, { kind: 'p', style: 'muted', items: [ 'ИИ выбирает только уровень из таблицы; число берёт код из этого файла. Таблицы целиком подставляются в промпты.' ] },
						... Object.entries( r.scales.scales as Record< string, any > ).map( ( [ id, s ] ) => ( { kind: 'section', title: `${ id } · ${ s.type }`, blocks: [
							{ kind: 'p', items: [ `${ s.description }${ s.usage ? ` ${ s.usage }` : '' }` ] },
							{ kind: 'table', head: [ s.type === 'nominal' ? 'code' : 'level', 'значение', 'метка', 'когда выбирать', 'пример' ], rows: s.levels.map( ( l: any ) => ( { cells: [
								[ text( l.level ?? l.code, 'mono' ) ], [ text( l.value ?? '—' ) ], [ text( l.label ) ], [ text( l.criteria, 'small' ) ], [ text( l.example, 'muted' ) ],
							] } ) ) },
						] } as Block ) ) ]
				case 'questionnaire':
					return [ ... blocks, ... r.questionnaire.questions.map( ( q: any ) => ( { kind: 'json', title: `${ q.id} ${ q.text } · ${ q.type }${ q.required ? ' · обязательный' : '' }${ q.tier === 'extra' ? ' · уточняющий' : '' }`, value: q } as Block ) ) ]
				case 'scoring':
					return [ ... blocks, { kind: 'section', title: 'scoring.json — веса, пороги, режимы', blocks: [ { kind: 'pre', text: $bog_agentalfa_alfa_web_doc_json( r.scoring ) } ] } ]
				default:
					return [ ... blocks,
						{ kind: 'section', title: 'Отраслевые приоры зависимости от факторов (industry_priors.json)', blocks: [ { kind: 'pre', text: $bog_agentalfa_alfa_web_doc_json( r.priors ) } ] },
						{ kind: 'section', title: 'Подсказки факторов по типу события (event_type_hints.json)', blocks: [ { kind: 'pre', text: $bog_agentalfa_alfa_web_doc_json( r.hints ) } ] },
					]
			}
		}

	}

	export class $bog_agentalfa_alfa_web_rating_llm extends $bog_agentalfa_alfa_web_rating_doc {

		override blocks(): Block[] {
			const d = this.store().poll< any >( `/rating/${ this.store().ds() }/llm` )
			const spent = d.budget.spent_today_rub
			return [
				{ kind: 'p', items: [ text( 'Журнал вызовов LLM', 'b' ) ] },
				{ kind: 'p', style: 'stats', items: [
					stat( 'вызовов', d.total.calls ), stat( 'из кэша', d.total.cached ),
					stat( 'токенов', d.total.tokens.toLocaleString( 'ru' ) ), stat( '₽ по API (всего)', d.total.cost_rub ),
					text( `Дневной бюджет модуля: ${ spent.toFixed( 2 ) } из ${ d.budget.daily_rub } ₽`, 'small' ),
					{ kind: 'bar', value: spent, max: d.budget.daily_rub, width: 220, tone: spent > d.budget.daily_rub * 0.8 ? 'bad' : 'ok', label: `${ spent.toFixed( 2 ) } ₽` },
				] },
				{ kind: 'section', title: 'По задачам', blocks: [ { kind: 'table', head: [ 'Задача', 'Модель (роль)', 'Вызовов', 'Из кэша', 'Токенов вх. / исх.', '₽', 'Среднее время' ],
					rows: d.by_task.map( ( t: any ) => ( { cells: [
						[ text( t.task, 'mono' ) ], [ text( t.role ) ], [ text( t.calls ) ], [ text( t.cached ) ],
						[ text( `${ t.tokens_in.toLocaleString( 'ru' ) } / ${ t.tokens_out.toLocaleString( 'ru' ) }` ) ], [ text( t.cost_rub ) ],
						[ text( t.calls - t.cached > 0 ? `${ ( t.latency_ms / ( t.calls - t.cached ) / 1000 ).toFixed( 1 ) } с` : '—' ) ],
					] } ) ) } ] },
				{ kind: 'section', title: 'Последние вызовы', blocks: [ { kind: 'table', head: [ 'Время', 'Задача', 'Метка', 'Модель', 'Токены', '₽', 'мс', '' ],
					rows: d.recent.map( ( r: any ) => ( { cells: [
						[ text( new Date( r.ts * 1000 ).toLocaleTimeString( 'ru' ) ) ], [ text( r.task, 'mono' ) ], [ text( r.tag, 'muted' ) ], [ text( r.model ) ],
						[ text( `${ r.tokens_in }/${ r.tokens_out }` ) ], [ text( r.cost_rub.toFixed( 3 ) ) ], [ text( r.latency_ms ) ], [ text( r.cached ? 'кэш' : '' ) ],
					] } ) ) } ] },
			]
		}

	}

	export class $bog_agentalfa_alfa_web_rating_jobs extends $bog_agentalfa_alfa_web_rating_doc {

		override blocks(): Block[] {
			const jobs = this.store().poll< any[] >( '/rating/jobs' )
			return [
				{ kind: 'p', items: [ text( 'Задачи', 'b' ) ] },
				{ kind: 'table', head: [ 'Задача', 'Набор', 'Статус', 'Запущена', 'Завершена', 'Итог' ], rows: jobs.map( j => ( { cells: [
					[ link( $bog_agentalfa_alfa_web_rating_job_kinds[ j.kind ] ?? j.kind, $bog_agentalfa_alfa_web_rating_nav( 'jobs', { rjob: j.job_id } ) ), text( j.job_id, 'mono' ) ],
					[ text( j.dataset ) ],
					[ tag( j.status, j.status === 'done' ? 'co' : j.status === 'error' ? 'warn' : 'news' ) ],
					[ text( date( j.created ), 'small' ) ], [ text( date( j.finished ), 'small' ) ],
					[ text( j.summary?.error ?? ( j.summary?.llm ? `LLM: ${ j.summary.llm.calls_uncached } вызовов, ${ j.summary.llm.cost_rub } ₽` : '' ), 'small' ) ],
				] } ) ) },
				... jobs.length ? [] : [ { kind: 'p', style: 'muted', items: [ 'Задач ещё не было — запустите конвейер на вкладке «Обзор».' ] } as Block ],
			]
		}

	}

	export class $bog_agentalfa_alfa_web_rating_job extends $bog_agentalfa_alfa_web_rating_doc {

		id() {
			return this.$.$mol_state_arg.value( 'rjob' ) ?? ''
		}

		override blocks(): Block[] {
			const meta = this.store().poll< any >( `/rating/jobs/${ this.id() }` )
			return [
				{ kind: 'p', items: [ text( $bog_agentalfa_alfa_web_rating_job_kinds[ meta.kind ] ?? meta.kind, 'b' ), text( meta.dataset, 'muted' ) ] },
				this.job_log( this.id() ),
				... meta.summary && Object.keys( meta.summary ).length ? [ { kind: 'section', title: 'Итог', blocks: [ { kind: 'pre', text: $bog_agentalfa_alfa_web_doc_json( meta.summary ) } ] } as Block ] : [],
			]
		}

	}

	export class $bog_agentalfa_alfa_web_rating_profile extends $bog_agentalfa_alfa_web_rating_doc {

		id() {
			return this.$.$mol_state_arg.value( 'rprofile' ) ?? ''
		}

		new_tags( store: $bog_agentalfa_alfa_web_rating_store, id: string ): Block[] {
			try {
				return $bog_agentalfa_alfa_web_tags_blocks_or_wait( store.poll< any >( `/rating/${ store.ds() }/profiles/${ id }/tags` ) )
			} catch( error: any ) {
				$mol_fail_catch( error )
				return [ { kind: 'alert', text: `Теги по новой системе недоступны: ${ error.message }` } ]
			}
		}

		override blocks(): Block[] {
			const store = this.store()
			const p = store.json< any >( `/rating/${ store.ds() }/profiles/${ this.id() }` )
			const questions: Record< string, any > = Object.fromEntries( store.resources().questionnaire.questions.map( ( q: any ) => [ q.id, q ] ) )
			const by_facet: Record< string, any[] > = {}
			p.tags_view.forEach( ( t: any ) => ( by_facet[ t.facet ] ||= [] ).push( t ) )
			const by_category: Record< string, any[] > = {}
			p.dependency_view.forEach( ( d: any ) => ( by_category[ d.category ] ||= [] ).push( d ) )
			const categories: Record< string, string > = { SOC: 'Социальные', TECH: 'Технологические', ECON: 'Экономические', ENV: 'Экологические', POL: 'Политические', LEG: 'Правовые', ETH: 'Этические' }
			return [
				{ kind: 'p', style: 'between', items: [
					text( `${ p.company_id } · версия профиля ${ p.profile_version } · полнота анкеты ${ Math.round( p.completeness * 100 ) }%`, 'muted' ),
					link( 'Рейтинг сюжетов →', $bog_agentalfa_alfa_web_rating_nav( 'rank', { rcompany: this.id() } ) ),
				] },
				{ kind: 'section', title: 'Описание (ИИ по ответам анкеты)', blocks: [
					{ kind: 'p', items: [ p.description ] },
					... p.flags?.length ? [ { kind: 'p', items: p.flags.map( ( f: string ) => tag( f, 'warn' ) ) } as Block ] : [],
				] },
				{ kind: 'section', title: `Вектор зависимости от факторов риска (${ p.dependency_view.length })`, blocks: [
					{ kind: 'p', style: 'muted', items: [ 'Насколько изменения фактора могут повлиять на бизнес — в любую сторону. Шкала 0–4 из scales.json; источник уровня: правила анкеты (high) → отраслевой приор (medium) → оценка ИИ (low).' ] },
					... Object.entries( by_category ).map( ( [ cat, items ] ) => ( { kind: 'section', title: categories[ cat ] ?? cat, blocks: [ { kind: 'table', rows: items.map( d => ( { cells: [
						[ text( d.name, 'b' ), text( d.factor, 'mono' ) ],
						[ { kind: 'levels', level: d.level } as Inline, text( `${ d.level }/4`, 'small' ) ],
						[ { kind: 'bar', value: d.value, width: 100 } as Inline ],
						[ tag( ...( $bog_agentalfa_alfa_web_rating_confidence[ d.confidence ] ?? [ d.confidence, '' ] ) ) ],
						d.why.map( ( w: string ) => text( w, 'muted' ) ),
					] } ) ) } ] } as Block ) ),
					... p.low_confidence_factors?.length ? [ { kind: 'alert', text: `Низкая уверенность по важным факторам (кандидаты на уточняющий вопрос): ${ p.low_confidence_factors.join( ', ' ) }` } as Block ] : [],
				] },
				{ kind: 'section', title: 'Теги компании — новая система (SPEC_tags)', blocks: this.new_tags( store, this.id() ) },
				{ kind: 'section', title: `Теги анкеты — старая система (${ p.tags_view.length }) и SPECIAL (${ p.special.length })`, blocks: [
					... Object.entries( by_facet ).map( ( [ facet, tags ] ) => ( { kind: 'p', items: [
						text( $bog_agentalfa_alfa_web_rating_facets[ facet ] ?? facet, 'b' ),
						... tags.map( t => ( { kind: 'tag', tone: t.source === 'llm' ? 'ai' : 'co', hint: `${ t.tag } · вес ${ t.weight.toFixed( 2 ) } · уверенность ${ t.confidence }`,
							text: `${ t.name }${ t.role ? ` (${ t.role === 'INPUT' ? 'покупает' : 'продаёт' })` : '' }${ t.weight < 1 ? ` ${ Math.round( t.weight * 100 ) }%` : '' }` } as Inline ) ),
					] } as Block ) ),
					{ kind: 'h', text: 'SPECIAL — особенности, не выражаемые тегами (эмбеддинги)' },
					... p.special.length ? p.special.map( ( s: any ) => ( { kind: 'p', style: 'claim', items: [ tag( 'SPECIAL', 'ai' ), s.text, text( s.evidence.join( ' ' ), 'muted' ) ] } as Block ) ) : [ { kind: 'p', style: 'muted', items: [ 'нет' ] } as Block ],
					... p.suggested_tags?.length ? [ { kind: 'json', title: 'Предложенные ИИ теги (низкая уверенность — не применены)', value: p.suggested_tags } as Block ] : [],
				] },
				{ kind: 'section', title: 'Ответы анкеты', blocks: [ { kind: 'table', rows: Object.entries( p.answers ).map( ( [ k, v ] ) => ( { cells: [
					[ text( k, 'mono' ) ], [ text( questions[ k ]?.text ?? '' ) ], [ text( typeof v === 'string' ? v : JSON.stringify( v ), 'small' ) ],
				] } ) ) } ] },
				{ kind: 'json', title: 'Профиль как JSON', value: { ... p, tags_view: undefined, dependency_view: undefined } },
			]
		}

	}

	export class $bog_agentalfa_alfa_web_rating_story extends $bog_agentalfa_alfa_web_rating_doc {

		id() {
			return this.$.$mol_state_arg.value( 'rstory' ) ?? ''
		}

		@ $mol_mem
		open( next?: string | null ) {
			return next ?? null
		}

		news_tags( store: $bog_agentalfa_alfa_web_rating_store, id: string ): Block[] {
			const facets = $bog_agentalfa_alfa_web_tags_facets
			try {
				const t = store.json< any >( `/rating/${ store.ds() }/stories/${ id }/tags` )
				if( t.audience_scope === 'universal' ) return [ { kind: 'p', style: 'muted', items: [ 'Макрособытие: адресовано всем, тегов нет.' ] } ]
				const by: Record< string, any[] > = {}
				t.fixed.forEach( ( x: any ) => ( by[ x.facet ] ||= [] ).push( x ) )
				return [
					... Object.entries( by ).map( ( [ f, rows ] ) => ( { kind: 'p', items: [ text( facets[ f ] ?? f, 'b' ), ... rows.map( x => tag( x.code, 'news', x.description ) ) ] } as Block ) ),
					... t.specials.map( ( x: any ) => ( { kind: 'p', style: 'claim', items: [ tag( 'SPECIAL', 'ai' ), x.text, ... x.implied.map( ( y: any ) => tag( `${ y.code } ${ y.p.toFixed( 2 ) }`, '', y.description ) ) ] } as Block ) ),
					... t.rejected_specials.map( ( x: any ) => ( { kind: 'p', items: [ tag( x.reason_text, 'warn' ), text( x.text, 'muted' ) ] } as Block ) ),
					... t.fixed.length || t.specials.length ? [] : [ { kind: 'p', style: 'muted', items: [ 'нет' ] } as Block ],
				]
			} catch( error: any ) {
				$mol_fail_catch( error )
				return [ { kind: 'alert', text: `Теги по новой системе недоступны: ${ error.message }` } ]
			}
		}

		override blocks(): Block[] {
			const store = this.store()
			const s = store.json< any >( `/rating/${ store.ds() }/stories/${ this.id() }` )
			const roles: Record< string, string > = { main: 'главная', representative: 'издание', update: 'обновление', repeat: 'повтор' }
			return [
				{ kind: 'p', items: [
					text( s.story_id, 'mono' ), tag( event_types[ s.event_type ] ?? s.event_type ),
					... s.categories.map( ( c: string ) => tag( c, 'news' ) ),
					tag( story_states[ s.status ] ?? s.status ), tag( `горизонт: ${ s.horizon }` ),
					tag( `достоверность: ${ s.certainty.label ?? s.certainty.level }`, s.certainty.level >= 3 ? 'co' : 'warn' ),
					text( `карточка v${ s.card_version }`, 'muted' ),
					... s.previous_story_id ? [ link( `связан с ${ s.previous_story_id }`, $bog_agentalfa_alfa_web_rating_nav( 'stories', { rstory: s.previous_story_id } ) ) ] : [],
					... s.flags.map( ( f: string ) => tag( f, 'warn' ) ),
				] },
				{ kind: 'section', title: 'Карточка сюжета', blocks: [
					{ kind: 'p', items: [ s.lead ] },
					... s.facts.length ? [
						{ kind: 'h', text: 'Факты с дословными цитатами' } as Block,
						... s.facts.map( ( f: any ) => ( { kind: 'p', style: 'claim', items: [
							tag( f.kind, f.kind === 'fact' ? 'co' : 'warn' ), f.text, text( `«${ f.quote }»`, 'muted' ), text( `статья ${ f.article_id }`, 'mono' ),
						] } as Block ) ),
					] : [],
				] },
				{ kind: 'section', title: `Статьи (${ s.articles.length }) — как склеены`, blocks: [
					{ kind: 'table', head: [ 'Издание', 'Заголовок', 'Роль', 'Совпадение', 'Время' ], rows: s.articles.map( ( a: any ) => ( {
						open: this.open() === a.article_id,
						click: () => this.open( this.open() === a.article_id ? null : a.article_id ),
						detail: this.open() === a.article_id ? [ { kind: 'p', items: [ text( a.summary, 'muted' ) ] }, { kind: 'p', items: [ a.text ] } ] as Block[] : [],
						cells: [
							[ text( a.source_name || a.source ) ], [ text( a.title ) ],
							[ tag( roles[ a.role ] ?? a.role, a.role === 'main' ? 'co' : a.role === 'update' ? 'news' : '' ) ],
							[ text( a.same_event_level == null ? '—' : `уровень ${ a.same_event_level }`, 'small' ) ],
							[ text( date( a.published_at ), 'small' ) ],
						],
					} ) ) },
					{ kind: 'p', style: 'muted', items: [ `Изданий: ${ s.n_outlets } · «громкость» события (не входит в релевантность): ${ s.importance_prior }` ] },
				] },
				{ kind: 'section', title: 'Вектор влияния сюжета на факторы риска (без знака)', blocks: [
					{ kind: 'p', style: 'muted', items: [ 'Сила: 0 нет · 1 фоновое · 2 заметное · 3 сильное · 4 экстремальное (шкала impact_magnitude). Направление не оценивается: угроза это или возможность решается для конкретной компании.' ] },
					s.impact_view.length ? { kind: 'table', rows: s.impact_view.map( ( f: any ) => ( { cells: [
						[ text( f.name, 'b' ), text( f.factor, 'mono' ) ],
						[ { kind: 'levels', level: f.level } as Inline, text( `${ f.level }/4` ) ],
						[ text( f.why, 'small' ), ... f.quote ? [ text( `«${ f.quote }»`, 'muted' ) ] : [], ... f.flags.map( ( x: string ) => tag( x, 'warn' ) ) ],
					] } ) ) } : { kind: 'p', style: 'muted', items: [ `Фактор не затронут${ s.flags.includes( 'noise' ) ? ' — шум (не про бизнес)' : '' }.` ] },
				] },
				{ kind: 'section', title: 'Теги сюжета — новая система (SPEC_tags)', blocks: this.news_tags( store, this.id() ) },
				{ kind: 'section', title: 'Адресат: кому адресовано событие (старая система)', blocks: [
					... s.audience_scope === 'universal'
						? [ { kind: 'p', items: [ 'Касается всех компаний (макрособытие) — канал тегов не используется.' ] } as Block ]
						: s.audience_view.map( ( clause: any[], i: number ) => ( { kind: 'p', items: [
							... i ? [ text( 'ИЛИ', 'muted' ) ] : [],
							... clause.flatMap( ( it: any, j: number ) => [ ... j ? [ text( 'И', 'muted' ) ] : [], tag( `${ it.name }${ it.role ? ` (${ it.role })` : '' }`, 'news' ) ] ),
						] } as Block ) ),
					... s.special_audience.length ? [
						{ kind: 'h', text: 'SPECIAL-адресат (эмбеддинги)' } as Block,
						... s.special_audience.map( ( t: string ) => ( { kind: 'p', items: [ tag( 'SPECIAL', 'ai' ), t ] } as Block ) ),
					] : [],
				] },
				{ kind: 'section', title: `Инсайты — возможности (${ s.insights.length })`, blocks: s.insights.length ? s.insights.map( ( i: any ) => ( { kind: 'p', style: 'claim', items: [
					text( i.content, 'b' ),
					text( `адресат: ${ i.audience.length ? i.audience.map( ( cl: any[] ) => cl.map( x => x.tag.split( '.' ).pop() ).join( ' И ' ) ).join( ' ИЛИ ' ) : 'для всех' }`, 'muted' ),
				] } as Block ) ) : [ { kind: 'p', style: 'muted', items: [ 'нет' ] } ] },
				{ kind: 'section', title: 'Оценки для компаний', blocks: [
					s.scores.length ? { kind: 'table', rows: s.scores.map( ( r: any ) => ( { cells: [
						[ link( r.company_id, $bog_agentalfa_alfa_web_rating_nav( 'rank', { rcompany: r.company_id } ) ) ],
						[ { kind: 'bar', value: r.S, tone: $bog_agentalfa_alfa_web_rating_bar_tone( r.tier ) } as Inline ],
						[ $bog_agentalfa_alfa_web_rating_tier( r.tier ) ], [ $bog_agentalfa_alfa_web_rating_direction( r.direction ) ],
					] } ) ) } : { kind: 'p', style: 'muted', items: [ 'Оценок нет — запустите оценку.' ] },
				] },
				{ kind: 'json', title: 'Сюжет как JSON', value: { ... s, articles: undefined, impact_view: undefined, audience_view: undefined } },
			]
		}

	}

	export class $bog_agentalfa_alfa_web_rating_onboard extends $bog_agentalfa_alfa_web_rating_doc {

		@ $mol_mem
		company_id( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		name( next?: string ) {
			return next ?? ''
		}

		@ $mol_mem
		answers( next?: Record< string, any > ) {
			return next ?? {}
		}

		@ $mol_mem
		more( next?: boolean ) {
			return next ?? false
		}

		@ $mol_mem
		sample( next?: string ) {
			return next ?? ''
		}

		load_sample( id: string ) {
			this.sample( id )
			if( !id ) return
			const r = this.store().json< any >( `/rating/${ this.store().ds() }/answers/${ id }` )
			this.answers( r.answers )
			this.name( r.name )
			this.company_id( id + '_copy' )
		}

		set( id: string, value: any ) {
			this.answers( { ... this.answers(), [ id ]: value } )
		}

		submit() {
			this.guard( () => {
				const clean = Object.fromEntries( Object.entries( this.answers() ).filter( ( [ , v ] ) =>
					v !== '' && v != null && !( Array.isArray( v ) && !v.length ) && !( typeof v === 'object' && !Array.isArray( v ) && !Object.keys( v ).length ) ) )
				this.store().start( { kind: 'onboard', company: { company_id: this.company_id().trim(), name: this.name().trim(), answers: clean } } )
				this.$.$mol_state_arg.go( $bog_agentalfa_alfa_web_rating_nav( 'overview' ) )
			} )
		}

		question( q: any, tags: any[] ): Block {
			const value = this.answers()[ q.id ]
			const options: any[] = q.options ?? []
			let items: Inline[]
			if( q.type === 'single' ) {
				items = options.map( o => ( { kind: 'button', text: `${ value === o.value ? '● ' : '' }${ o.label }`, click: () => this.set( q.id, value === o.value ? undefined : o.value ) } as Inline ) )
			} else if( q.type === 'multi' ) {
				const cur: string[] = value ?? []
				items = options.map( o => ( { kind: 'button', text: `${ cur.includes( o.value ) ? '✓ ' : '' }${ o.label }`,
					click: () => this.set( q.id, cur.includes( o.value ) ? cur.filter( x => x !== o.value ) : [ ... cur, o.value ] ) } as Inline ) )
			} else if( q.type === 'shares' ) {
				const cur: Record< string, number > = value ?? {}
				const total = Object.values( cur ).reduce( ( a, b ) => a + ( Number( b ) || 0 ), 0 )
				items = [
					... options.flatMap( o => [ text( o.label ), { kind: 'number', value: cur[ o.value ] ?? 0, set: next => this.set( q.id, { ... cur, [ o.value ]: next } ) } as Inline ] ),
					text( `сумма: ${ total }% (нужно 100%)`, Math.abs( total - 100 ) <= 5 ? 'ok' : 'warn' ),
				]
			} else if( q.type === 'tags' ) {
				const cur: any[] = value ?? []
				const facet_tags = tags.filter( t => q.facets.includes( t.facet ) )
				items = [
					... cur.flatMap( ( c, i ) => [
						tag( tags.find( t => t.id === c.tag )?.name ?? c.tag ),
						... q.with_role ? [ { kind: 'select', value: c.role ?? 'INPUT', options: { INPUT: 'покупаем', OUTPUT: 'продаём' },
							set: next => this.set( q.id, cur.map( ( x, j ) => j === i ? { ... x, role: next } : x ) ) } as Inline ] : [],
						... q.with_share ? [ { kind: 'number', value: c.share ?? 0, set: next => this.set( q.id, cur.map( ( x, j ) => j === i ? { ... x, share: next } : x ) ) } as Inline ] : [],
						{ kind: 'button', text: '×', click: () => this.set( q.id, cur.filter( ( _, j ) => j !== i ) ) } as Inline,
					] ),
					... cur.length < ( q.max_choices ?? 99 ) ? [ { kind: 'select', value: '', set: next => next && this.set( q.id, [ ... cur, { tag: next, ... q.with_role ? { role: 'INPUT' } : {}, ... q.with_share ? { share: 100 } : {} } ] ),
						options: { '': '+ добавить…', ... Object.fromEntries( facet_tags.map( t => [ t.id, `${ '· '.repeat( Math.max( 0, t.depth - 1 ) ) }${ t.name }` ] ) ) } } as Inline ] : [],
				]
			} else {
				items = [ { kind: 'textarea', value: value ?? '', set: next => this.set( q.id, next ) } ]
			}
			return { kind: 'section', title: q.text, tools: [ text( `${ q.id }${ q.required ? ' · обязательный' : '' }`, 'muted' ) ], blocks: [
				... q.help ? [ { kind: 'p', style: 'muted', items: [ q.help ] } as Block ] : [],
				{ kind: 'p', items },
			] }
		}

		override blocks(): Block[] {
			const store = this.store()
			const res = store.resources()
			const existing = store.companies().filter( c => c.has_answers || c.has_profile )
			const questions: any[] = res.questionnaire.questions
			const shown = questions.filter( q => this.more() || q.tier === 'core' )
			return [
				{ kind: 'p', style: 'muted', items: [ 'Анкета — единственный источник вопросов (resources/questionnaire.json): ответы превращаются в теги и уровни зависимости от факторов риска, свободный ответ — в SPECIAL.' ] },
				... this.error_blocks(),
				{ kind: 'section', title: 'Компания', blocks: [
					{ kind: 'p', items: [ text( 'Идентификатор (латиница, без пробелов)' ), { kind: 'string', value: this.company_id(), set: next => this.company_id( next ), hint: 'B7' } ] },
					{ kind: 'p', items: [ text( 'Название' ), { kind: 'string', value: this.name(), set: next => this.name( next ) } ] },
					{ kind: 'p', items: [ text( 'Заполнить по образцу' ), { kind: 'select', value: this.sample(), set: next => { $mol_wire_async( this ).load_sample( next ) },
						options: { '': '— пустая анкета —', ... Object.fromEntries( existing.map( c => [ c.id, c.name || c.id ] ) ) } } ] },
				] },
				... shown.map( q => this.question( q, res.tags.tags ) ),
				{ kind: 'p', items: [
					{ kind: 'check', text: `показать уточняющие вопросы (${ questions.filter( q => q.tier !== 'core' ).length })`, checked: this.more(), set: next => this.more( next ) },
					{ kind: 'button', major: true, text: 'Построить профиль', enabled: /^[A-Za-z0-9_\-]+$/.test( this.company_id().trim() ), click: () => this.submit() },
				] },
			]
		}

	}

}
