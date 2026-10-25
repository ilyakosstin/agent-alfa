namespace $.$$ {

	export class $bog_agentalfa_alfa_web_levels extends $.$bog_agentalfa_alfa_web_levels {

		override cells() {
			return Array.from( { length: this.max() }, ( _, index ) => this.Cell( index ) )
		}

		override on( index: number ) {
			return index < this.level()
		}

	}

}
