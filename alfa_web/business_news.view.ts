namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_news extends $.$bog_agentalfa_alfa_web_business_news {

		override sub() {
			return [ this.Head(), this.client().items().length ? this.Cards() : this.Empty() ]
		}

		override subtitle() {
			const role = this.client().role()
			return [ this.client().company()?.name ?? '', role === 'other' ? 'Общая аналитика' : `Для ${ this.client().role_info().for }` ].join( ' · ' )
		}

		override all_title() {
			const count = this.client().items().length
			return count > 3 ? `Вся аналитика (${ count })` : 'Вся аналитика'
		}

		override cards() {
			return this.client().items().slice( 0, 3 ).map( ( _, index ) => this.Card( index ) )
		}

		override card_index( index: number ) {
			return index
		}

	}

}
