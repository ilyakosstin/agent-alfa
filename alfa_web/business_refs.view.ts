namespace $.$$ {

	export class $bog_agentalfa_alfa_web_business_refs extends $.$bog_agentalfa_alfa_web_business_refs {

		keys() {
			return $bog_agentalfa_alfa_web_business_ref_keys( this.client().sources( this.index() ), this.refs() )
		}

		override items() {
			return this.keys().map( key => key.startsWith( 'a:' ) ? this.Alfa( key ) : this.News( key ) )
		}

		override news_uri( key: string ) {
			return $bog_agentalfa_alfa_web_business_url( this.client().sources( this.index() ), [ key.slice( 2 ) ] )
		}

		override alfa_open( key: string ) {
			this.client().kb_ref( key.slice( 2 ) )
		}

	}

}
