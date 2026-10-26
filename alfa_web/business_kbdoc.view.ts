namespace $.$$ {

	type Doc = { doc_id: string, title: string, date: string, paragraphs: { id: string, text: string }[] }

	// полный материал Альфа-Банка: отдельная страница (открывается из анализа в новом окне), цитируемый абзац подсвечен
	export class $bog_agentalfa_alfa_web_business_kbdoc extends $.$bog_agentalfa_alfa_web_business_kbdoc {

		doc_id() {
			return this.$.$mol_state_arg.value( 'client_kbdoc' ) ?? ''
		}

		cited() {
			return this.$.$mol_state_arg.value( 'client_kbpara' ) ?? ''
		}

		@ $mol_mem
		doc() {
			return this.client().json< Doc >( `/kb/docs/${ encodeURIComponent( this.doc_id() ) }` )
		}

		override title() {
			return [ this.doc().title, this.doc().date ].filter( Boolean ).join( ' · ' )
		}

		override paras() {
			return this.doc().paragraphs.map( p => this.Para( p.id ) )
		}

		override para_text( id: string ) {
			return this.doc().paragraphs.find( p => p.id === id )?.text ?? ''
		}

		override para_cited( id: string ) {
			return id === this.cited()
		}

	}

}
