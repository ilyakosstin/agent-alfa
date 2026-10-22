namespace $.$$ {

	export class $bog_agentalfa_dashboard extends $.$bog_agentalfa_dashboard {

		override Spread_default() {
			return this.Overview()
		}

		override mode( next?: string ) {
			return this.Api().mode( next as 'mock' | 'live' | undefined )
		}

		override live() {
			return this.mode() === 'live'
		}

		override base( next?: string ) {
			return this.$.$mol_state_arg.value( 'api', next === undefined ? undefined : next || null ) ?? ''
		}

	}

}
