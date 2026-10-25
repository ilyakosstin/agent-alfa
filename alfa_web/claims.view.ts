namespace $.$$ {

	export class $bog_agentalfa_alfa_web_claims extends $.$bog_agentalfa_alfa_web_claims {

		override items() {
			return this.claims().map( ( _, index ) => this.Claim( index ) )
		}

		override claim( index: number ) {
			return this.claims()[ index ] as any
		}

	}

}
