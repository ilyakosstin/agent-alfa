namespace $.$$ {

	export const $bog_agentalfa_alfa_web_business_directions: Record< string, string > = {
		threat: 'риск', opportunity: 'возможность', mixed: 'риск и возможность',
	}

	export class $bog_agentalfa_alfa_web_business_card extends $.$bog_agentalfa_alfa_web_business_card {

		entry() {
			return this.client().entry( this.index() )!
		}

		override item_arg() {
			return { client_news: 'item', client_item: String( this.index() ) }
		}

		override sub() {
			return [ this.Badges(), this.Title(), ... this.lead() ? [ this.Lead() ] : [] ]
		}

		override badges() {
			return [
				this.Level(),
				... this.direction_title() ? [ this.Direction() ] : [],
				... this.depth_title() ? [ this.Depth() ] : [],
			]
		}

		override level() {
			return $bog_agentalfa_alfa_web_business_level( this.entry().importance )[ 0 ]
		}

		override tone() {
			return $bog_agentalfa_alfa_web_business_level( this.entry().importance )[ 1 ]
		}

		override direction() {
			return this.entry().direction ?? ''
		}

		override direction_title() {
			return $bog_agentalfa_alfa_web_business_directions[ this.direction() ] ?? ''
		}

		override depth() {
			const entry = this.entry()
			return entry.status === 'deep_running' ? 'running' : entry.deep && entry.status !== 'digest' ? 'deep' : ''
		}

		override depth_title() {
			return ( { running: 'анализируем…', deep: 'подробный анализ' } as Record< string, string > )[ this.depth() ] ?? ''
		}

		override title() {
			return this.entry().insight.title
		}

		override lead() {
			const item = this.entry().insight
			return ( item.why_it_matters[ 0 ] ?? item.consequences[ 0 ] ?? item.what_happened[ 0 ] )?.text ?? ''
		}

	}

}
