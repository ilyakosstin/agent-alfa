namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_chips extends $.$bog_agentalfa_alfa_web_business_chips {

		override chips() {
			return this.kinds().map( kind => this.Chip( kind ) )
		}

		override chip_kind( kind: string ) {
			return kind
		}

	}

}
