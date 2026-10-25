namespace $.$$ {

	export class $bog_agentalfa_business_nav extends $.$bog_agentalfa_business_nav {

		override sub() {
			return [ this.Icon(), this.Title(), ... this.badge() ? [ this.Badge() ] : [] ]
		}

		/** Пункт-раздел ведёт на заглушку раздела (`#!section=<id>`), сбрасывая открытые новости. */
		override arg() {
			return this.section() ? { section: this.section(), news: null, item: null } : super.arg()
		}

		override current() {
			return !!this.section() && this.$.$mol_state_arg.value( 'section' ) === this.section()
		}

	}

}
