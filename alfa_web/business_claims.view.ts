namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_claims extends $.$bog_agentalfa_alfa_web_business_claims {

		list() {
			return this.claims() as unknown as $bog_agentalfa_alfa_web_business_claim[]
		}

		override rows() {
			return this.list().map( ( _, index ) => this.Claim( index ) )
		}

		// значок происхождения — перед текстом, источники (новость, материал Альфа-Банка) — после; цитат и технических обозначений пользователю не показываем
		override claim_sub( index: number ) {
			return [ this.Chips( index ), this.Text( index ), ... this.claim_refs( index ).length && $bog_agentalfa_alfa_web_business_ref_keys( this.client().sources( this.index() ), this.claim_refs( index ) ).length ? [ this.Refs( index ) ] : [] ]
		}

		override claim_kinds( index: number ) {
			const claim = this.list()[ index ]
			return claim.origin === 'model_inference' ? [ 'ai', ... $bog_agentalfa_alfa_web_business_kinds( claim ).filter( kind => kind !== 'ai' ) ] : $bog_agentalfa_alfa_web_business_kinds( claim )
		}

		override claim_refs( index: number ) {
			const claim = this.list()[ index ]
			return [ ... claim.refs ?? [], ... ( claim.bank_facts ?? [] ).map( f => f.ref ) ]
		}

		override claim_text( index: number ) {
			return $bog_agentalfa_alfa_web_business_clean( this.list()[ index ].text )
		}

	}

}
