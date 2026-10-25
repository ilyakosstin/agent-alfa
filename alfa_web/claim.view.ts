namespace $.$$ {

	export class $bog_agentalfa_alfa_web_claim extends $.$bog_agentalfa_alfa_web_claim {

		data() {
			return this.claim() as unknown as $bog_agentalfa_alfa_web_dto_claim
		}

		override text() {
			return this.data().text
		}

		override rows() {
			return this.expanded() ? super.rows() : [ this.Head() ]
		}

		override body() {
			if( !this.expanded() ) return []
			const c = this.data()
			return [
				this.Origin(),
				... c.quote ? [ this.Quote() ] : [],
				... c.reasoning ? [ this.Reasoning() ] : [],
				... c.bank_facts?.length ? [ this.Bank_facts() ] : [],
			]
		}

		override origin() {
			const c = this.data()
			const names = [ $bog_agentalfa_alfa_web_origins[ c.origin ] ?? c.origin ]
			if( c.bank_facts?.length ) names.push( 'Альфа-Банк' )
			return `Источник: ${ names.join( ', ' ) }`
		}

		override quote() {
			return `«${ this.data().quote }»`
		}

		override reasoning() {
			return this.data().reasoning ?? ''
		}

		override bank_facts() {
			return ( this.data().bank_facts ?? [] ).map( ( _, index ) => this.Bank_fact( index ) )
		}

		override bank_fact_text( index: number ) {
			return this.data().bank_facts![ index ].text
		}

		override bank_fact_arg( index: number ) {
			const fact = this.data().bank_facts![ index ]
			return $bog_agentalfa_alfa_web_kb_arg( fact.ref, fact.quote )
		}

	}

}
