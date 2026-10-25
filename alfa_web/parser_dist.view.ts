namespace $.$$ {

	export class $bog_agentalfa_alfa_web_parser_dist extends $.$bog_agentalfa_alfa_web_parser_dist {

		count_list() {
			return this.counts() as readonly $bog_agentalfa_alfa_web_parser_count[]
		}

		@ $mol_mem
		count_max() {
			return Math.max( 1, ... this.count_list().map( item => item.count ) )
		}

		@ $mol_mem
		override rows() {
			return this.count_list().map( ( _, index )=> this.Row( index ) )
		}

		code( index: number ) {
			return this.count_list()[ index ].code
		}

		override row_label( index: number ) {
			return this.api().label( this.axis(), this.code( index ) )
		}

		override row_hint( index: number ) {
			return `${ this.code( index ) }: ${ this.api().axis( this.axis() )[ this.code( index ) ] ?? '' }`
		}

		override row_portion( index: number ) {
			return this.count_list()[ index ].count / this.count_max()
		}

		override row_count( index: number ) {
			return $bog_agentalfa_alfa_web_parser_format_int( this.count_list()[ index ].count )
		}

	}

}
