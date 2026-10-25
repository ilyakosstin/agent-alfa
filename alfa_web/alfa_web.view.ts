namespace $.$$ {

	export class $bog_agentalfa_alfa_web extends $.$bog_agentalfa_alfa_web {

		console_opened() {
			return this.$.$mol_state_arg.value( 'section' ) !== null
		}

		override screens() {
			return [ this.console_opened() ? this.Console_screen() : this.Client_screen() ]
		}

	}

}
