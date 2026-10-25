namespace $.$$ {

	const header_axes = [
		'event_type', 'okved_sections', 'okved_codes', 'products_affected', 'macro_factors', 'regions',
		'trade_countries', 'company_size_relevance', 'ownership_relevance', 'direction', 'horizon',
	] as const

	const axis_titles: Record< string, string > = {
		event_type: 'Тип события',
		okved_sections: 'ОКВЭД',
		okved_codes: 'Коды ОКВЭД',
		products_affected: 'Продукты',
		macro_factors: 'Макрофакторы',
		regions: 'Регионы',
		trade_countries: 'Страны',
		company_size_relevance: 'Размер бизнеса',
		ownership_relevance: 'Собственность',
		direction: 'Направление',
		horizon: 'Горизонт',
	}

	export class $bog_agentalfa_alfa_web_parser_article extends $.$bog_agentalfa_alfa_web_parser_article {

		@ $mol_mem
		data() {
			return this.api().article( this.id() )
		}

		override article_title() {
			return this.data().title
		}

		override url() {
			return this.data().url
		}

		override raw_uri() {
			return this.api().raw_uri( this.id() )
		}

		@ $mol_mem
		override sections() {
			const data = this.data()
			return [
				... this.reason() ? [ this.Reason() ] : [],
				this.Meta(),
				... data.header ? [ this.Header() ] : [],
				... data.text ? [ this.Text_section() ] : [],
				... data.facts.length ? [ this.Facts_section() ] : [],
				... data.numbers.length ? [ this.Numbers_section() ] : [],
				... data.chunks.length ? [ this.Chunks_section() ] : [],
			]
		}

		override reason() {
			const data = this.data()
			return [
				... data.filter_reason ? [ `Причина отсева: ${ data.filter_reason }` ] : [],
				... data.error ? [ `Ошибка: ${ data.error }` ] : [],
				... data.duplicate_of ? [ `Дубликат статьи #${ data.duplicate_of }` ] : [],
			].join( ' · ' )
		}

		@ $mol_mem
		meta() {
			const data = this.data()
			const entries: [ string, string ][] = [
				[ 'Источник', `${ data.source_name } (${ data.source_type })` ],
				[ 'Статус', data.status ],
				[ 'Опубликовано', `${ $bog_agentalfa_alfa_web_parser_format_datetime( data.published_at ) } (${ data.published_at_source ?? '—' })` ],
				[ 'Скачано', $bog_agentalfa_alfa_web_parser_format_datetime( data.fetched_at ) ],
				[ 'Рубрика', data.rubric ?? '—' ],
				[ 'Discovery', data.discovery_method ?? '—' ],
				[ 'Извлечение', data.extraction_method ?? '—' ],
				[ 'Префильтр', $bog_agentalfa_alfa_web_parser_format_score( data.prefilter_score ) ],
				[ 'Релевантность', $bog_agentalfa_alfa_web_parser_format_score( data.business_relevance ) ],
				[ 'Фактов / чисел', `${ data.n_facts } / ${ data.n_numbers }` ],
			]
			return entries
		}

		@ $mol_mem
		override meta_items() {
			return this.meta().map( ( _, index )=> this.Meta_item( index ) )
		}

		override meta_title( index: number ) {
			return this.meta()[ index ][ 0 ]
		}

		override meta_value( index: number ) {
			return this.meta()[ index ][ 1 ]
		}

		header() {
			return this.data().header ?? {}
		}

		@ $mol_mem
		override header_content() {
			const header = this.header()
			return [
				... header.summary ? [ this.Summary() ] : [],
				... header_axes.filter( axis => this.axis_codes( axis ).length ).map( axis => this.Tag_group( axis ) ),
				... header.entities?.length ? [ this.Entities() ] : [],
				... header.claims_vs_opinions ? [ this.Claims() ] : [],
			]
		}

		override summary() {
			return this.header().summary ?? ''
		}

		override claims() {
			return this.header().claims_vs_opinions ?? ''
		}

		override entities() {
			return 'Сущности: ' + ( this.header().entities ?? [] )
				.map( entity => entity.inn ? `${ entity.name } (${ entity.type }, ИНН ${ entity.inn })` : `${ entity.name } (${ entity.type })` )
				.join( ', ' )
		}

		axis_codes( axis: string ) {
			const value = ( this.header() as Record< string, unknown > )[ axis ]
			if( Array.isArray( value ) ) return value.map( String )
			return typeof value === 'string' && value ? [ value ] : []
		}

		override tag_group_title( axis: string ) {
			return axis_titles[ axis ] ?? axis
		}

		override tag_group_tags( axis: string ) {
			return this.axis_codes( axis ).map( code => this.Tag( `${ axis }\t${ code }` ) )
		}

		override tag_label( key: string ) {
			const [ axis, code ] = key.split( '\t' )
			const label = this.api().label( axis, code )
			return label === code ? code : `${ code } · ${ label }`
		}

		override tag_hint( key: string ) {
			const [ axis, code ] = key.split( '\t' )
			return this.api().axis( axis )[ code ] ?? ''
		}

		@ $mol_mem
		highlight() {
			const text = this.data().text ?? ''
			return $bog_agentalfa_alfa_web_parser_highlight( text.length, this.data().facts.map( fact => ( {
				start: fact.start,
				end: fact.end,
				kind: fact.kind,
				hint: `${ fact.kind ?? 'fact' }: ${ fact.text }`,
			} ) ) )
		}

		@ $mol_mem
		override segments() {
			return this.highlight().map( ( _, index )=> this.Segment( index ) )
		}

		override segment_text( index: number ) {
			const segment = this.highlight()[ index ]
			return ( this.data().text ?? '' ).slice( segment.start, segment.end )
		}

		override segment_kind( index: number ) {
			return this.highlight()[ index ].kinds[ 0 ] ?? ''
		}

		override segment_overlap( index: number ) {
			return this.highlight()[ index ].kinds.length > 1
		}

		override segment_hint( index: number ) {
			return this.highlight()[ index ].hints.join( '\n' )
		}

		@ $mol_mem
		override fact_records() {
			return Object.fromEntries( this.data().facts.map( ( fact, index )=> [ index, {
				'Вид': fact.kind ?? 'fact',
				'Факт': fact.text,
				'Уверенность': $bog_agentalfa_alfa_web_parser_format_score( fact.confidence ),
				'Чанк': fact.chunk_idx ?? '—',
				'Позиция': fact.start === null || fact.end === null ? 'не найдена' : `${ fact.start }–${ fact.end }`,
			} ] ) )
		}

		@ $mol_mem
		override number_records() {
			return Object.fromEntries( this.data().numbers.map( ( number, index )=> [ index, {
				'Метрика': number.metric,
				'Значение': number.value,
				'Ед.': number.unit ?? '',
				'Дата': number.date ?? '',
				'Период': number.period ?? '',
				'Цитата': number.quote,
			} ] ) )
		}

		@ $mol_mem
		override chunks() {
			return this.data().chunks.map( ( _, index )=> this.Chunk( index ) )
		}

		override chunk_title( index: number ) {
			const chunk = this.data().chunks[ index ]
			return `Чанк #${ chunk.idx } · ${ $bog_agentalfa_alfa_web_parser_format_int( chunk.n_tokens ) } ток.`
		}

		override chunk_text( index: number ) {
			return this.data().chunks[ index ].text
		}

	}

}
