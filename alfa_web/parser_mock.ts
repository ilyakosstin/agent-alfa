namespace $ {

	type Article = $bog_agentalfa_alfa_web_parser_article_item & {
		header: $bog_agentalfa_alfa_web_parser_header | null
		okved_codes: string[]
		seed: number
	}

	type Source = $bog_agentalfa_alfa_web_parser_source

	const hour = 3_600_000
	const day = 24 * hour

	function random( seed: number ) {
		let state = seed >>> 0
		return ()=> {
			state = ( state + 0x6D2B79F5 ) >>> 0
			let t = state
			t = Math.imul( t ^ ( t >>> 15 ), t | 1 )
			t ^= t + Math.imul( t ^ ( t >>> 7 ), t | 61 )
			return ( ( t ^ ( t >>> 14 ) ) >>> 0 ) / 4294967296
		}
	}

	function pick< Item >( rnd: ()=> number, list: readonly Item[] ) {
		return list[ Math.floor( rnd() * list.length ) ]
	}

	function pick_some< Item >( rnd: ()=> number, list: readonly Item[], max: number ) {
		const count = Math.floor( rnd() * ( max + 1 ) )
		return [ ... new Set( Array.from( { length: count }, ()=> pick( rnd, list ) ) ) ]
	}

	function weighted( rnd: ()=> number, table: Record< string, number > ) {
		const total = Object.values( table ).reduce( ( a, b )=> a + b, 0 )
		let point = rnd() * total
		for( const [ key, weight ] of Object.entries( table ) ) {
			point -= weight
			if( point < 0 ) return key
		}
		return Object.keys( table )[ 0 ]
	}

	function iso( time: number ) {
		return new Date( time ).toISOString().replace( /\.\d{3}Z$/, 'Z' )
	}

	function codes( axis: string ) {
		const values = ( $bog_agentalfa_alfa_web_parser_mock_taxonomy[ axis ] as $bog_agentalfa_alfa_web_parser_taxonomy_axis ).values ?? []
		return values.map( value => typeof value === 'string' ? value : value.code )
	}

	const sources_seed: [ string, string, string, string | null, number, boolean, string | null ][] = [
		[ 'rbc', 'РБК', 'media', 'rss', 15, false, null ],
		[ 'interfax', 'Интерфакс', 'media', 'rss', 15, false, null ],
		[ 'kommersant', 'Коммерсантъ', 'media', 'sitemap', 30, false, null ],
		[ 'vedomosti', 'Ведомости', 'media', 'homepage', 30, false, null ],
		[ 'tass', 'ТАСС', 'media', 'rss', 15, false, null ],
		[ 'frank', 'Frank Media', 'media', 'rss', 60, false, null ],
		[ 'banki', 'Банки.ру', 'media', 'fallback', 30, true, 'HTTP 403 Forbidden' ],
		[ 'cbr', 'Банк России', 'regulator', 'rss', 60, false, null ],
		[ 'minfin', 'Минфин России', 'regulator', 'homepage', 120, false, null ],
		[ 'rosstat', 'Росстат', 'regulator', 'sitemap', 240, true, 'ReadTimeout: 30s' ],
		[ 'alfa_research', 'Альфа-Банк Аналитика', 'alfa_analytics', 'files', 1440, false, null ],
	]

	const statuses = {
		body_done: 34, header_done: 14, filtered_out: 20, prefiltered: 4, extracted: 3, discovered: 2,
		duplicate_url: 5, duplicate_exact: 2, too_old: 3, failed_fetch: 3, failed_extraction: 3,
		failed_header: 2, failed_body: 2,
	}

	const titles: Record< string, string[] > = {
		monetary_policy: [ 'ЦБ сохранил ключевую ставку на уровне {n}%', 'Банк России допустил снижение ставки до {n}%' ],
		fiscal_policy: [ 'Правительство продлило льготную ипотеку для семей', 'Минфин увеличил расходы бюджета на {n} млрд рублей' ],
		tax: [ 'Госдума приняла поправки о повышении НДС до {n}%', 'ФНС изменит порядок уплаты страховых взносов' ],
		regulation: [ 'Опубликован проект закона о платформенной экономике', 'Минэкономразвития ужесточит требования к маркетплейсам' ],
		sanctions: [ 'ЕС утвердил {n}-й пакет санкций', 'США расширили список вторичных санкций для банков' ],
		foreign_trade: [ 'Импорт из Китая вырос на {n}% за квартал', 'ФТС упростила процедуру параллельного импорта' ],
		fx: [ 'Курс юаня превысил {n} рублей', 'Рубль укрепился к доллару на {n}%' ],
		prices_commodities: [ 'Цены на нефть Brent выросли до {n} долларов', 'Стоимость арматуры снизилась на {n}% за месяц' ],
		inflation_consumer: [ 'Годовая инфляция замедлилась до {n}%', 'Розничные продажи выросли на {n}% в сентябре' ],
		labor_market: [ 'Безработица обновила минимум — {n}%', 'Дефицит кадров в промышленности достиг {n} тыс. человек' ],
		macro_statistics: [ 'Росстат: ВВП вырос на {n}% во втором квартале', 'PMI обрабатывающих отраслей опустился до {n} пунктов' ],
		financial_markets: [ 'Доходность ОФЗ снизилась до {n}%', 'Компания разместила облигации на {n} млрд рублей' ],
		real_estate_construction: [ 'Выдачи ипотеки сократились на {n}%', 'Застройщики снизили ввод жилья на {n}%' ],
		logistics_infrastructure: [ 'РЖД повысит тарифы на грузоперевозки на {n}%', 'Порты Дальнего Востока перегружены на {n}%' ],
		technology: [ 'Расходы бизнеса на отечественное ПО выросли на {n}%', 'Кибератаки на ритейл участились в {n} раза' ],
		m_and_a: [ 'Иностранный производитель продал российский бизнес', 'Холдинг купил {n}% акций логистической компании' ],
		company_report: [ 'Выручка ритейлера выросла на {n}% по МСФО', 'Компания направит на дивиденды {n} млрд рублей' ],
		bankruptcy_court: [ 'Суд признал банкротом девелопера с долгом {n} млрд', 'Число банкротств компаний выросло на {n}%' ],
		industry_trend: [ 'Аналитики отмечают рост спроса на лизинг грузовиков', 'Рынок общепита вырос на {n}% за год' ],
		other: [ 'Эксперты обсудили перспективы экспорта услуг' ],
	}

	const rubrics = [ 'economics', 'finance', 'business', 'politics', 'society', 'sport', 'tech' ]
	const directions = [ 'risk', 'opportunity', 'mixed', 'neutral' ]
	const horizons = [ 'immediate', 'months', 'long_term' ]
	const sizes = [ 'micro', 'small', 'medium', 'large' ]

	const sentence_kinds: [ string, string ][] = [
		[ 'fact', 'По данным ведомства, показатель за отчётный период составил {n}%.' ],
		[ 'fact', 'Решение вступает в силу с 1 января следующего года.' ],
		[ 'fact', 'Объём рынка в прошлом году достиг {n} млрд рублей.' ],
		[ 'forecast', 'Аналитики ожидают, что до конца года значение снизится до {n}%.' ],
		[ 'forecast', 'В ведомстве прогнозируют рост расходов компаний на {n}% в следующем квартале.' ],
		[ 'opinion', 'По мнению экспертов, это решение сильнее всего ударит по малому бизнесу.' ],
		[ 'opinion', 'Участники рынка считают меры недостаточными для восстановления спроса.' ],
	]

	const filler = [
		'Ситуацию прокомментировали представители отраслевых ассоциаций.',
		'Ранее похожие меры уже обсуждались на заседании правительства.',
		'Подробности будут опубликованы в ближайшее время.',
		'Изменения затронут компании в нескольких регионах страны.',
	]

	export function $bog_agentalfa_alfa_web_parser_mock_db( now: number ) {
		const rnd = random( 42 )
		const event_types = codes( 'event_type' )
		const sections = codes( 'okved_sections' )
		const products = codes( 'products_affected' )
		const regions = codes( 'regions' )
		const macro = codes( 'macro_factors' )

		const sources: Source[] = sources_seed.map( ( [ id, name, type, method, interval, stale, error ] )=> {
			const last_ok = stale ? now - interval * 60_000 * ( 3 + rnd() * 5 ) : now - interval * 60_000 * rnd()
			return {
				id, name, type,
				description: `${ name } — тестовый источник`,
				homepage: `https://${ id }.example`,
				trust: type === 'regulator' ? 0.95 : Math.round( ( 0.6 + rnd() * 0.3 ) * 100 ) / 100,
				enabled: true,
				poll_interval_min: interval,
				discovery_method: method,
				last_polled_at: iso( now - interval * 30_000 * rnd() ),
				last_ok_at: iso( last_ok ),
				last_error: error,
				articles_24h: 0,
				stale,
			}
		} )

		const articles: Article[] = []
		for( let id = 1; id <= 320; ++id ) {
			const source = pick( rnd, sources )
			const status = weighted( rnd, statuses )
			const published = now - Math.floor( Math.pow( rnd(), 1.3 ) * 14 * day )
			const with_header = [ 'header_done', 'body_done', 'failed_body' ].includes( status )
			const event_type = pick( rnd, event_types )
			const n = Math.round( 2 + rnd() * 30 )
			const title = pick( rnd, titles[ event_type ] ?? titles.other ).replace( '{n}', String( n ) )
			const okved_sections = with_header ? pick_some( rnd, sections, 3 ) : []
			const products_affected = with_header ? pick_some( rnd, products, 3 ) : []
			const region_list = with_header ? ( rnd() < 0.7 ? [ 'RU' ] : pick_some( rnd, regions.slice( 1 ), 2 ) ) : []
			const relevance = with_header ? Math.round( Math.min( 1, Math.max( 0, 0.15 + rnd() * 0.85 ) ) * 100 ) / 100 : null
			const direction = with_header ? pick( rnd, directions ) : null
			const summary = with_header ? `${ title }. Событие затрагивает компании нескольких отраслей.` : null
			const okved_codes = okved_sections.includes( 'F' ) ? [ '41.20' ] : okved_sections.includes( 'L' ) ? [ '68.20' ] : []
			const header: $bog_agentalfa_alfa_web_parser_header | null = with_header ? {
				title, summary: summary!, event_type,
				entities: [ { name: 'Банк России', type: 'regulator', inn: null }, { name: 'ПАО «Пример»', type: 'company', inn: '7700000000' } ],
				okved_sections, okved_codes, regions: region_list, products_affected,
				trade_countries: event_type === 'foreign_trade' ? [ 'КИТАЙ' ] : [],
				macro_factors: pick_some( rnd, macro, 2 ),
				company_size_relevance: pick_some( rnd, sizes, 2 ),
				ownership_relevance: [],
				direction, horizon: pick( rnd, horizons ),
				facts: [],
				claims_vs_opinions: 'Подтверждено: решение регулятора. Прогнозы и мнения: оценки аналитиков.',
				business_relevance: relevance!,
			} : null
			articles.push( {
				id,
				source_id: source.id,
				source_name: source.name,
				source_type: source.type,
				url: `${ source.homepage }/news/${ id }`,
				title,
				description: `Краткое описание: ${ title.toLowerCase() }.`,
				rubric: pick( rnd, rubrics ),
				published_at: iso( published ),
				fetched_at: iso( published + Math.floor( rnd() * 2 * hour ) ),
				status,
				event_type: with_header ? event_type : null,
				business_relevance: relevance,
				okved_sections, products_affected, regions: region_list,
				direction, summary,
				filter_reason: status === 'filtered_out' ? pick( rnd, [ 'stop_rubric', 'classifier', 'classifier', 'too_short' ] ) : null,
				n_facts: status === 'body_done' ? 5 : 0,
				n_numbers: status === 'body_done' ? 3 : 0,
				header, okved_codes,
				seed: Math.floor( rnd() * 1e9 ),
			} )
		}

		articles.sort( ( a, b )=> b.published_at!.localeCompare( a.published_at! ) )

		for( const source of sources ) {
			source.articles_24h = articles.filter( a => a.source_id === source.id && now - Date.parse( a.published_at! ) < day ).length
		}

		return { now, sources, articles }
	}

	export type $bog_agentalfa_alfa_web_parser_mock_store = ReturnType< typeof $bog_agentalfa_alfa_web_parser_mock_db >

	function count_by( list: readonly string[] ) {
		const map = new Map< string, number >()
		for( const code of list ) map.set( code, ( map.get( code ) ?? 0 ) + 1 )
		return [ ... map ].map( ( [ code, count ] )=> ( { code, count } ) ).sort( ( a, b )=> b.count - a.count || a.code.localeCompare( b.code ) )
	}

	function day_key( time: number ) {
		return iso( time ).slice( 0, 10 )
	}

	function last_days( now: number, days: number ) {
		return Array.from( { length: days }, ( _, i )=> day_key( now - ( days - 1 - i ) * day ) )
	}

	export function $bog_agentalfa_alfa_web_parser_mock_stats( db: $bog_agentalfa_alfa_web_parser_mock_store, days: number ): $bog_agentalfa_alfa_web_parser_stats {
		const range = last_days( db.now, days )
		const list = db.articles.filter( a => a.published_at!.slice( 0, 10 ) >= range[ 0 ] )
		const of = ( ... status: string[] )=> list.filter( a => status.includes( a.status ) ).length
		const by_status = {} as Record< string, number >
		for( const status of Object.keys( statuses ) ) by_status[ status ] = of( status )
		const histogram = Array.from( { length: 10 }, ( _, i )=> ( { bin: i / 10, count: 0 } ) )
		for( const a of list ) {
			if( a.business_relevance === null ) continue
			histogram[ Math.min( 9, Math.floor( a.business_relevance * 10 ) ) ].count ++
		}
		return {
			days,
			totals: {
				articles: list.length,
				last_24h: list.filter( a => db.now - Date.parse( a.published_at! ) < day ).length,
				prefiltered: of( 'prefiltered', 'header_done', 'body_done', 'failed_header', 'failed_body' ),
				header_done: of( 'header_done', 'body_done', 'failed_body' ),
				body_done: of( 'body_done' ),
				filtered_out: of( 'filtered_out' ),
				failed: of( 'failed_fetch', 'failed_extraction', 'failed_header', 'failed_body' ),
				duplicates: of( 'duplicate_url', 'duplicate_exact' ),
			},
			by_status,
			by_source: db.sources.map( s => ( { source_id: s.id, name: s.name, count: list.filter( a => a.source_id === s.id ).length } ) ),
			by_day: range.map( key => {
				const by_status = {} as Record< string, number >
				for( const a of list ) {
					if( a.published_at!.slice( 0, 10 ) !== key ) continue
					by_status[ a.status ] = ( by_status[ a.status ] ?? 0 ) + 1
				}
				return { day: key, by_status }
			} ),
			by_event_type: count_by( list.flatMap( a => a.event_type ? [ a.event_type ] : [] ) ),
			by_okved_section: count_by( list.flatMap( a => a.okved_sections ) ),
			by_product: count_by( list.flatMap( a => a.products_affected ) ),
			relevance_histogram: histogram,
			quality: {
				discovery_ok_share_24h: 0.82,
				median_delay_sec: 1800,
				failed_extraction_share: 0.03,
				llm_fallback_share: 0.05,
				filtered_out_share: of( 'filtered_out' ) / Math.max( 1, list.length ),
				filter_reasons: count_by( list.flatMap( a => a.filter_reason ? [ a.filter_reason ] : [] ) ).map( r => ( { reason: r.code, count: r.count } ) ),
				duplicate_share: 0.07,
				header_quote_hit_rate: 0.97,
				body_quote_hit_rate: 0.94,
				cost_rub_per_body_article: 0.21,
				tokens_per_body_article: 5200,
				classifier_metrics: null,
			},
		}
	}

	export function $bog_agentalfa_alfa_web_parser_mock_articles(
		db: $bog_agentalfa_alfa_web_parser_mock_store,
		params: URLSearchParams,
	): $bog_agentalfa_alfa_web_parser_articles_page {
		const get = ( key: string )=> params.get( key ) ?? ''
		const min = Number( get( 'min_relevance' ) || NaN )
		const q = get( 'q' ).toLowerCase()
		const okved = get( 'okved' )
		let list = db.articles.filter( a =>
			( !get( 'status' ) || a.status === get( 'status' ) )
			&& ( !get( 'source' ) || a.source_id === get( 'source' ) )
			&& ( !get( 'type' ) || a.source_type === get( 'type' ) )
			&& ( !get( 'event_type' ) || a.event_type === get( 'event_type' ) )
			&& ( !okved || a.okved_sections.includes( okved ) || a.okved_codes.some( code => code.startsWith( okved ) ) )
			&& ( !get( 'product' ) || a.products_affected.includes( get( 'product' ) ) )
			&& ( !get( 'region' ) || a.regions.includes( get( 'region' ) ) )
			&& ( Number.isNaN( min ) || ( a.business_relevance ?? -1 ) >= min )
			&& ( !q || a.title.toLowerCase().includes( q ) )
			&& ( !get( 'from' ) || a.published_at!.slice( 0, 10 ) >= get( 'from' ) )
			&& ( !get( 'to' ) || a.published_at!.slice( 0, 10 ) <= get( 'to' ) )
		)
		if( get( 'sort' ) === 'relevance' ) {
			list = [ ... list ].sort( ( a, b )=> ( b.business_relevance ?? -1 ) - ( a.business_relevance ?? -1 ) || b.published_at!.localeCompare( a.published_at! ) )
		}
		const page = Math.max( 1, Number( get( 'page' ) ) || 1 )
		const page_size = Math.min( 200, Math.max( 1, Number( get( 'page_size' ) ) || 50 ) )
		return {
			total: list.length,
			page,
			page_size,
			items: list.slice( ( page - 1 ) * page_size, page * page_size ).map( ( { header, okved_codes, seed, ... item } )=> item ),
		}
	}

	export function $bog_agentalfa_alfa_web_parser_mock_article(
		db: $bog_agentalfa_alfa_web_parser_mock_store,
		id: number,
	): $bog_agentalfa_alfa_web_parser_article_full | null {
		const article = db.articles.find( a => a.id === id )
		if( !article ) return null
		const { header, okved_codes, seed, ... item } = article
		const rnd = random( seed )
		const has_text = ![ 'discovered', 'fetched', 'failed_fetch', 'failed_extraction', 'duplicate_url' ].includes( article.status )
		const has_body = article.status === 'body_done'

		const paragraphs = [] as string[]
		const marks = [] as { kind: string, sentence: string, paragraph: number }[]
		if( has_text ) {
			paragraphs.push( `${ article.title }. ${ article.description }` )
			for( let p = 0; p < 4; ++p ) {
				const sentences = [] as string[]
				for( let s = 0; s < 3; ++s ) {
					if( rnd() < 0.6 ) {
						const [ kind, template ] = pick( rnd, sentence_kinds )
						const sentence = template.replace( '{n}', String( Math.round( 1 + rnd() * 25 ) ) )
						sentences.push( sentence )
						marks.push( { kind, sentence, paragraph: paragraphs.length } )
					} else {
						sentences.push( pick( rnd, filler ) )
					}
				}
				paragraphs.push( sentences.join( ' ' ) )
			}
		}
		const text = has_text ? paragraphs.join( '\n\n' ) : null

		const offsets = [] as number[]
		let offset = 0
		for( const paragraph of paragraphs ) {
			offsets.push( offset )
			offset += paragraph.length + 2
		}

		const chunks = has_body ? [
			{ id: id * 10 + 1, idx: 0, text: paragraphs.slice( 0, 3 ).join( '\n\n' ), n_tokens: 380 },
			{ id: id * 10 + 2, idx: 1, text: paragraphs.slice( 3 ).join( '\n\n' ), n_tokens: 260 },
		] : []

		const facts = has_body ? marks.map( ( mark, index )=> {
			const start = text!.indexOf( mark.sentence, offsets[ mark.paragraph ] )
			const chunk_idx = mark.paragraph < 3 ? 0 : 1
			return {
				id: id * 100 + index,
				chunk_id: chunks[ chunk_idx ].id,
				chunk_idx,
				text: mark.sentence.replace( /\.$/, '' ),
				quote: mark.sentence,
				kind: mark.kind,
				confidence: Math.round( ( 0.6 + rnd() * 0.4 ) * 100 ) / 100,
				start: index === 1 ? null : start,
				end: index === 1 ? null : start + mark.sentence.length,
			}
		} ) : []

		if( has_body && facts.length > 2 ) {
			const base = facts[ 2 ]
			facts.push( {
				... base,
				id: id * 100 + 99,
				kind: base.kind === 'opinion' ? 'forecast' : 'opinion',
				text: 'Пересекающаяся цитата',
				quote: text!.slice( base.start! + 10, base.end! + 20 ),
				start: base.start! + 10,
				end: Math.min( text!.length, base.end! + 20 ),
			} )
		}

		const numbers = has_body ? facts.filter( f => /\d/.test( f.quote ) ).slice( 0, 4 ).map( ( fact, index )=> ( {
			id: id * 100 + index,
			chunk_id: fact.chunk_id,
			metric: fact.kind === 'forecast' ? 'прогноз показателя' : 'показатель',
			value: Number( /\d+/.exec( fact.quote )![ 0 ] ),
			unit: fact.quote.includes( '%' ) ? '%' : 'млрд ₽',
			date: article.published_at!.slice( 0, 10 ),
			period: fact.kind === 'forecast' ? 'конец года' : null,
			quote: fact.quote,
		} ) ) : []

		const header_facts = header && text ? [ {
			text: article.title,
			quote: paragraphs[ 0 ],
			start: 0,
			end: paragraphs[ 0 ].length,
		} ] : []

		return {
			... item,
			published_at_source: pick( rnd, [ 'jsonld', 'meta', 'rss' ] ),
			discovery_method: db.sources.find( s => s.id === article.source_id )?.discovery_method ?? null,
			extraction_method: has_text ? pick( rnd, [ 'trafilatura', 'trafilatura', 'readability', 'llm_fallback' ] ) : null,
			prefilter_score: has_text ? Math.round( rnd() * 100 ) / 100 : null,
			error: article.status.startsWith( 'failed' ) ? `${ article.status }: тестовая ошибка` : null,
			duplicate_of: article.status.startsWith( 'duplicate' ) ? Math.max( 1, id - 1 ) : null,
			meta_json: { lang: 'ru', author: 'Редакция' },
			header: header ? { ... header, facts: header_facts.map( f => ( { text: f.text, quote: f.quote } ) ) } : null,
			text,
			paragraphs,
			chunks,
			facts,
			numbers,
			header_facts,
		}
	}

	export function $bog_agentalfa_alfa_web_parser_mock_llm_usage( db: $bog_agentalfa_alfa_web_parser_mock_store, days: number ): $bog_agentalfa_alfa_web_parser_llm_usage {
		const rnd = random( 7 )
		const by_day = last_days( db.now, days ).map( key => {
			const calls = Math.round( 60 + rnd() * 120 )
			const tokens_in = calls * Math.round( 2500 + rnd() * 1500 )
			const tokens_out = Math.round( tokens_in / 12 )
			return { day: key, calls, tokens_in, tokens_out, cost_rub: Math.round( calls * ( 0.15 + rnd() * 0.2 ) * 100 ) / 100 }
		} )
		const spent = by_day[ by_day.length - 1 ]?.cost_rub ?? 0
		const total = by_day.reduce( ( sum, d )=> sum + d.cost_rub, 0 )
		const calls = by_day.reduce( ( sum, d )=> sum + d.calls, 0 )
		const tokens = by_day.reduce( ( sum, d )=> sum + d.tokens_in, 0 )
		const stage = ( stage: string, share: number )=> ( {
			stage,
			calls: Math.round( calls * share ),
			tokens_in: Math.round( tokens * share ),
			tokens_out: Math.round( tokens * share / 12 ),
			cost_rub: Math.round( total * share * 100 ) / 100,
		} )
		const errors = db.articles.filter( a => a.status === 'failed_header' || a.status === 'failed_body' ).slice( 0, 8 )
		return {
			daily_budget_rub: 200,
			spent_today_rub: spent,
			remaining_today_rub: Math.round( ( 200 - spent ) * 100 ) / 100,
			by_day,
			by_stage: [ stage( 'header', 0.55 ), stage( 'body', 0.38 ), stage( 'extract_fallback', 0.07 ) ],
			by_model: [
				{ model: 'gemma-3-27b-it', model_role: 'fast', calls: Math.round( calls * 0.62 ), cost_rub: Math.round( total * 0.3 * 100 ) / 100 },
				{ model: 'qwen3-235b-a22b', model_role: 'quality', calls: Math.round( calls * 0.38 ), cost_rub: Math.round( total * 0.7 * 100 ) / 100 },
			],
			recent_errors: errors.map( ( a, index )=> ( {
				ts: a.fetched_at!,
				stage: a.status === 'failed_header' ? 'header' : 'body',
				article_id: a.id,
				model: a.status === 'failed_header' ? 'gemma-3-27b-it' : 'qwen3-235b-a22b',
				error: index % 2 ? 'ValidationError: field required: event_type' : 'HTTP 429 Too Many Requests',
			} ) ),
		}
	}

	export function $bog_agentalfa_alfa_web_parser_mock_raw( db: $bog_agentalfa_alfa_web_parser_mock_store, id: number ) {
		const article = $bog_agentalfa_alfa_web_parser_mock_article( db, id )
		if( !article?.text ) return null
		const body = article.paragraphs.map( p => `<p>${ p }</p>` ).join( '\n' )
		return `<!doctype html><html><head><meta charset="utf-8"><title>${ article.title }</title></head><body><h1>${ article.title }</h1>\n${ body }\n</body></html>`
	}

	export function $bog_agentalfa_alfa_web_parser_mock_fetch( db: $bog_agentalfa_alfa_web_parser_mock_store, uri: string ): unknown {
		const url = new URL( uri, 'http://mock' )
		const days = Number( url.searchParams.get( 'days' ) ) || 7
		const path = url.pathname
		if( path === '/api/health' ) return { ok: true, db: true, version: 'mock' }
		if( path === '/api/stats' ) return $bog_agentalfa_alfa_web_parser_mock_stats( db, days )
		if( path === '/api/sources' ) return db.sources
		if( path === '/api/articles' ) return $bog_agentalfa_alfa_web_parser_mock_articles( db, url.searchParams )
		if( path === '/api/llm-usage' ) return $bog_agentalfa_alfa_web_parser_mock_llm_usage( db, days )
		if( path === '/api/taxonomy' ) return $bog_agentalfa_alfa_web_parser_mock_taxonomy
		const article = /^\/api\/articles\/(\d+)$/.exec( path )
		if( article ) {
			const found = $bog_agentalfa_alfa_web_parser_mock_article( db, Number( article[ 1 ] ) )
			if( found ) return found
		}
		return $mol_fail( new Error( `404 Not Found: ${ path }` ) )
	}

}
