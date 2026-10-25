namespace $.$$ {

	export class $bog_agentalfa_alfa_web_log extends $.$bog_agentalfa_alfa_web_log {

		list() {
			return ( this.events() as unknown as $bog_agentalfa_alfa_web_dto_event[] )
				.filter( e => e.kind !== 'status' && ( e.kind !== 'log' || this.verbose() || e.level === 'warning' || e.level === 'error' ) )
		}

		override rows() {
			return this.list().map( e => this.Row( e.i ) )
		}

		override row_item( i: number ) {
			return this.list().find( e => e.i === i ) as any
		}

		override verbose( next?: boolean ) {
			return this.$.$mol_state_local.value( 'bog_agentalfa_alfa_web_verbose', next ) ?? false
		}

		override tools() {
			return this.running() ? super.tools() : [ this.Verbose() ]
		}

	}

}
