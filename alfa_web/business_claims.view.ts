namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_claims extends $.$bog_agentalfa_alfa_web_business_claims {

		list() {
			return this.claims() as unknown as $bog_agentalfa_alfa_web_business_claim[]
		}

		override rows() {
			return this.list().map( ( _, index ) => this.Claim( index ) )
		}

		// значок происхождения — перед текстом; пересказ новости — ссылка на неё, пересказ материала Альфа-Банка — выдержка во всплывающем окне; цитат не показываем
		override claim_sub( index: number ) {
			const main = this.claim_url( index ) ? this.Link( index ) : this.main_alfa( index ) ? this.Alfa( index ) : this.Text( index )
			return [ this.Chips( index ), main, ... this.extras( index ).map( ref => this.Extra( `${ index }|${ ref }` ) ) ]
		}

		claim_alfa_refs( index: number ) {
			const claim = this.list()[ index ]
			const docs = new Set< string >()
			return [ ... claim.refs ?? [], ... ( claim.bank_facts ?? [] ).map( f => f.ref ) ].filter( ref => ref.startsWith( 'alfa:' ) && !docs.has( ref.split( '#' )[ 0 ] ) && !!docs.add( ref.split( '#' )[ 0 ] ) )
		}

		// сам текст — ссылка на материал банка, если он пересказывает именно его (и нет ссылки на новость)
		main_alfa( index: number ) {
			return !this.claim_url( index ) && this.list()[ index ].origin === 'alfa_view' ? this.claim_alfa_refs( index )[ 0 ] ?? '' : ''
		}

		// остальные материалы банка, использованные в утверждении, — отдельными кликабельными строками
		extras( index: number ) {
			const main = this.main_alfa( index )
			return this.claim_alfa_refs( index ).filter( ref => ref !== main )
		}

		override alfa_open( index: number ) {
			this.client().kb_ref( this.main_alfa( index ) )
		}

		override extra_open( key: string ) {
			this.client().kb_ref( key.slice( key.indexOf( '|' ) + 1 ) )
		}

		override extra_text( key: string ) {
			const ref = key.slice( key.indexOf( '|' ) + 1 )
			const doc = this.client().json< { title: string } >( `/kb/docs/${ encodeURIComponent( ref.slice( 'alfa:'.length ).split( '#' )[ 0 ] ) }` )
			return `Материал Альфа-Банка: «${ doc.title }»`
		}

		override claim_kinds( index: number ) {
			const claim = this.list()[ index ]
			return claim.origin === 'model_inference' ? [ 'ai', ... $bog_agentalfa_alfa_web_business_kinds( claim ).filter( kind => kind !== 'ai' ) ] : $bog_agentalfa_alfa_web_business_kinds( claim )
		}

		override claim_text( index: number ) {
			return $bog_agentalfa_alfa_web_business_clean( this.list()[ index ].text )
		}

	}

}
