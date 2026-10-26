namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_card extends $.$bog_agentalfa_alfa_web_business_card {

		item() {
			return this.client().item( this.index() )!
		}

		override item_arg() {
			return { client_news: 'item', client_item: String( this.index() ) }
		}

		override Icon() {
			const icons: Record< string, $mol_view > = {
				logistics: this.Icon_logistics(), ship: this.Icon_ship(), bank: this.Icon_bank(), chart: this.Icon_chart(),
				currency: this.Icon_currency(), shield: this.Icon_shield(), factory: this.Icon_factory(), world: this.Icon_world(),
				fuel: this.Icon_fuel(), people: this.Icon_people(), law: this.Icon_law(), news: this.Icon_news(),
			}
			return icons[ this.item().card?.icon ?? 'news' ] ?? this.Icon_news()
		}

		override marks() {
			return [ ... this.tone() === 'hi' ? [ this.Level(), this.Dot() ] : [] ]
		}

		override level() {
			return 'Важно'
		}

		override tone() {
			return $bog_agentalfa_alfa_web_business_level( this.item().importance )[ 1 ]
		}

		override title() {
			return this.item().card?.headline || this.item().title
		}

		override lead() {
			const item = this.item()
			return item.card?.hint || ( item.consequences[ 0 ] ?? item.why_it_matters[ 0 ] )?.text || ''
		}

	}

}
