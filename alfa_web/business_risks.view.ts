namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_risks extends $.$bog_agentalfa_alfa_web_business_risks {

		list() {
			return this.claims() as unknown as $bog_agentalfa_alfa_web_business_claim[]
		}

		override rows() {
			return this.list().map( ( _, index ) => this.Risk( index ) )
		}

		// значки — только те источники, из которых сделан вывод
		override risk_kinds( index: number ) {
			return $bog_agentalfa_alfa_web_business_kinds( this.list()[ index ] )
		}

		override risk_text( index: number ) {
			return $bog_agentalfa_alfa_web_business_clean( this.list()[ index ].text )
		}

		// почему это применимо именно к компании — коротко, у каждого риска и каждой возможности
		override risk_applies( index: number ) {
			const applies = $bog_agentalfa_alfa_web_business_clean( this.list()[ index ].applies ?? '' )
			return applies ? `**Почему может быть важно:** ${ applies }` : ''
		}

		// подробный вывод: 2–5 шагов; если шагов нет (старый дайджест) — одно рассуждение
		steps( index: number ): $bog_agentalfa_alfa_web_business_claim[] {
			const claim = this.list()[ index ]
			if( claim.details?.length ) return claim.details
			return claim.reasoning ? [ { text: claim.reasoning, origin: 'model_inference', refs: claim.refs, quote: null, reasoning: null } ] : []
		}

		override risk_steps( index: number ) {
			return this.steps( index ).map( ( _, step ) => this.Step( [ index, step ] ) )
		}

		step( key: [ number, number ] ) {
			return this.steps( key[ 0 ] )[ key[ 1 ] ]
		}

		// пересказ новости — ссылка на неё, пересказ материала Альфа-Банка — выдержка во всплывающем окне; выводы и факты о компании — обычный текст
		override step_sub( key: [ number, number ] ) {
			const chips = this.Step_chips( key )
			if( this.step_url( key ) ) return [ chips, this.Step_link( key ) ]
			if( this.step_alfa_ref( key ) ) return [ chips, this.Step_alfa( key ) ]
			return [ chips, this.Step_text( key ) ]
		}

		override step_url( key: [ number, number ] ) {
			const step = this.step( key )
			return step.origin === 'news_fact' ? $bog_agentalfa_alfa_web_business_url( this.client().sources( this.index() ), step.refs ) : ''
		}

		step_alfa_ref( key: [ number, number ] ) {
			const step = this.step( key )
			return step.origin === 'alfa_view' ? ( step.refs ?? [] ).find( ref => ref.startsWith( 'alfa:' ) ) ?? '' : ''
		}

		override step_alfa_open( key: [ number, number ] ) {
			this.client().kb_ref( this.step_alfa_ref( key ) )
		}

		// выводы ИИ помечены значком ИИ; пересказы источников — значком источника
		override step_kinds( key: [ number, number ] ) {
			const step = this.step( key )
			if( step.origin === 'model_inference' ) return [ 'ai', ... $bog_agentalfa_alfa_web_business_kinds( step ).filter( kind => kind !== 'ai' ) ]
			return $bog_agentalfa_alfa_web_business_kinds( step )
		}

		override step_text( key: [ number, number ] ) {
			return $bog_agentalfa_alfa_web_business_clean( this.step( key ).text )
		}

	}

}
