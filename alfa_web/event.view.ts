namespace $.$$ {

	const query = ( a: any ) => a?.query ? ` «${ String( a.query ).slice( 0, 70 ) }»` : ''

	const tools: Record< string, [ string, ( args: any ) => string ] > = {
		get_company_profile: [ '🏢 Изучает профиль компании', () => '' ],
		get_company_slice: [ '🏢 Смотрит данные компании', () => '' ],
		get_company_raw: [ '🏢 Смотрит банковские данные', () => '' ],
		get_counterparty_exposure: [ '🔗 Анализирует контрагентов', () => '' ],
		get_shown_history: [ '🕘 Проверяет, что уже показывали', () => '' ],
		list_news: [ '📰 Просматривает ленту новостей', () => '' ],
		prefilter_news: [ '📰 Отбирает новости под компанию', () => '' ],
		search_news: [ '🔎 Ищет в ленте', query ],
		get_article: [ '📄 Читает статью', a => a?.ref ? ` ${ a.ref }` : '' ],
		get_event_cluster: [ '🧩 Сравнивает источники одного события', () => '' ],
		search_web: [ '🌐 Ищет в интернете', query ],
		fetch_article: [ '🌐 Открывает страницу из интернета', () => '' ],
		search_alfa_kb: [ '🏦 Ищет позицию банка', query ],
		get_alfa_doc: [ '🏦 Читает документ банка', () => '' ],
		get_macro_snapshot: [ '📈 Смотрит макро-показатели', () => '' ],
		get_sector_sensitivity: [ '📈 Оценивает чувствительность отрасли', () => '' ],
		verify_quote: [ '✅ Проверяет цитату', () => '' ],
		compare_numbers: [ '🔢 Сверяет числа', () => '' ],
		score_news: [ '⚖️ Оценивает важность новостей', () => '' ],
	}

	export function $bog_agentalfa_alfa_web_event_title( e: $bog_agentalfa_alfa_web_dto_event ) {
		if( e.kind === 'tool' ) {
			const [ label, extra ] = tools[ e.data.tool ] ?? [ '⚙️ ' + e.data.tool, () => '' ]
			return label + extra( e.data.args )
		}
		if( e.kind === 'step' ) return '🤔 Модель думает над следующим шагом'
		if( e.kind === 'thinking' ) return '💭 Рассуждает'
		if( e.kind === 'model_text' ) return '✍️ Пишет ответ'
		if( e.kind === 'retry' ) return '🔁 Проверка не прошла — исправляет ответ'
		if( e.kind === 'question' ) return '❓ Получил вопрос'
		if( e.kind === 'rag' ) return '🏦 Поиск по базе аналитики Альфы'
		if( e.kind === 'answer' ) return '✔ Ответ готов'
		if( e.kind === 'error' || e.level === 'error' ) return '⚠ Ошибка'
		return e.msg
	}

	export class $bog_agentalfa_alfa_web_event extends $.$bog_agentalfa_alfa_web_event {

		data() {
			return this.item() as unknown as $bog_agentalfa_alfa_web_dto_event
		}

		override kind() {
			const e = this.data()
			if( e.kind === 'error' || e.level === 'error' ) return 'bad'
			if( e.kind === 'tool' && e.data?.error ) return 'bad'
			if( e.level === 'warning' ) return 'retry'
			return e.kind
		}

		override head() {
			const e = this.data()
			if( e.kind === 'step' ) return `Шаг ${ e.data.step }`
			if( e.level === 'warning' && e.kind === 'log' ) return this.verbose() ? e.msg : '⚠ Предупреждение'
			if( e.kind === 'log' ) return `${ e.ts.slice( 11, 19 ) } ${ e.msg }`
			return $bog_agentalfa_alfa_web_event_title( e )
		}

		override note() {
			const e = this.data()
			const d = e.data ?? {}
			if( e.kind === 'tool' ) {
				const base = d.error ? `не удалось: ${ d.error }` : d.result_ids?.length ? `получено: ${ d.result_ids.length }` : 'готово'
				return this.verbose() ? `${ base } · ${ d.duration_ms } мс · ${ d.result_size } симв.` : base
			}
			if( e.kind === 'rag' ) return `${ d.candidates } кандидатов${ d.llm_calls ? ` · LLM: ${ d.llm_calls } вызова, ${ d.cost_rub } ₽` : '' }`
			if( e.kind === 'retry' ) return `замечаний: ${ d.errors?.length ?? 0 }`
			return ''
		}

		override text() {
			const e = this.data()
			const clip = $bog_agentalfa_alfa_web_clip
			if( e.kind === 'thinking' || e.kind === 'model_text' ) return this.verbose() ? e.data.text : clip( e.data.text, 160 )
			if( e.kind === 'question' ) return this.verbose() ? e.msg : clip( e.msg, 100 )
			if( e.kind === 'error' || ( e.level === 'error' && e.kind !== 'tool' ) ) return e.msg
			return ''
		}

		override snips() {
			const e = this.data()
			const clip = $bog_agentalfa_alfa_web_clip
			const v = this.verbose()
			let list: string[] = []
			if( e.kind === 'tool' ) list = ( e.data.snippets ?? [] ).slice( 0, v ? 4 : 2 ).map( ( s: string ) => v ? s : clip( s, 90 ) )
			if( e.kind === 'rag' ) list = ( e.data.rewrites ?? [] ).slice( 0, v ? 5 : 2 ).map( ( s: string ) => v ? s : clip( s, 80 ) )
			if( e.kind === 'retry' && v ) list = e.data.errors ?? []
			return list.map( s => `- ${ s.replace( /\n+/g, ' ' ) }` ).join( '\n' )
		}

		override args() {
			return JSON.stringify( this.data().data?.args ?? {} )
		}

		override refs() {
			return ( this.data().data?.result_ids ?? [] ).slice( 0, 60 ).map( ( ref: string ) => this.Ref( ref ) )
		}

		override ref( id: string ) {
			return id
		}

		override preview() {
			return this.data().data?.preview ?? ''
		}

		override rows() {
			const e = this.data()
			const tool = e.kind === 'tool'
			const v = this.verbose()
			const show = new Set< $mol_view >( [
				this.Head(),
				... this.note() ? [ this.Note() ] : [],
				... this.text() ? [ this.Text() ] : [],
				... this.snips() ? [ this.Snips() ] : [],
				... tool && v ? [ this.Args() ] : [],
				... tool && v && e.data.result_ids?.length ? [ this.Refs() ] : [],
				... tool && v && e.data.preview ? [ this.Preview() ] : [],
			] )
			return super.rows().filter( view => show.has( view ) )
		}

	}

}
