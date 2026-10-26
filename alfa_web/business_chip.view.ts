namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_chip extends $.$bog_agentalfa_alfa_web_business_chip {

		override Icon() {
			switch( this.kind() ) {
				case 'bank': return this.Icon_bank()
				case 'company': return this.Icon_company()
				case 'ai': return this.Icon_ai()
				case 'source': return this.Icon_source()
				default: return this.Icon_news()
			}
		}

		override label() {
			return $bog_agentalfa_alfa_web_business_kind_titles[ this.kind() ] ?? ''
		}

	}

}
