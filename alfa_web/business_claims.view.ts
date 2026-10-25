namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_claims extends $.$bog_agentalfa_alfa_web_business_claims {

		list() {
			return this.claims() as unknown as $bog_agentalfa_alfa_web_business_claim[]
		}

		override rows() {
			return this.list().map( ( _, index ) => this.Claim( index ) )
		}

		override claim_sub( index: number ) {
			const claim = this.list()[ index ]
			return [
				this.Origin( index ), this.Text( index ),
				... claim.quote ? [ this.Quote( index ) ] : [],
				... claim.reasoning ? [ this.Reasoning( index ) ] : [],
			]
		}

		override origin_tone( index: number ) {
			return $bog_agentalfa_alfa_web_business_origins[ this.list()[ index ].origin ]?.[ 1 ] ?? ''
		}

		override origin_title( index: number ) {
			return $bog_agentalfa_alfa_web_business_origins[ this.list()[ index ].origin ]?.[ 0 ] ?? ''
		}

		override claim_text( index: number ) {
			return this.list()[ index ].text
		}

		override quote( index: number ) {
			return `«${ this.list()[ index ].quote }»`
		}

		override reasoning( index: number ) {
			return this.list()[ index ].reasoning ?? ''
		}

	}

}
