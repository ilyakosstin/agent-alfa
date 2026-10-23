namespace $.$$ {

	export class $bog_agentalfa_panel_ref extends $.$bog_agentalfa_panel_ref {

		override arg() {
			return $bog_agentalfa_panel_ref_arg( this.ref(), this.news_src() ) ?? {}
		}

		override uri() {
			return $bog_agentalfa_panel_ref_arg( this.ref(), this.news_src() ) ? super.uri() : ''
		}

	}

}
