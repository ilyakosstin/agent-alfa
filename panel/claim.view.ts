namespace $.$$ {

	export class $bog_agentalfa_panel_claim extends $.$bog_agentalfa_panel_claim {

		data() {
			return this.claim() as unknown as $bog_agentalfa_panel_dto_claim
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
				... c.reasoning || c.origin === 'model_inference' ? [ this.Reasoning() ] : [],
				... c.refs.length ? [ this.Refs() ] : [],
			]
		}

		override origin() {
			return `Источник: ${ $bog_agentalfa_panel_origins[ this.data().origin ] ?? this.data().origin }`
		}

		override quote() {
			return `«${ this.data().quote }»`
		}

		override reasoning() {
			const r = this.data().reasoning
			return r ? `Как получен вывод: ${ r }` : 'Вывод модели; пояснение не приложено.'
		}

		override refs() {
			return this.data().refs.map( ref => this.Ref( ref ) )
		}

		override ref( id: string ) {
			return id
		}

	}

}
