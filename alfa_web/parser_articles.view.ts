namespace $.$$ {

	export class $bog_agentalfa_alfa_web_parser_articles extends $.$bog_agentalfa_alfa_web_parser_articles {

		override pages() {
			return [
				this.List(),
				... this.article_id() ? [ this.Article() ] : [],
			]
		}

		override article_id() {
			return Number( this.$.$mol_state_arg.value( 'particle' ) ) || 0
		}

		@ $mol_mem
		filter_base(): $bog_agentalfa_alfa_web_parser_filter {
			return {
				status: this.status(),
				source: this.source(),
				type: this.type(),
				event_type: this.event_type(),
				okved: this.okved(),
				product: this.product(),
				region: this.region(),
				min_relevance: this.min_relevance(),
				q: this.q().trim(),
				from: this.from(),
				to: this.to(),
				sort: this.sort(),
			}
		}

		@ $mol_mem_key
		page_by( key: string, next?: number ) {
			return next ?? 1
		}

		override page( next?: number ) {
			if( next !== undefined ) next = Math.max( 1, Math.min( next, this.page_count() ) )
			return this.page_by( JSON.stringify( this.filter_base() ), next )
		}

		@ $mol_mem
		result() {
			return this.api().articles( { ... this.filter_base(), page: this.page(), page_size: this.page_size() } )
		}

		@ $mol_mem
		page_count() {
			return Math.max( 1, Math.ceil( this.result().total / this.page_size() ) )
		}

		override total_text() {
			return `Найдено: ${ $bog_agentalfa_alfa_web_parser_format_int( this.result().total ) }`
		}

		override pages_text() {
			return `из ${ this.page_count() }`
		}

		@ $mol_mem
		override items() {
			return this.result().items.map( item => this.Item( item.id ) )
		}

		item( id: number ) {
			return this.result().items.find( item => item.id === id )!
		}

		override item_arg( id: number ) {
			return { article: String( id ) }
		}

		override item_title( id: number ) {
			return this.item( id ).title
		}

		override item_meta( id: number ) {
			const item = this.item( id )
			return [
				item.source_name,
				$bog_agentalfa_alfa_web_parser_format_datetime( item.published_at ),
				... item.business_relevance === null ? [] : [ `релевантность ${ $bog_agentalfa_alfa_web_parser_format_score( item.business_relevance ) }` ],
				... item.filter_reason ? [ `причина: ${ item.filter_reason }` ] : [],
			].join( ' · ' )
		}

		override item_status( id: number ) {
			return this.item( id ).status
		}

		override item_tone( id: number ) {
			return $bog_agentalfa_alfa_web_parser_status_tone( this.item( id ).status )
		}

		override item_tags( id: number ) {
			const item = this.item( id )
			return [
				... item.event_type ? [ this.api().label( 'event_type', item.event_type ) ] : [],
				... item.okved_sections,
				... item.products_affected,
				... item.regions,
			].join( ' · ' )
		}

		dict( all: string, entries: [ string, string ][] ) {
			return Object.fromEntries( [ [ '', all ], ... entries ] ) as Record< string, string >
		}

		axis_dict( all: string, axis: string ) {
			return this.dict( all, Object.keys( this.api().axis( axis ) ).map( code => [ code, `${ code } · ${ this.api().label( axis, code ) }` ] ) )
		}

		@ $mol_mem
		override status( next?: string ) {
			return next ?? ( this.api().mode() === 'live' ? 'body_done' : '' )
		}

		override status_dict() {
			return this.dict( 'Все статусы', $bog_agentalfa_alfa_web_parser_statuses.map( status => [ status, status ] ) )
		}

		@ $mol_mem
		override source_dict() {
			return this.dict( 'Все источники', this.api().sources().map( source => [ source.id, source.name ] ) )
		}

		@ $mol_mem
		override type_dict() {
			const types = new Set( [ 'media', 'regulator', 'alfa_analytics', ... this.api().sources().map( source => source.type ) ] )
			return this.dict( 'Все типы', [ ... types ].map( type => [ type, type ] ) )
		}

		@ $mol_mem
		override event_type_dict() {
			return this.axis_dict( 'Все события', 'event_type' )
		}

		@ $mol_mem
		override okved_dict() {
			return this.axis_dict( 'Весь ОКВЭД', 'okved_sections' )
		}

		@ $mol_mem
		override product_dict() {
			return this.axis_dict( 'Все продукты', 'products_affected' )
		}

		@ $mol_mem
		override region_dict() {
			return this.dict( 'Все регионы', Object.keys( this.api().axis( 'regions' ) ).map( region => [ region, region ] ) )
		}

	}

}
