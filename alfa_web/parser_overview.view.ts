namespace $.$$ {

	export class $bog_agentalfa_alfa_web_parser_overview extends $.$bog_agentalfa_alfa_web_parser_overview {

		stats() {
			return this.api().stats( this.days() )
		}

		usage() {
			return this.api().llm_usage( this.days() )
		}

		override last_day() {
			return $bog_agentalfa_alfa_web_parser_format_int( this.stats().totals.last_24h )
		}

		override total_note() {
			return `${ $bog_agentalfa_alfa_web_parser_format_int( this.stats().totals.articles ) } за ${ this.days() } дн.`
		}

		override passed() {
			return $bog_agentalfa_alfa_web_parser_format_int( this.stats().totals.prefiltered )
		}

		override filtered_note() {
			return `отсеяно ${ $bog_agentalfa_alfa_web_parser_format_int( this.stats().totals.filtered_out ) }`
		}

		override with_body() {
			return $bog_agentalfa_alfa_web_parser_format_int( this.stats().totals.body_done )
		}

		override failed() {
			return $bog_agentalfa_alfa_web_parser_format_int( this.stats().totals.failed )
		}

		override spent() {
			return $bog_agentalfa_alfa_web_parser_format_rub( this.usage().spent_today_rub )
		}

		override budget() {
			return `из ${ $bog_agentalfa_alfa_web_parser_format_rub( this.usage().daily_budget_rub ) }`
		}

		@ $mol_mem
		day_statuses() {
			const set = new Set< string >()
			for( const day of this.stats().by_day ) for( const status of Object.keys( day.by_status ) ) set.add( status )
			return [ ... set ].sort()
		}

		@ $mol_mem
		override days_graphs() {
			return [
				... this.day_statuses().map( status => this.Day_line( status ) ),
				this.Day_ruler(),
				this.Day_marks(),
			]
		}

		override day_status( status: string ) {
			return status
		}

		override day_color( status: string ) {
			return $bog_agentalfa_alfa_web_parser_status_color( status )
		}

		override day_series( status: string ) {
			return this.stats().by_day.map( day => day.by_status[ status ] ?? 0 )
		}

		override day_labels() {
			return this.stats().by_day.map( day => $bog_agentalfa_alfa_web_parser_format_day( day.day ) )
		}

		override event_type_counts() {
			return this.stats().by_event_type
		}

		override okved_counts() {
			return this.stats().by_okved_section
		}

		override product_counts() {
			return this.stats().by_product
		}

		override relevance_y() {
			return this.stats().relevance_histogram.map( bin => bin.count )
		}

		override relevance_labels() {
			return this.stats().relevance_histogram.map( bin => bin.bin.toFixed( 1 ) )
		}

	}

}
