namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_nav extends $.$bog_agentalfa_alfa_web_business_nav {

		override sub() {
			return [ this.Icon(), this.Title(), ... this.badge() ? [ this.Badge() ] : [] ]
		}

		override arg() {
			return this.section() ? { client_section: this.section(), client_news: null, client_item: null } : super.arg()
		}

		override current() {
			return !!this.section() && this.$.$mol_state_arg.value( 'client_section' ) === this.section()
		}

	}

}
