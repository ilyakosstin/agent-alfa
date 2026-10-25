namespace $.$$ {

	export class $bog_agentalfa_alfa_web_digest extends $.$bog_agentalfa_alfa_web_digest {

		data() {
			return this.digest() as unknown as $bog_agentalfa_alfa_web_dto_digest
		}

		override title() {
			return this.draft() ? 'Черновик дайджеста' : 'Дайджест'
		}

		override note() {
			const d = this.data()
			return `Сформирован ${ $bog_agentalfa_alfa_web_date( d.generated_at ) } · новостей: ${ d.items.length }`
		}

		override empty_text() {
			return this.data().items.length ? '' : 'Важных событий нет.'
		}

		override items() {
			return this.data().items.map( ( _, index ) => this.Insight( index ) )
		}

		override insight( index: number ) {
			return this.data().items[ index ] as any
		}

		override insight_key( index: number ) {
			return String( index )
		}

		override insight_host() {
			return this.draft() ? null : this.host()
		}

		override skipped() {
			const list = this.data().considered_but_skipped
			return list.length ? [ this.Skipped_title(), ... list.map( ( _, index ) => this.Skip( index ) ) ] : []
		}

		override skip_ref( index: number ) {
			return this.data().considered_but_skipped[ index ].source
		}

		override skip_reason( index: number ) {
			return `— ${ this.data().considered_but_skipped[ index ].reason }`
		}

		override gaps() {
			const gaps = this.data().data_gaps
			return gaps.length ? [ '### Не хватило данных', '', ... gaps.map( g => `- ${ g }` ) ].join( '\n' ) : ''
		}

		override disclaimer() {
			return this.data().disclaimer
		}

		override rows() {
			const d = this.data()
			return super.rows().filter( view => !(
				( view === this.Gaps() && !d.data_gaps.length ) || ( view === this.Skipped() && !d.considered_but_skipped.length )
			) )
		}

	}

}
