namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_news extends $.$bog_agentalfa_alfa_web_business_news {

		override sub() {
			return [ this.Head(), this.client().entries().length ? this.Cards() : this.Empty(), this.Refresh() ]
		}

		override title() {
			const role = this.client().role_title()
			return role ? `Что важно сегодня · ${ role }` : 'Что важно сегодня'
		}

		override all_title() {
			const count = this.client().entries().length
			return count ? `Все события · ${ count }` : 'Все события'
		}

		override cards() {
			return this.client().entries().slice( 0, 3 ).map( ( _, index ) => this.Card( index ) )
		}

		override card_index( index: number ) {
			return index
		}

	}

}
