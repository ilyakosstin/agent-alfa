namespace $.$$ {

	export class $bog_agentalfa_alfa_web_data extends $.$bog_agentalfa_alfa_web_data {

		override tab( next?: string ) {
			return this.$.$mol_state_arg.value( 'tab', next ) || 'news'
		}

		item() {
			return this.$.$mol_state_arg.value( 'item' ) ?? ''
		}

		src() {
			return this.$.$mol_state_arg.value( 'src' ) ?? 'api'
		}

		override pages() {
			const tab = this.tab()
			return [
				this.List(),
				... this.item() && ( tab === 'news' || tab === 'web' ) ? [ this.Article() ] : [],
			]
		}

		override article_path() {
			const item = encodeURIComponent( this.item() )
			return this.tab() === 'web' ? `/data/web/${ item }` : `/data/news/${ item }?src=${ this.src() }`
		}

		override list_body() {
			return [
				this.Tabs(),
				... this.tab() === 'news' ? [ this.Query() ] : [],
				this.Rows(),
			]
		}

		@ $mol_mem
		news() {
			return this.api().json< any[] >( `/data/news?src=${ this.src() }` )
		}

		@ $mol_mem
		web() {
			return this.api().json< any[] >( '/data/web' )
		}

		@ $mol_mem
		alfa() {
			return this.api().json< any[] >( '/data/alfa' )
		}

		@ $mol_mem
		macro() {
			return this.api().json< any >( '/data/macro' )
		}

		@ $mol_mem
		eval_files() {
			return this.api().json< Record< string, string > >( '/data/eval' )
		}

		@ $mol_mem
		override rows() {
			switch( this.tab() ) {
				case 'web': return this.web().map( page => this.Row( 'web:' + page.slug ) )
				case 'alfa': {
					const open = this.item().split( '#' )[ 0 ]
					const docs = [ ... this.alfa() ].sort( ( a, b ) => Number( b.doc_id === open ) - Number( a.doc_id === open ) )
					return docs.map( doc => this.Doc( doc.doc_id ) )
				}
				case 'macro': return [
					this.Explain(),
					... Object.keys( this.macro_values() ).map( key => this.Macro_row( key ) ),
					this.Macro_note(),
					this.Elastic(),
				]
				case 'eval': return [ this.Explain(), ... Object.keys( this.eval_files() ).map( name => this.Eval( name ) ) ]
				default: {
					const query = this.query().toLowerCase()
					return this.news()
						.filter( item => `${ item.title } ${ item.summary } ${ item.source }`.toLowerCase().includes( query ) )
						.map( item => this.Row( 'news:' + item.id ) )
				}
			}
		}

		row( key: string ) {
			const [ kind, id ] = [ key.slice( 0, key.indexOf( ':' ) ), key.slice( key.indexOf( ':' ) + 1 ) ]
			return kind === 'web'
				? { kind, ... this.web().find( page => page.slug === id ) }
				: { kind, ... this.news().find( item => String( item.id ) === id ) }
		}

		override row_arg( key: string ) {
			const row = this.row( key )
			return { item: row.kind === 'web' ? row.slug : String( row.id ), src: this.src() === 'mock' ? 'mock' : null }
		}

		override row_title( key: string ) {
			return this.row( key ).title
		}

		override row_note( key: string ) {
			const row = this.row( key )
			return row.kind === 'web' ? row.snippet ?? '' : row.summary ?? ''
		}

		override row_meta( key: string ) {
			const row = this.row( key )
			if( row.kind === 'web' ) return [ row.domain, $bog_agentalfa_alfa_web_date( row.published_at ), `доверие ${ row.trust }` ].join( ' · ' )
			return [
				`#${ row.id }`, row.source, `доверие ${ row.trust }`, $bog_agentalfa_alfa_web_date( row.published_at ),
				`релевантность ${ row.business_relevance }`, row.event_type,
			].join( ' · ' )
		}

		doc( id: string ) {
			return this.alfa().find( doc => doc.doc_id === id )
		}

		override doc_open( id: string ) {
			return this.item().split( '#' )[ 0 ] === id
		}

		override doc_title( id: string ) {
			return this.doc( id ).title
		}

		override doc_meta( id: string ) {
			const doc = this.doc( id )
			const tags = ( Object.values( doc.tags ?? {} ) as string[][] ).flat()
			return [ doc.doc_id, doc.date, ... tags ].join( ' · ' )
		}

		override doc_text( id: string ) {
			return this.doc( id ).paragraphs.map( ( p: any ) => `\`${ p.id }\` ${ p.text }` ).join( '\n\n' )
		}

		macro_values() {
			const snapshot = this.macro().snapshot
			return Object.fromEntries( Object.entries( snapshot ).filter( ( [ , v ] ) => v && typeof v === 'object' ) ) as Record< string, any >
		}

		override macro_key( key: string ) {
			return key
		}

		override macro_value( key: string ) {
			const v = this.macro_values()[ key ]
			return `${ v.value } ${ v.unit ?? '' }`
		}

		override macro_source( key: string ) {
			return this.macro_values()[ key ].source ?? ''
		}

		override macro_note() {
			const snapshot = this.macro().snapshot
			return `Снимок макро на ${ snapshot.as_of }. ${ snapshot.note ?? '' }`
		}

		override elastic_md() {
			const rows = this.macro().elasticities_csv.trim().split( '\n' ).map( ( line: string ) => line.split( ',' ) )
			const line = ( cells: string[] ) => `| ${ cells.join( ' | ' ) } |`
			return [ '## Эластичности', '', line( rows[ 0 ] ), line( rows[ 0 ].map( () => '---' ) ), ... rows.slice( 1 ).map( line ) ].join( '\n' )
		}

		// как данные вкладки используются в работе программы
		override explain_text() {
			return this.tab() === 'eval' ? `## Зачем нужны сценарии eval

**Они не участвуют в работе сервиса для пользователя**, это инструмент проверки качества агента при разработке и в регулярном мониторинге.

- \`scenarios.yaml\` — контрольные запуски: компания × роль (× вопрос).
- \`labels.yaml\` — ожидания по каждому сценарию: какие статьи **обязаны** попасть в дайджест (\`must_include\`), какие **не должны** (\`must_not_include\`) и «ловушки»: устаревший документ банка, расхождение чисел между источниками, статья с prompt injection, повтор уже показанного события.
- Команда \`python -m agent.eval\` прогоняет сценарии по режимам профиля компании и моделям и считает метрики: полноту и лишнее, корректность ссылок и цитат, попадание в ловушки. С флагом \`--judge\` добавляется LLM-судья (\`prompts/judge.md\`). Итог — \`runs/eval_<время>/report.md\`.
- Так сравнивают модели и режимы, а изменения промптов и логики проверяют на регрессию. Сценарии написаны для мок-ленты.` : `## Как макроданные используются в работе

**Снимок макропоказателей** (ставка, курсы, инфляция с источником у каждого значения). Агент берёт его инструментом \`get_macro_snapshot\` и использует как проверенные числа в расчёте последствий (например, платёж по кредиту при ставке 14%). Снимок мок-ный и подключается только при мок-ленте (\`macro.snapshot: auto\`): при настоящей ленте он противоречил бы живым новостям, и инструмент отвечает «нет данных» — тогда агент берёт ставку и курсы только из новостей и аналитики банка, с цитатой.

**Эластичности отраслей** (чувствительность секции ОКВЭД к ставке и курсу) — придуманные значения для разработки. Режим задаёт \`macro.elasticities\`:
- \`off\` (по умолчанию) — не используются нигде: агент получает «нет данных» и описывает чувствительность словами, а скоринг оценивает её по продуктам компании (кредит или лизинг — ставка, ВЭД — курс);
- \`illustrative\` — значения доступны агенту (\`get_sector_sensitivity\`, с пометкой «иллюстративная оценка») и усиливают в скоринге новости про ставку и курс для чувствительных отраслей;
- \`verified\` — то же для посчитанных оценок (файл \`elasticities_verified.csv\`); они пока не посчитаны.`
		}

		override eval_title( name: string ) {
			return name
		}

		override eval_code( name: string ) {
			return this.eval_files()[ name ]
		}

	}

}
