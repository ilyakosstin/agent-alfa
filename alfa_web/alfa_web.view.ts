namespace $.$$ {

	export class $bog_agentalfa_alfa_web extends $.$bog_agentalfa_alfa_web {

		console_opened() {
			return this.$.$mol_state_arg.value( 'section' ) !== null
		}

		override screens() {
			const title = this.console_opened() ? this.Console_screen().page_title() : this.Client_screen().page_title()
			if( this.$.$mol_dom_context.document.title !== title ) this.$.$mol_dom_context.document.title = title
			return [ this.console_opened() ? this.Console_screen() : this.Client_screen() ]
		}

	}

}
