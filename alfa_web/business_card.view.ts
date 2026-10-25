namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_card extends $.$bog_agentalfa_alfa_web_business_card {

		item() {
			return this.client().item( this.index() )!
		}

		override item_arg() {
			return { client_news: 'item', client_item: String( this.index() ) }
		}

		override sub() {
			return [ this.Badges(), this.Title(), ... this.lead() ? [ this.Lead() ] : [], this.Sources() ]
		}

		override badges() {
			return [ this.Level(), ... this.item().no_bank_view ? [] : [ this.Bank() ] ]
		}

		override level() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 0 ]
		}

		override tone() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 1 ]
		}

		override title() {
			return this.item().title
		}

		override lead() {
			const item = this.item()
			return ( item.consequences[ 0 ] ?? item.why_it_matters[ 0 ] )?.text ?? ''
		}

		override sources_text() {
			return `Источников: ${ this.item().sources.length }`
		}

	}

}
