namespace $.$$ {

	type user = { name: string, role: string }

	export class $bog_agentalfa_panel_company_form extends $.$bog_agentalfa_panel_company_form {

		@ $mol_mem
		users( next?: user[] ): user[] {
			return next ?? [ { name: 'Генеральный директор', role: 'ceo' }, { name: 'Финансовый директор', role: 'cfo' } ]
		}

		override user_rows() {
			return this.users().map( ( _, index ) => this.User_row( index ) )
		}

		override user_name( index: number, next?: string ) {
			if( next === undefined ) return this.users()[ index ]?.name ?? ''
			this.users( this.users().map( ( user, i ) => i === index ? { ... user, name: next } : user ) )
			return next
		}

		override user_role( index: number, next?: string ) {
			if( next === undefined ) return this.users()[ index ]?.role ?? 'other'
			this.users( this.users().map( ( user, i ) => i === index ? { ... user, role: next } : user ) )
			return next
		}

		override user_drop( index: number ) {
			this.users( this.users().filter( ( _, i ) => i !== index ) )
		}

		override user_add() {
			this.users( [ ... this.users(), { name: '', role: 'other' } ] )
		}

		override role_dict() {
			return $bog_agentalfa_panel_roles
		}

		override product_options() {
			return $bog_agentalfa_panel_products
		}

		@ $mol_mem
		override driver_options() {
			return Object.fromEntries( this.api().meta().taxonomy.macro_factors.map( factor => [ factor.code, factor.description.split( /[,(]/ )[ 0 ] ] ) )
		}

		picked( dict: Record< string, boolean > ) {
			return Object.keys( dict ).filter( key => dict[ key ] )
		}

		@ $mol_mem
		busy( next?: boolean ) {
			return next ?? false
		}

		override submit_enabled() {
			return !this.busy() && Boolean( this.name().trim() && this.okved_code().trim() && this.okved_name().trim() )
		}

		override submit_title() {
			return this.busy() ? 'Создаём…' : 'Создать компанию'
		}

		override rows() {
			return this.error() ? super.rows() : super.rows().filter( view => view !== this.Error() )
		}

		override submit() {
			this.error( '' )
			this.busy( true )
			$mol_wire_async( this ).create()
		}

		create() {
			try {
				const res = this.api().post< { id: string } >( '/companies', {
					name: this.name().trim(),
					okved_code: this.okved_code().trim(),
					okved_name: this.okved_name().trim(),
					revenue_mln_rub: this.revenue(),
					region: this.region(),
					city: this.city(),
					ownership: this.ownership(),
					client_type: this.client_type(),
					workers: '51-250',
					age_gradation: '6-15',
					products: this.picked( this.products() ),
					drivers: this.picked( this.drivers() ),
					users: this.users(),
					does: this.does(),
					earns: this.earns(),
					depends: this.depends(),
					weak: this.weak(),
					trade_countries: this.countries().split( ',' ).map( s => s.trim() ).filter( Boolean ),
				} )
				this.api().reload( '/companies' )
				this.busy( false )
				this.$.$mol_state_arg.go( { section: 'companies', company: res.id, form: null } )
			} catch( error: any ) {
				if( $mol_promise_like( error ) ) $mol_fail_hidden( error )
				this.busy( false )
				this.error( error.message )
			}
		}

	}

}
