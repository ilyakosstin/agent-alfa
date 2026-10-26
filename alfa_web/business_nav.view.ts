namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_nav extends $.$bog_agentalfa_alfa_web_business_nav {

		override sub() {
			return [ this.Icon(), this.Title(), ... this.badge() ? [ this.Badge() ] : [] ]
		}

	}

}
