namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_feed extends $.$bog_agentalfa_alfa_web_business_feed {

		override rows() {
			const latest = this.client().latest()
			return [
				this.Back(), this.Head(),
				... latest ? [ this.Cut(), this.Cards() ] : [ this.Empty() ],
				this.Disclaimer(),
			]
		}

		override empty() {
			return this.client().latest() ? 'В этом разрезе событий нет.' : 'Подборка для вашей компании готовится: новости появятся здесь, как только будут разобраны. Страница обновится сама.'
		}

		@ $mol_mem
		indexes() {
			const items = this.client().items().map( ( item, index ) => ( { item, index } ) )
			switch( this.cut() ) {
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

	}

}
