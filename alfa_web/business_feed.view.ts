namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_feed extends $.$bog_agentalfa_alfa_web_business_feed {

		override rows() {
			const latest = this.client().latest()
			return [
				this.Back(), this.Head(),
				... latest ? [ this.Generated(), this.Cut(), this.Cards() ] : [ this.Empty() ],
				... latest?.digest.data_gaps.length ? [ this.Gaps() ] : [],
				this.Disclaimer(),
			]
		}

		override generated() {
			const at = this.client().latest()?.digest.generated_at
			return at ? `Подборка от ${ at.slice( 0, 16 ).replace( 'T', ' ' ) }` : ''
		}

		override empty() {
			return this.client().latest() ? 'В этом разрезе событий нет.' : 'Подборки пока нет — нажмите «Обновить подборку».'
		}

		@ $mol_mem
		indexes() {
			const items = this.client().items().map( ( item, index ) => ( { item, index } ) )
			switch( this.cut() ) {
				case 'bank': return items.filter( x => !x.item.no_bank_view ).map( x => x.index )
				case 'high': return items.filter( x => x.item.importance >= 0.6 ).map( x => x.index )
				default: return items.sort( ( a, b ) => b.item.importance - a.item.importance ).map( x => x.index )
			}
		}

		override cards() {
			return this.indexes().map( index => this.Card( index ) )
		}

		override card_index( index: number ) {
			return index
		}

		override gaps() {
			return ( this.client().latest()?.digest.data_gaps ?? [] ).map( ( _, index ) => this.Gap( index ) )
		}

		override gap( index: number ) {
			return this.client().latest()!.digest.data_gaps[ index ]
		}

	}

}
