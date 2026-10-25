namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_feed extends $.$bog_agentalfa_alfa_web_business_feed {

		override empty() {
			return this.client().entries().length ? 'В этом разрезе событий нет.' : 'Важных событий пока нет — фоновый анализ проверяет новости каждые несколько минут.'
		}

		@ $mol_mem
		indexes() {
			const entries = this.client().entries().map( ( entry, index ) => ( { entry, index } ) )
			const cut = this.cut()
			return entries.filter( ( { entry } ) => {
				if( cut === 'high' ) return entry.level === 'high'
				if( cut === 'threat' ) return entry.direction === 'threat' || entry.direction === 'mixed'
				if( cut === 'opportunity' ) return entry.direction === 'opportunity' || entry.direction === 'mixed'
				return true
			} ).map( x => x.index )
		}

		override cards() {
			return this.indexes().map( index => this.Card( index ) )
		}

		override card_index( index: number ) {
			return index
		}

	}

}
