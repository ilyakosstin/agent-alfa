namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_login extends $.$bog_agentalfa_alfa_web_business_login {

		override company_id( next?: string ) {
			return this.client().company_id( next )
		}

		override company_options() {
			return Object.fromEntries( this.client().companies().map( c => [ c.id, c.name ] ) )
		}

		override role( next?: string ) {
			return this.client().role( next )
		}

		// фиксированный набор ролей: последняя — «Другая роль» (общая аналитика, применимая ко всем)
		override role_options() {
			return Object.fromEntries( this.client().roles().map( r => [ r.id, r.title ] ) )
		}

		override role_hint() {
			return this.client().role_info().hint
		}

		override enter() {
			this.client().logged( true )
		}

	}

}
