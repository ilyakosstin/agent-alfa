namespace $.$$ {

	type Found = { id: string, login: string, name: string, roles: { key: string, title: string, description: string }[] }

	export class $bog_agentalfa_alfa_web_business_login extends $.$bog_agentalfa_alfa_web_business_login {

		@ $mol_mem
		found( next?: Found | null ) {
			return next ?? null
		}

		@ $mol_mem
		error( next?: string ) {
			return next ?? ''
		}

		override rows() {
			const found = this.found()
			return [
				this.Brand(), this.Title(), this.Hint(),
				... found ? [ this.Roles(), this.Back() ] : [ this.Form() ],
				... this.error() ? [ this.Error() ] : [],
				... found ? [] : [ this.Demo(), this.Register() ],
			]
		}

		override title() {
			return this.found()?.name ?? 'Вход'
		}

		override hint() {
			return this.found() ? 'Кто вы в компании? От роли зависит, какие события и как мы объясняем.' : 'Логин компании — без пароля. Роль выберете на следующем шаге.'
		}

		override next_enabled() {
			return this.login().trim().length > 1
		}

		override next() {
			$mol_wire_async( this ).find( this.login() )
		}

		find( login: string ) {
			this.error( '' )
			try {
				this.found( this.client().login( login.trim().toLowerCase() ) )
			} catch( error: any ) {
				$mol_fail_catch( error )
				this.error( error.message )
			}
		}

		override back() {
			this.found( null )
		}

		override roles() {
			return ( this.found()?.roles ?? [] ).map( ( _, index ) => this.Role( index ) )
		}

		override role_title( index: number ) {
			return this.found()!.roles[ index ].title
		}

		override role_text( index: number ) {
			return this.found()!.roles[ index ].description
		}

		override enter( index: number ) {
			const found = this.found()!
			this.client().enter( found.login, found.id, found.roles[ index ].key )
		}

		logins() {
			try {
				return this.client().json< { login: string, name: string }[] >( '/auth/logins' )
			} catch( error ) {
				$mol_fail_catch( error )
				return []
			}
		}

		override demo() {
			return this.logins().map( ( _, index ) => this.Demo_login( index ) )
		}

		override demo_title( index: number ) {
			return this.logins()[ index ].name
		}

		override demo_pick( index: number ) {
			const login = this.logins()[ index ].login
			this.login( login )
			$mol_wire_async( this ).find( login )
		}

	}

}
