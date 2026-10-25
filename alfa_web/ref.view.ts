namespace $.$$ {

	export class $bog_agentalfa_alfa_web_ref extends $.$bog_agentalfa_alfa_web_ref {

		override arg() {
			return $bog_agentalfa_alfa_web_ref_arg( this.ref(), this.news_src() ) ?? {}
		}

		override uri() {
			return $bog_agentalfa_alfa_web_ref_arg( this.ref(), this.news_src() ) ? super.uri() : ''
		}

	}

}
