namespace $.$$ {

	export class $bog_agentalfa_alfa_web_runs extends $.$bog_agentalfa_alfa_web_runs {

		current() {
			return this.$.$mol_state_arg.value( 'run' ) ?? ''
		}

		override pages() {
			const run = this.current()
			return [
				this.List(),
				... run ? this.Run( run ).pages() : [],
			]
		}

		override auto() {
			const run = this.current()
			if( run ) this.Run( run ).auto()
		}

		override run_id( id: string ) {
			return id
		}

		@ $mol_mem
		override rows() {
			return this.api().runs().map( run => this.Row( run.run_id ) )
		}

		row( id: string ) {
			return this.api().runs().find( run => run.run_id === id )!
		}

		override row_arg( id: string ) {
			return { run: id }
		}

		override row_title( id: string ) {
			const r = this.row( id )
			return `${ this.api().company_name( r.company_id ) } — ${ r.question ?? 'дайджест' }`
		}

		override row_meta( id: string ) {
			const r = this.row( id )
			const at = $bog_agentalfa_alfa_web_date( r.created_at )
			return [ at === '—' ? r.run_id : at, r.role ? $bog_agentalfa_alfa_web_roles[ r.role ] ?? r.role : 'роль не указана' ].join( ' · ' )
		}

		override row_tags( id: string ) {
			const r = this.row( id )
			const status = r.status ?? ''
			return [
				this.Tag( [ id, status, status === 'done' ? 'co' : status === 'error' ? 'warn' : '' ] ),
				... r.stub ? [ this.Tag( [ id, 'заглушка', '' ] ) ] : [],
			]
		}

		override tag_text( key: [ string, string, string ] ) {
			return key[ 1 ]
		}

		override tag_tone( key: [ string, string, string ] ) {
			return key[ 2 ]
		}

	}

}
