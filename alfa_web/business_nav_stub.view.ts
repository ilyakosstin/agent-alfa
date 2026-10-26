namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_nav_stub extends $.$bog_agentalfa_alfa_web_business_nav_stub {

		override sub() {
			return [ this.Icon(), this.Title(), ... this.badge() ? [ this.Badge() ] : [] ]
		}

	}

}
