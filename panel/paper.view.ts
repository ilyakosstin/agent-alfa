namespace $.$$ {

	type page = { title: string, source: string, date: string, kicker: string, lead: string, body: string[], importance: number }

	export class $bog_agentalfa_panel_paper extends $.$bog_agentalfa_panel_paper {

		data() {
			return this.digest() as unknown as $bog_agentalfa_panel_dto_digest
		}

		@ $mol_mem_key
		page( index: number ): page {
			const item = this.data().items[ index ]
			const src = item.sources[ 0 ] ?? ''
			const kind = src.split( ':' )[ 0 ]
			const id = src.split( ':' ).slice( 1 ).join( ':' ).split( '#' )[ 0 ]
			try {
				const a = this.api().json< any >( `/data/${ kind === 'web' ? 'web' : 'news' }/${ encodeURIComponent( id ) }?src=${ this.news_src() }` )
				return {
					title: a.title, source: a.source ?? a.domain ?? src, date: a.published_at ?? '', kicker: a.header?.event_type ?? 'новости',
					lead: a.header?.summary ?? '', body: a.paragraphs ?? [], importance: item.importance,
				}
			} catch( error ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				return { title: item.title, source: src, date: '', kicker: 'новости', lead: '', body: [], importance: item.importance }
			}
		}

		total() {
			return this.data().items.length + 1
		}

		@ $mol_mem
		current( next?: number ) {
			return Math.max( 0, Math.min( this.total() - 1, next ?? 0 ) )
		}

		override prev() {
			this.current( this.current() - 1 )
		}

		override next() {
			this.current( this.current() + 1 )
		}

		override prev_enabled() {
			return this.current() > 0
		}

		override next_enabled() {
			return this.current() < this.total() - 1
		}

		override counter() {
			return `${ this.current() + 1 } / ${ this.total() }`
		}

		override sheets() {
			return [ ... this.data().items.map( ( _, i ) => this.Sheet( i ) ).reverse(), this.Front() ]
		}

		override front_flipped() {
			return this.current() > 0
		}

		override mast_for() {
			return `выпуск для: ${ this.company() }`
		}

		override mast_date() {
			const at = this.data().generated_at
			return at ? new Date( at ).toLocaleDateString( 'ru-RU', { day: 'numeric', month: 'long', year: 'numeric' } ) : ''
		}

		override toc() {
			return this.data().items.map( ( _, i ) => this.Toc_row( i ) )
		}

		override toc_name( i: number ) {
			return this.page( i ).title
		}

		override toc_source( i: number ) {
			return this.page( i ).source
		}

		override toc_page( i: number ) {
			return String( i + 2 )
		}

		override sheet_flipped( i: number ) {
			return this.current() > i + 1
		}

		override kicker( i: number ) {
			return this.page( i ).kicker
		}

		override page_no( i: number ) {
			return `стр. ${ i + 2 }`
		}

		override page_title( i: number ) {
			return this.page( i ).title
		}

		override page_by( i: number ) {
			const p = this.page( i )
			return [ p.source, ... p.date ? [ $bog_agentalfa_panel_date( p.date ) ] : [], `важность для компании ${ p.importance.toFixed( 2 ) }` ].join( ' · ' )
		}

		override page_lead( i: number ) {
			return this.page( i ).lead
		}

		override page_body( i: number ) {
			return this.page( i ).body.join( '\n\n' )
		}

	}

}
